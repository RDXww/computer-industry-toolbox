"""crypto.totp 测试：RFC 6238 TOTP / RFC 4226 HOTP KAT、窗口、otpauth URI、
base32 严格解码、边界错误与 secret 不回显。

KAT 期望值硬编码自 RFC 6238（https://www.rfc-editor.org/rfc/rfc6238.txt）与
RFC 4226（https://www.rfc-editor.org/rfc/rfc4226.txt），并在开发期用标准库
hmac/hashlib/struct 独立交叉验算；测试不调用被测函数生成期望值。
"""

import base64
import json
import unittest
from urllib.parse import parse_qs, urlparse

from toolbox.tools import build_registry
from toolbox.tools.crypto import totp_tool

# ASCII "12345678901234567890" 的 Base32（RFC 6238/4226 共用密钥）。
SECRET_B32 = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"

# RFC 6238 SHA1、digits=8、period=30。
RFC6238_SHA1 = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]

# RFC 4226 附录 D：HOTP counter 0..9，SHA1、6 位。
RFC4226_HOTP = [
    "755224", "287082", "359152", "969429", "338314",
    "254676", "287922", "162583", "399871", "520489",
]


class TotpRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def test_metadata_and_secret_type(self):
        meta = self.registry.get("crypto.totp", "en")
        self.assertEqual(meta["group"], "crypto")
        params = {p["key"]: p for p in meta["params"]}
        self.assertEqual(params["secret"]["type"], "secret")
        # F4：一次性验证码同为 secret 类型（密码框/显隐/成功清空）。
        self.assertEqual(params["code"]["type"], "secret")
        self.assertEqual(params["digits"]["type"], "int")
        self.assertEqual(params["digits"]["default"], 6)
        self.assertEqual(params["period"]["default"], 30)
        self.assertEqual(params["window"]["default"], 1)
        self.assertEqual(params["counter"]["default"], 0)
        self.assertEqual(params["algorithm"]["choices"], ["sha1", "sha256", "sha512"])
        self.assertEqual(
            params["mode"]["choices"],
            ["totp_generate", "totp_verify", "hotp_generate", "hotp_verify"],
        )
        self.assertEqual(
            set(params["mode"]["choice_labels"]),
            {"totp_generate", "totp_verify", "hotp_generate", "hotp_verify"},
        )
        zh = self.registry.get("crypto.totp", "zh-CN")
        zh_mode = next(p for p in zh["params"] if p["key"] == "mode")
        self.assertIn("TOTP", zh_mode["choice_labels"]["totp_generate"])


class TotpKatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def generate(self, **args):
        result = self.registry.run("crypto.totp", {"mode": "totp_generate", **args})
        self.assertTrue(result["ok"], result)
        return result["data"]

    def test_rfc6238_sha1_eight_digit_vectors(self):
        for timestamp, expected in RFC6238_SHA1:
            with self.subTest(timestamp=timestamp):
                data = self.generate(
                    secret=SECRET_B32, digits=8, timestamp=timestamp
                )
                self.assertEqual(data["code"], expected)
                self.assertEqual(data["digits"], 8)
                self.assertEqual(data["algorithm"], "sha1")
                self.assertEqual(data["counter"], timestamp // 30)

    def test_six_digit_truncation_at_59(self):
        data = self.generate(secret=SECRET_B32, timestamp=59)
        self.assertEqual(data["code"], "287082")
        self.assertEqual(data["digits"], 6)
        self.assertEqual(data["remaining_seconds"], 1)
        self.assertEqual(data["next_step_at"], 60)
        self.assertEqual(data["counter"], 1)

    def test_hotp_rfc4226_vectors(self):
        for counter, expected in enumerate(RFC4226_HOTP):
            with self.subTest(counter=counter):
                result = self.registry.run("crypto.totp", {
                    "mode": "hotp_generate",
                    "secret": SECRET_B32,
                    "counter": counter,
                })
                self.assertTrue(result["ok"], result)
                data = result["data"]
                self.assertEqual(data["code"], expected)
                self.assertIsNone(data["period"])
                self.assertIsNone(data["remaining_seconds"])
                self.assertIsNone(data["next_step_at"])
                self.assertEqual(data["counter"], counter)

    def test_sha256_sha512_roundtrip(self):
        for algorithm in ("sha256", "sha512"):
            with self.subTest(algorithm=algorithm):
                data = self.generate(
                    secret=SECRET_B32, algorithm=algorithm, timestamp=1234567890
                )
                verified = self.registry.run("crypto.totp", {
                    "mode": "totp_verify",
                    "secret": SECRET_B32,
                    "code": data["code"],
                    "algorithm": algorithm,
                    "timestamp": 1234567890,
                })
                self.assertTrue(verified["ok"], verified)
                self.assertTrue(verified["data"]["valid"])


class TotpVerifyBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def verify(self, **args):
        return self.registry.run("crypto.totp", {"mode": "totp_verify", **args})

    def test_correct_and_wrong_code_are_success_results(self):
        good = self.verify(secret=SECRET_B32, code="287082", timestamp=59)
        self.assertTrue(good["ok"], good)
        self.assertIs(good["data"]["valid"], True)
        self.assertEqual(good["data"]["matched_step"], 1)
        self.assertEqual(good["data"]["remaining_seconds"], 1)

        bad = self.verify(secret=SECRET_B32, code="000000", timestamp=59)
        self.assertTrue(bad["ok"], bad)  # 验证码错误是正常结果，不是 ToolError
        self.assertIs(bad["data"]["valid"], False)
        self.assertIsNone(bad["data"]["matched_step"])

    def test_window_allows_adjacent_step_and_zero_rejects(self):
        # t=89 属于 step 2；287082 是 step 1 的口令。
        zero = self.verify(secret=SECRET_B32, code="287082", timestamp=89, window=0)
        self.assertFalse(zero["data"]["valid"])
        one = self.verify(secret=SECRET_B32, code="287082", timestamp=89, window=1)
        self.assertTrue(one["data"]["valid"])
        self.assertEqual(one["data"]["matched_step"], 1)

    def test_hotp_verify_matched_step(self):
        good = self.registry.run("crypto.totp", {
            "mode": "hotp_verify", "secret": SECRET_B32,
            "code": "287082", "counter": 1,
        })
        self.assertTrue(good["ok"], good)
        self.assertTrue(good["data"]["valid"])
        self.assertEqual(good["data"]["matched_step"], 1)
        self.assertIsNone(good["data"]["remaining_seconds"])

        wrong_counter = self.registry.run("crypto.totp", {
            "mode": "hotp_verify", "secret": SECRET_B32,
            "code": "287082", "counter": 2, "window": 0,
        })
        self.assertFalse(wrong_counter["data"]["valid"])

    def test_auto_generated_secret_roundtrip(self):
        generated = self.registry.run("crypto.totp", {
            "mode": "totp_generate", "timestamp": 59,
        })
        self.assertTrue(generated["ok"], generated)
        secret = generated["data"]["secret"]
        self.assertRegex(secret, r"^[A-Z2-7]{32}$")  # 20 字节，无填充
        verified = self.verify(
            secret=secret, code=generated["data"]["code"], timestamp=59
        )
        self.assertTrue(verified["data"]["valid"])

    def test_replay_disclaimer_bilingual(self):
        generated = self.registry.run("crypto.totp", {"mode": "totp_generate"})
        disclaimer = generated["data"]["replay_protection"]
        self.assertEqual(disclaimer["code"], "replay_protection_disclaimer")
        self.assertTrue(disclaimer["message_zh"])
        self.assertTrue(disclaimer["message_en"])
        self.assertIs(disclaimer["replay_protection"], False)
        self.assertIs(disclaimer["stateless"], True)
        verified = self.verify(secret=SECRET_B32, code="287082", timestamp=59)
        self.assertEqual(
            verified["data"]["replay_protection"]["code"],
            "replay_protection_disclaimer",
        )

    def test_verify_response_never_contains_secret(self):
        result = self.verify(secret=SECRET_B32, code="287082", timestamp=59)
        self.assertNotIn(SECRET_B32, json.dumps(result, ensure_ascii=False))


class OtpauthUriTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def _uri(self, **args):
        result = self.registry.run("crypto.totp", {
            "mode": "totp_generate", "secret": SECRET_B32, **args
        })
        self.assertTrue(result["ok"], result)
        return result["data"]["otpauth_uri"]

    def test_default_label_and_parameters(self):
        uri = self._uri(timestamp=59)
        parsed = urlparse(uri)
        self.assertEqual(parsed.scheme, "otpauth")
        self.assertEqual(parsed.netloc, "totp")
        self.assertEqual(parsed.path, "/toolbox")
        query = parse_qs(parsed.query)
        self.assertEqual(query["secret"], [SECRET_B32])
        self.assertEqual(query["algorithm"], ["SHA1"])
        self.assertEqual(query["digits"], ["6"])
        self.assertEqual(query["period"], ["30"])
        self.assertNotIn("counter", query)

    def test_issuer_account_label_encoding(self):
        uri = self._uri(issuer="Example Co", account="alice@example.com", timestamp=59)
        parsed = urlparse(uri)
        self.assertEqual(parsed.path, "/Example%20Co:alice%40example.com")
        query = parse_qs(parsed.query)
        self.assertEqual(query["issuer"], ["Example Co"])

    def test_label_colons_in_issuer_and_account_are_encoded(self):
        # F3：issuer/account 分别编码后再用唯一字面 ':' 连接；
        # issuer 内的 : & # ? / 与 account 内的冒号都不得破坏 URI 结构。
        issuer = "a:b&c=d#e?f/g"
        account = "q:r"
        uri = self._uri(issuer=issuer, account=account, timestamp=59)
        parsed = urlparse(uri)
        # path 中恰有一个字面冒号（分隔符），其余冒号均百分号编码。
        self.assertEqual(parsed.path.count(":"), 1)
        self.assertEqual(parsed.path, "/a%3Ab%26c%3Dd%23e%3Ff%2Fg:q%3Ar")
        # 结构解析：path 去百分号后可往返为 issuer:account。
        from urllib.parse import unquote
        self.assertEqual(unquote(parsed.path).lstrip("/"), f"{issuer}:{account}")
        query = parse_qs(parsed.query)
        self.assertEqual(
            set(query),
            {"secret", "issuer", "algorithm", "digits", "period"},
        )
        # query 中 issuer 往返正确，且 '#' 未截断 fragment。
        self.assertEqual(query["issuer"], [issuer])
        self.assertEqual(parsed.fragment, "")

    def test_hotp_uri_has_counter_no_period(self):
        result = self.registry.run("crypto.totp", {
            "mode": "hotp_generate", "secret": SECRET_B32, "counter": 7,
            "issuer": "Acme", "account": "u1",
        })
        uri = result["data"]["otpauth_uri"]
        parsed = urlparse(uri)
        self.assertEqual(parsed.netloc, "hotp")
        query = parse_qs(parsed.query)
        self.assertEqual(query["counter"], ["7"])
        self.assertNotIn("period", query)
        self.assertEqual(query["issuer"], ["Acme"])


class Base32SecretTests(unittest.TestCase):
    def test_lowercase_and_omitted_padding_accepted(self):
        # 16 字节密钥的标准 Base32（含 6 个 '=' 填充），去掉填充并小写化。
        padded = base64.b32encode(b"1234567890123456").decode("ascii")
        self.assertTrue(padded.endswith("======"))
        raw = totp_tool.decode_base32_secret(padded.lower().rstrip("="))
        self.assertEqual(raw, b"1234567890123456")
        # 标准 20 字节密钥（无填充）。
        self.assertEqual(
            totp_tool.decode_base32_secret(SECRET_B32.lower()),
            b"12345678901234567890",
        )

    def test_invalid_characters_and_padding(self):
        for value in ("0", "8", "9", "!", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ!",
                      "ABC=", "A====", " "):
            with self.subTest(value=value):
                with self.assertRaises(totp_tool.ToolError) as ctx:
                    totp_tool.decode_base32_secret(value)
                self.assertEqual(ctx.exception.code, "invalid_base32_secret")
                # details 只给长度，不回显 secret 原文。
                self.assertEqual(set(ctx.exception.details), {"length"})
                if value.strip():
                    self.assertNotIn(value, json.dumps(ctx.exception.details))

    def test_registry_invalid_secret_error(self):
        registry = build_registry()
        result = registry.run("crypto.totp", {
            "mode": "totp_verify", "secret": "0INVALID", "code": "123456",
        })
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "invalid_base32_secret")

    def test_verify_requires_secret(self):
        registry = build_registry()
        result = registry.run("crypto.totp", {
            "mode": "totp_verify", "code": "123456",
        })
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "required")
        result = registry.run("crypto.totp", {
            "mode": "totp_verify", "secret": "   ", "code": "123456",
        })
        self.assertEqual(result["error"]["code"], "required")


class TotpBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def invoke(self, **args):
        return self.registry.run("crypto.totp", args)

    def assert_code(self, expected_code, **args):
        result = self.invoke(**args)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"]["code"], expected_code, result)

    def test_code_format(self):
        for code in ("123", "123456789", "abcdef", "12345a", ""):
            with self.subTest(code=code):
                self.assert_code(
                    "invalid_totp_code",
                    mode="totp_verify", secret=SECRET_B32, code=code, timestamp=59,
                )
        # 前后空白被容忍（strip），但保留前导零的字符串语义。
        ok = self.invoke(mode="totp_verify", secret=SECRET_B32,
                      code=" 287082 ", timestamp=59)
        self.assertTrue(ok["data"]["valid"])

    def test_code_length_mismatch_with_digits_is_plain_mismatch(self):
        # N-4：code 长度与 digits 不一致（如 digits=6 传 7 位、digits=8 传 6 位）
        # 维持 200 valid:false（不匹配），不新增错误码，也不会截断后绕过。
        cross_cases = [
            (6, "1234567"),    # 7 位 vs 6 位
            (6, "94287082"),   # 8 位正确口令 vs 6 位（长度不同）
            (8, "287082"),     # 6 位 vs 8 位
        ]
        for digits, code in cross_cases:
            with self.subTest(digits=digits, code=code):
                result = self.invoke(
                    mode="totp_verify", secret=SECRET_B32, code=code,
                    digits=digits, timestamp=59,
                )
                self.assertTrue(result["ok"], result)
                self.assertFalse(result["data"]["valid"])
                self.assertIsNone(result["data"]["matched_step"])
        # 9 位仍属格式错误（正则 ^\d{6,8}$），与位数交叉是两类问题。
        bad = self.invoke(
            mode="totp_verify", secret=SECRET_B32, code="123456789",
            digits=8, timestamp=59,
        )
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["error"]["code"], "invalid_totp_code")

    def test_numeric_ranges(self):
        self.assert_code("invalid_digits", mode="totp_generate",
                         secret=SECRET_B32, digits=7)
        self.assert_code("invalid_period", mode="totp_generate",
                         secret=SECRET_B32, period=9)
        self.assert_code("invalid_period", mode="totp_generate",
                         secret=SECRET_B32, period=121)
        self.assert_code("invalid_window", mode="totp_verify",
                         secret=SECRET_B32, code="123456", window=-1)
        self.assert_code("invalid_window", mode="totp_verify",
                         secret=SECRET_B32, code="123456", window=6)
        self.assert_code("invalid_counter", mode="hotp_generate",
                         secret=SECRET_B32, counter=-1)
        self.assert_code("invalid_counter", mode="hotp_generate",
                         secret=SECRET_B32, counter=2 ** 64)
        self.assert_code("invalid_totp_timestamp", mode="totp_generate",
                         secret=SECRET_B32, timestamp=10 ** 400)
        self.assert_code("invalid_totp_timestamp", mode="totp_generate",
                         secret=SECRET_B32, timestamp=-1)

    def test_wrong_type_bindings(self):
        self.assert_code("invalid_int", mode="totp_generate",
                         secret=SECRET_B32, period="abc")
        self.assert_code("invalid_int", mode="hotp_generate",
                         secret=SECRET_B32, counter="x")
        self.assert_code("invalid_enum", mode="totp_generate",
                         secret=SECRET_B32, algorithm="md5")
        self.assert_code("invalid_enum", mode="nope",
                         secret=SECRET_B32)

    def test_default_timestamp_works(self):
        result = self.invoke(mode="totp_generate", secret=SECRET_B32)
        self.assertTrue(result["ok"], result)
        self.assertGreater(result["data"]["next_step_at"], 0)

    def test_uint64_max_counter_with_window_does_not_escape(self):
        # counter=uint64 最大值且 window=1 时，base+1 超出可打包范围：
        # 必须跳过越界候选并返回正常的 valid:false，而不是 struct.error/500。
        result = self.invoke(
            mode="hotp_verify", secret=SECRET_B32, code="000000",
            counter=2 ** 64 - 1, window=1,
        )
        self.assertTrue(result["ok"], result)
        self.assertFalse(result["data"]["valid"])
        self.assertIsNone(result["data"]["matched_step"])

    def test_range_params_validated_in_any_mode(self):
        # 入口统一校验：HOTP 模式下传入越界 period、TOTP 模式下传入越界 counter。
        self.assert_code("invalid_period", mode="hotp_generate",
                         secret=SECRET_B32, period=0)
        self.assert_code("invalid_counter", mode="totp_generate",
                         secret=SECRET_B32, counter=-1)
        self.assert_code("invalid_digits", mode="hotp_verify",
                         secret=SECRET_B32, code="123456", digits=9)


if __name__ == "__main__":
    unittest.main()
