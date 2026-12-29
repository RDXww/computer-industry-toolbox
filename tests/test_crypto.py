"""crypto 组第一波测试：pbkdf2 / password_strength / token。

KAT 期望值硬编码自 RFC 6070（https://www.rfc-editor.org/rfc/rfc6070.txt，
2026-12-28 抓取核对）与 Python 标准库文档常用的 PBKDF2-HMAC-SHA256 向量；
测试不调用被测函数生成期望值。RFC 6070 中 c=1/c=2 低于本工具 1000 次下限，
故这两组在模块级 derive_key() 上验证；c=16777216 超过工具 10,000,000 上限，
同样只在模块级验证（约 1 秒级）；c=4096 向量同时走注册表端到端。
"""

import json
import math
import re
import unittest
from unittest.mock import patch

from toolbox.tools import build_registry
from toolbox.tools.crypto import pbkdf2 as pbkdf2_module
from toolbox.tools.crypto._common_passwords import COMMON_PASSWORDS

# RFC 6070 §2（SHA-1）。注意：任务简报中第 1/2/4 组字符串与 RFC 原文有出入，
# 已按 RFC 原文（并经 hashlib.pbkdf2_hmac 独立交叉验证）更正。
RFC6070_SHA1 = [
    ("password", "salt", 1, 20,
     "0c60c80f961f0e71f3a9b524af6012062fe037a6"),
    ("password", "salt", 2, 20,
     "ea6c014dc72d6f8ccd1ed92ace1d41f0d8de8957"),
    ("password", "salt", 4096, 20,
     "4b007901b765489abead49d926f721d065a429c1"),
    # RFC 6070 第 4 组：c=16777216（高迭代）。超过工具 10,000,000 次上限，
    # 不能走注册表（工具层会先拒 iterations），只在模块级 derive_key() 验证；
    # hashlib C 实现约 1 秒级，可接受。
    ("password", "salt", 16777216, 20,
     "eefe3d61cd4da4e4e9945b3d6ba2158c2634e984"),
    ("passwordPASSWORDpassword",
     "saltSALTsaltSALTsaltSALTsaltSALTsalt", 4096, 25,
     "3d2eec4fe41c849b80c8d83662c0e44a8b291a964cf2f07038"),
    # RFC 6070 第 6 组：含 NUL 字节的密码与盐（额外覆盖 UTF-8 之外的字节处理）。
    ("pass\0word", "sa\0lt", 4096, 16,
     "56fa6aa75548099dcc37d7f03425e0c3"),
]

# PBKDF2-HMAC-SHA256：P=password S=salt c=1 dkLen=32（hashlib 文档向量）。
SHA256_VECTOR = (
    "password", "salt", 1, 32,
    "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b",
)

SECRET = "Zz-Secret-Value-9f3k!Q"


class CryptoRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def test_six_tools_registered_after_hash_group(self):
        tools = self.registry.list_tools("zh-CN")
        ids = [tool["id"] for tool in tools]
        for tool_id in (
            "crypto.pbkdf2", "crypto.password_strength", "crypto.token",
            "crypto.totp", "crypto.jwt", "crypto.xor",
        ):
            self.assertIn(tool_id, ids)
        # 组顺序：crypto 紧跟 hash（逻辑相邻），位于 numeric 之前。
        groups = [tool["group"] for tool in tools]
        self.assertLess(groups.index("hash"), groups.index("crypto"))
        self.assertLess(groups.index("crypto"), groups.index("numeric"))
        self.assertEqual(groups.count("crypto"), 6)
        self.assertEqual(len(tools), 59)

    def test_group_name_and_secret_metadata(self):
        meta = self.registry.get("crypto.pbkdf2", "en")
        self.assertEqual(meta["group"], "crypto")
        self.assertEqual(meta["group_name"], "Cryptography")
        password_param = next(p for p in meta["params"] if p["key"] == "password")
        self.assertEqual(password_param["type"], "secret")
        self.assertEqual(password_param["label"], "Password")
        zh = self.registry.get("crypto.pbkdf2", "zh-CN")
        self.assertEqual(zh["group_name"], "密码学工具")
        self.assertEqual(
            next(p for p in zh["params"] if p["key"] == "password")["label"], "密码"
        )
        strength = self.registry.get("crypto.password_strength", "en")
        self.assertEqual(strength["params"][0]["type"], "secret")
        token = self.registry.get("crypto.token", "en")
        self.assertNotEqual(token["params"][0]["type"], "secret")

    def test_hmac_key_is_secret(self):
        meta = self.registry.get("hash.hmac", "en")
        key_param = next(p for p in meta["params"] if p["key"] == "key")
        self.assertEqual(key_param["type"], "secret")


class Pbkdf2KatTests(unittest.TestCase):
    def test_rfc6070_sha1_vectors_at_derive_level(self):
        for password, salt, iterations, dklen, expected in RFC6070_SHA1:
            with self.subTest(iterations=iterations, dklen=dklen):
                derived = pbkdf2_module.derive_key(
                    "sha1", password, salt.encode("utf-8"), iterations, dklen
                )
                self.assertEqual(derived.hex(), expected)

    def test_sha256_vector_at_derive_level(self):
        password, salt, iterations, dklen, expected = SHA256_VECTOR
        derived = pbkdf2_module.derive_key(
            "sha256", password, salt.encode("utf-8"), iterations, dklen
        )
        self.assertEqual(derived.hex(), expected)

    def test_rfc6070_c4096_vector_through_registry(self):
        # c=4096 落在工具允许范围（1000–10,000,000）内，走完整注册表路径。
        result = build_registry().run("crypto.pbkdf2", {
            "password": "passwordPASSWORDpassword",
            "algorithm": "sha1",
            "iterations": 4096,
            "salt": "saltSALTsaltSALTsaltSALTsaltSALTsalt".encode().hex(),
            "dklen": 25,
        })
        self.assertTrue(result["ok"], result)
        self.assertEqual(
            result["data"]["hash_hex"],
            "3d2eec4fe41c849b80c8d83662c0e44a8b291a964cf2f07038",
        )


class Pbkdf2BehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def call(self, **inputs):
        return self.registry.run("crypto.pbkdf2", inputs)

    def test_hash_defaults_self_describing_and_random_salt(self):
        first = self.call(password=SECRET)
        second = self.call(password=SECRET)
        self.assertTrue(first["ok"], first)
        data = first["data"]
        self.assertEqual(data["mode"], "hash")
        self.assertEqual(data["algorithm"], "sha256")
        self.assertEqual(data["iterations"], 200000)
        self.assertEqual(data["dklen"], 32)
        self.assertRegex(data["salt_hex"], r"^[0-9a-f]{32}$")  # 16 字节
        self.assertRegex(data["hash_hex"], r"^[0-9a-f]{64}$")
        self.assertRegex(
            data["stored"],
            r"^pbkdf2_sha256\$200000\$[0-9a-f]{32}\$[0-9a-f]{64}$",
        )
        self.assertEqual(
            data["stored"],
            f"pbkdf2_sha256${data['iterations']}${data['salt_hex']}${data['hash_hex']}",
        )
        # 随机盐：两次结果不同。
        self.assertNotEqual(first["data"]["salt_hex"], second["data"]["salt_hex"])
        self.assertNotEqual(first["data"]["stored"], second["data"]["stored"])
        self.assertEqual(data["warnings"], [])

    def test_weak_iterations_warning_is_bilingual_object(self):
        result = self.call(password=SECRET, iterations=1000)
        self.assertTrue(result["ok"], result)
        warnings = result["data"]["warnings"]
        self.assertEqual(len(warnings), 1)
        warning = warnings[0]
        self.assertEqual(warning["code"], "weak_iterations")
        self.assertTrue(warning["message_zh"])
        self.assertTrue(warning["message_en"])
        self.assertEqual(warning["minimum_recommended"], 100000)
        self.assertEqual(warning["recommended"], 200000)
        self.assertEqual(warning["iterations"], 1000)

    def test_verify_roundtrip_match_and_mismatch_are_success_results(self):
        hashed = self.call(password=SECRET, iterations=1000, salt="73616c74")
        stored = hashed["data"]["stored"]
        good = self.call(mode="verify", password=SECRET, stored=stored)
        self.assertTrue(good["ok"], good)
        self.assertIs(good["data"]["match"], True)
        self.assertEqual(good["data"]["algorithm"], "sha256")
        self.assertEqual(good["data"]["iterations"], 1000)
        self.assertEqual(good["data"]["salt_hex"], "73616c74")

        bad = self.call(mode="verify", password="wrong-password", stored=stored)
        self.assertTrue(bad["ok"], bad)  # 校验失败是正常结果，不是 ToolError
        self.assertIs(bad["data"]["match"], False)

    def test_verify_malformed_stored(self):
        for stored in (None, "", "not-a-pbkdf2-string", "pbkdf2_md5$1000$aa$bb",
                        "pbkdf2_sha256$5$aa$" + "00" * 32):
            with self.subTest(stored=stored):
                result = self.call(mode="verify", password=SECRET, stored=stored)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "invalid_pbkdf2_format")

    def test_verify_huge_iteration_digits_and_odd_hex_are_structured_errors(self):
        # Python 3.11+ int() 对超长十进制串有位数限制：必须收敛为 400 格式错误，
        # 而不是 internal_error（HTTP 500）。
        huge_iterations = "pbkdf2_sha256$" + "1" * 5000 + "$aa$" + "00" * 32
        result = self.call(mode="verify", password=SECRET, stored=huge_iterations)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "invalid_pbkdf2_format")
        self.assertNotEqual(result["error"]["code"], "internal_error")
        # 奇数长度 hex（hash/salt）同样是格式错误而非 ValueError 逃逸。
        for stored in (
            "pbkdf2_sha256$1000$aa$abc",
            "pbkdf2_sha256$1000$abc$" + "00" * 32,
        ):
            with self.subTest(stored=stored[:40]):
                result = self.call(mode="verify", password=SECRET, stored=stored)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "invalid_pbkdf2_format")

    def test_invalid_salt(self):
        # 显式空字符串不等于“省略”：必须拒绝（None/缺省才随机）。
        for salt in ("abc", "zz", "ab?", ""):
            with self.subTest(salt=salt):
                result = self.call(password=SECRET, salt=salt)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "invalid_salt")
                # 错误消息不得包含 password。
                self.assertNotIn(SECRET, json.dumps(result, ensure_ascii=False))

    def test_verify_uses_stored_parameters_ignoring_caller_overrides(self):
        # N-7 缺口：verify 一律以 stored 自描述串内的参数为准，忽略调用方传入的
        # iterations/salt/dklen/algorithm（即使这些参数本身合法）。
        created = self.call(
            password=SECRET, iterations=1000, salt="73616c74", dklen=32
        )
        self.assertTrue(created["ok"], created)
        stored = created["data"]["stored"]
        result = self.call(
            mode="verify", password=SECRET, stored=stored,
            iterations=200000, salt="00" * 16, dklen=64, algorithm="sha512",
        )
        self.assertTrue(result["ok"], result)
        data = result["data"]
        self.assertTrue(data["match"])
        self.assertEqual(data["algorithm"], "sha256")
        self.assertEqual(data["iterations"], 1000)
        self.assertEqual(data["salt_hex"], "73616c74")
        self.assertEqual(data["dklen"], 32)
        # 错误密码同样按 stored 参数派生，match=false（200 业务结果）。
        wrong = self.call(
            mode="verify", password="wrong-password", stored=stored,
            iterations=200000, salt="00" * 16, dklen=64,
        )
        self.assertTrue(wrong["ok"], wrong)
        self.assertFalse(wrong["data"]["match"])

    def test_iterations_and_dklen_bounds(self):
        for iterations in (999, 10_000_001):
            with self.subTest(iterations=iterations):
                result = self.call(password=SECRET, iterations=iterations)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "invalid_iterations")
        # 类型错误在参数绑定层收敛为 invalid_int。
        bad_type = self.call(password=SECRET, iterations="not-int")
        self.assertFalse(bad_type["ok"])
        self.assertEqual(bad_type["error"]["code"], "invalid_int")
        for dklen in (15, 129):
            with self.subTest(dklen=dklen):
                result = self.call(password=SECRET, dklen=dklen)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "invalid_dklen")

    def test_password_never_appears_in_success_or_error_payload(self):
        payloads = [
            self.call(password=SECRET),
            self.call(password=SECRET, iterations=1000),
            self.call(mode="verify", password=SECRET,
                     stored=self.call(password=SECRET)["data"]["stored"]),
            self.call(mode="verify", password=SECRET, stored="garbage"),
            self.call(password=SECRET, salt="abc"),
            self.call(password=SECRET, iterations=1),
        ]
        for result in payloads:
            self.assertNotIn(SECRET, json.dumps(result, ensure_ascii=False))

    def test_unknown_parameter_rejected(self):
        result = self.registry.run("crypto.pbkdf2", {"password": "x", "bogus": 1})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "unknown_parameter")

    def test_error_messages_bilingual(self):
        zh = self.call(password=SECRET, salt="abc")
        en = self.registry.run("crypto.pbkdf2", {"password": SECRET, "salt": "abc"}, "en")
        self.assertEqual(zh["error"]["code"], "invalid_salt")
        self.assertEqual(en["error"]["code"], "invalid_salt")
        self.assertNotEqual(zh["error"]["message"], en["error"]["message"])


class PasswordStrengthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def assess(self, password):
        result = self.registry.run("crypto.password_strength", {"password": password})
        self.assertTrue(result["ok"], result)
        return result["data"]

    def test_eight_lowercase_entropy_and_classes(self):
        data = self.assess("kxmqvplz")
        self.assertEqual(data["length"], 8)
        self.assertEqual(data["pool_size"], 26)
        self.assertAlmostEqual(data["entropy_bits"], 8 * math.log2(26), places=5)
        self.assertTrue(data["classes"]["lower"]["present"])
        for name in ("upper", "digit", "symbol", "other"):
            self.assertFalse(data["classes"][name]["present"])
            self.assertEqual(data["classes"][name]["pool_size"], 0)

    def test_all_four_classes_pool_94(self):
        data = self.assess("aB3!")
        self.assertEqual(data["pool_size"], 26 + 26 + 10 + 32)
        self.assertAlmostEqual(data["entropy_bits"], 4 * math.log2(94), places=5)
        for name in ("lower", "upper", "digit", "symbol"):
            self.assertTrue(data["classes"][name]["present"])
            self.assertEqual(data["classes"][name]["pool_size"],
                             {"lower": 26, "upper": 26, "digit": 10, "symbol": 32}[name])

    def test_common_password_direct_and_score_zero(self):
        data = self.assess("123456")
        self.assertTrue(data["common"])
        self.assertEqual(data["score"], 0)
        codes = [rule["code"] for rule in data["rules"]]
        self.assertIn("common_password", codes)
        self.assertIn("pure_digits", codes)
        self.assertIn("sequence", codes)

    def test_leet_normalization_common_substitution(self):
        data = self.assess("p@ssw0rd")
        self.assertTrue(data["common"])
        self.assertEqual(data["score"], 0)
        self.assertEqual([rule["code"] for rule in data["rules"]],
                         ["common_substitution"])
        rule = data["rules"][0]
        self.assertTrue(rule["message_zh"])
        self.assertTrue(rule["message_en"])
        # detail 只给长度，不回显归一化后的密码；输入原文不得出现在规则对象中。
        self.assertEqual(rule["normalized_length"], 8)
        self.assertNotIn("normalized", rule)
        self.assertNotIn("p@ssw0rd", json.dumps(rule, ensure_ascii=False))

    def test_repeated_run_rule_detail_has_no_char(self):
        data = self.assess("aaa")
        rule = next(r for r in data["rules"] if r["code"] == "repeated_chars")
        self.assertEqual(rule["max_run_length"], 3)
        self.assertEqual(rule["runs"], [{"start": 0, "length": 3}])
        self.assertNotIn("aaa", json.dumps(rule, ensure_ascii=False))
    def test_sequence_rule_kinds_and_length(self):
        data = self.assess("abcd1234")
        rule = next(r for r in data["rules"] if r["code"] == "sequence")
        kinds = sorted(item["kind"] for item in rule["sequences"])
        self.assertEqual(kinds, ["digit", "letter"])
        self.assertTrue(all(item["length"] >= 4 for item in rule["sequences"]))
        # 41.36 bits 落在 40–60 档（2 分），序列扣 1 → 1 分。
        self.assertEqual(data["score"], 1)

    def test_keyboard_row_sequence(self):
        data = self.assess("qwerty")
        self.assertTrue(data["common"])  # 同时命中词表
        self.assertIn("sequence", [r["code"] for r in data["rules"]])

    def test_year_rule_positions_only(self):
        data = self.assess("2024abc")
        rule = next(r for r in data["rules"] if r["code"] == "year")
        self.assertEqual(rule["positions"], [0])
        self.assertEqual(rule["count"], 1)
        self.assertNotIn("2024", json.dumps(rule, ensure_ascii=False))

    def test_strong_password_score_four(self):
        data = self.assess("Kx9#mQ2!vL7pR")
        self.assertEqual(data["length"], 13)
        self.assertEqual(data["pool_size"], 94)
        self.assertAlmostEqual(data["entropy_bits"], 13 * math.log2(94), places=4)
        self.assertEqual(data["score"], 4)
        self.assertFalse(data["common"])
        self.assertEqual(data["rules"], [])
        self.assertEqual([s["code"] for s in data["suggestions"]], ["keep_unique"])

    def test_mixed_password_score_three(self):
        data = self.assess("Tr0ub4dor&3")
        self.assertEqual(data["score"], 3)
        self.assertAlmostEqual(data["entropy_bits"], 11 * math.log2(94), places=4)

    def test_suggestions_are_bilingual_and_deduped(self):
        data = self.assess("123456")
        codes = [item["code"] for item in data["suggestions"]]
        self.assertEqual(len(codes), len(set(codes)))
        for item in data["suggestions"]:
            self.assertTrue(item["code"])
            self.assertTrue(item["message_zh"])
            self.assertTrue(item["message_en"])

    def test_guess_time_two_scenarios_and_estimates(self):
        data = self.assess("123456")
        fast = data["guess_time"]["fast_offline"]
        slow = data["guess_time"]["slow_hash"]
        self.assertEqual(fast["rate_per_second"], 10_000_000_000)
        self.assertEqual(slow["rate_per_second"], 100_000)
        for scenario in (fast, slow):
            self.assertIs(scenario["estimated"], True)
            self.assertGreater(scenario["crack_seconds"], 0)
            self.assertIn("message_zh", scenario["readable"])
            self.assertIn("message_en", scenario["readable"])
            self.assertIn("duration", scenario["readable"]["code"])
        # 1e10 比 1e5 快 1e5 倍。
        self.assertAlmostEqual(
            fast["crack_seconds"] / slow["crack_seconds"], 1e-5, places=12
        )
        self.assertTrue(data["estimate_assumptions"]["message_zh"])
        self.assertTrue(data["estimate_assumptions"]["message_en"])

    def test_common_list_size_in_range(self):
        self.assertGreaterEqual(len(COMMON_PASSWORDS), 100)
        self.assertLessEqual(len(COMMON_PASSWORDS), 200)

    def test_random_invariants_and_no_echo(self):
        import secrets
        for _ in range(30):
            password = secrets.token_urlsafe(16)
            raw = json.dumps(self.assess(password), ensure_ascii=False)
            self.assertNotIn(password, raw)
            data = self.assess(password)
            self.assertGreaterEqual(data["score"], 0)
            self.assertLessEqual(data["score"], 4)
            self.assertEqual(data["length"], len(password))
            self.assertGreater(data["pool_size"], 0)
            json.dumps(data, allow_nan=False)  # 必须可严格序列化（无 NaN/Infinity）

    def test_missing_password_required(self):
        result = self.registry.run("crypto.password_strength", {})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "required")


class TokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def generate(self, **inputs):
        result = self.registry.run("crypto.token", inputs)
        self.assertTrue(result["ok"], result)
        return result["data"]

    def test_token_hex_defaults(self):
        data = self.generate(kind="token_hex")
        self.assertEqual(data["bytes"], 32)
        self.assertEqual(data["entropy_bits"], 256)
        self.assertIsNone(data["prefix"])
        self.assertRegex(data["token"], r"^[0-9a-f]{64}$")

    def test_token_urlsafe_charset_and_length(self):
        data = self.generate(kind="token_urlsafe", length=32)
        self.assertEqual(len(data["token"]), 43)
        self.assertRegex(data["token"], r"^[A-Za-z0-9_-]{43}$")
        self.assertEqual(data["entropy_bits"], 256)

    def test_token_base64_standard_charset(self):
        data = self.generate(kind="token_base64", length=32)
        self.assertEqual(len(data["token"]), 44)
        self.assertRegex(data["token"], r"^[A-Za-z0-9+/]{43}=$")

    def test_api_key_default_and_custom_prefix(self):
        data = self.generate(kind="api_key")
        self.assertEqual(data["prefix"], "sk-")
        self.assertTrue(data["token"].startswith("sk-"))
        self.assertRegex(data["token"][3:], r"^[A-Za-z0-9_-]{43}$")
        custom = self.generate(kind="api_key", prefix="tk_abc")
        self.assertEqual(custom["prefix"], "tk_abc")
        self.assertTrue(custom["token"].startswith("tk_abc"))

    def test_pin_default_and_digits(self):
        data = self.generate(kind="pin")
        self.assertEqual(data["bytes"], 6)
        self.assertEqual(len(data["token"]), 6)
        self.assertRegex(data["token"], r"^[0-9]{6}$")
        self.assertAlmostEqual(data["entropy_bits"], 6 * math.log2(10), places=5)

    def test_pin_leading_zero_preserved_deterministically(self):
        with patch("toolbox.tools.crypto.token_tool.secrets.randbelow", return_value=7):
            data = self.generate(kind="pin", length=6)
        self.assertEqual(data["token"], "000007")

    def test_pin_length_bounds(self):
        for length in (4, 12):
            data = self.generate(kind="pin", length=length)
            self.assertEqual(len(data["token"]), length)
        for length in (3, 13):
            result = self.registry.run("crypto.token", {"kind": "pin", "length": length})
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"]["code"], "invalid_pin_length")

    def test_byte_length_bounds(self):
        for length in (8, 128):
            for kind in ("token_hex", "token_urlsafe", "token_base64", "api_key"):
                with self.subTest(kind=kind, length=length):
                    data = self.generate(kind=kind, length=length)
                    self.assertEqual(data["bytes"], length)
        for length in (7, 129):
            result = self.registry.run("crypto.token", {"length": length})
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"]["code"], "invalid_token_length")

    def test_pin_ignores_prefix_even_when_invalid(self):
        # F8：pin 模式完全忽略 prefix——不校验（非法 "bad!" 也不报错）、
        # 不拼接、响应 data.prefix=null；token 仍为定长数字。
        data = self.generate(kind="pin", length=6, prefix="bad!")
        self.assertIsNone(data["prefix"])
        self.assertRegex(data["token"], r"^[0-9]{6}$")
        data2 = self.generate(kind="pin", prefix="tk_abc")
        self.assertIsNone(data2["prefix"])
        self.assertRegex(data2["token"], r"^[0-9]{6}$")

    def test_invalid_prefix(self):
        for prefix in ("bad prefix!", "a" * 17, "", "中文前缀"):
            with self.subTest(prefix=prefix):
                result = self.registry.run("crypto.token", {"prefix": prefix})
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "invalid_prefix")
        for prefix in ("a", "A-Z_9", "sk-", "x" * 16):
            data = self.generate(prefix=prefix)
            self.assertEqual(data["prefix"], prefix)

    def test_thousand_hex_tokens_unique(self):
        tokens = {self.generate(kind="token_hex")["token"] for _ in range(1000)}
        self.assertEqual(len(tokens), 1000)

    def test_invalid_kind_enum(self):
        result = self.registry.run("crypto.token", {"kind": "nope"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "invalid_enum")

    def test_token_never_contains_prefix_when_absent(self):
        data = self.generate(kind="token_hex")
        self.assertNotIn("sk-", data["token"])


if __name__ == "__main__":
    unittest.main()
