import base64
import json
import time
import unittest
from datetime import datetime

from toolbox.tools import build_registry


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def make_jwt(header: dict, payload: dict, signature: str = "sig") -> str:
    return ".".join((
        b64url(json.dumps(header, separators=(",", ":")).encode("utf-8")),
        b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8")),
        signature,
    ))


class Base64UrlTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def run_tool(self, **inputs):
        result = self.registry.run("encoding.base64url", inputs)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, code, **inputs):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run("encoding.base64url", inputs, lang)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_encode_known_vectors(self):
        self.assertEqual(self.run_tool(text="Hello, World!"), "SGVsbG8sIFdvcmxkIQ")
        self.assertEqual(self.run_tool(text="中文"), "5Lit5paH")
        # “ÿ” 的 UTF-8 字节编码为 w78=，URL-safe 去填充后为 w78。
        self.assertEqual(self.run_tool(text="ÿ"), "w78")
        # 😀 的标准 Base64 含 +，URL-safe 输出替换为 - 且无填充。
        encoded = self.run_tool(text="😀")
        self.assertEqual(encoded, "8J-YgA")
        self.assertNotIn("+", encoded)
        self.assertNotIn("/", encoded)
        self.assertNotIn("=", encoded)

    def test_decode_urlsafe_and_standard_alphabets(self):
        self.assertEqual(self.run_tool(text="SGVsbG8sIFdvcmxkIQ", mode="decode"), "Hello, World!")
        self.assertEqual(self.run_tool(text="5Lit5paH", mode="decode"), "中文")
        # -_ 字母表：8J-YgA 对应 😀（标准字母表为 8J+YgA==）。
        self.assertEqual(self.run_tool(text="8J-YgA", mode="decode"), "😀")
        self.assertEqual(self.run_tool(text="8J+YgA==", mode="decode"), "😀")
        # -_8 对应字节 fb ff，不是合法 UTF-8，应报 invalid_utf8。
        self.assert_error("invalid_utf8", text="-_8", mode="decode")

    def test_missing_and_extra_padding(self):
        padded = "SGVsbG8sIFdvcmxkIQ=="
        self.assertEqual(self.run_tool(text=padded, mode="decode"), "Hello, World!")
        self.assertEqual(self.run_tool(text=padded.rstrip("="), mode="decode"), "Hello, World!")
        self.assertEqual(self.run_tool(text=padded + "===", mode="decode"), "Hello, World!")
        # 单字节输入的规范填充是 ==，只给一个 = 也按缺失填充容错。
        self.assertEqual(self.run_tool(text="Zg=", mode="decode"), "f")

    def test_invalid_characters_padding_and_trailing_bits(self):
        for sample in ("abc.", "a b", "abc!", "Z", "Zh==", "Zm9v=!", "====", "="):
            with self.subTest(sample=sample):
                self.assert_error("invalid_base64url", text=sample, mode="decode")

    def test_extra_padding_on_real_data_is_tolerated(self):
        # 规范填充是 Zg==，多出的 = 按“多余填充”容忍。
        self.assertEqual(self.run_tool(text="Zg===", mode="decode"), "f")

    def test_invalid_utf8(self):
        # /w== 是字节 ff，不是合法 UTF-8。
        self.assert_error("invalid_utf8", text="/w==", mode="decode")

    def test_lone_surrogate_encode_is_invalid_utf8(self):
        # F-N8：孤立代理项编码时 UnicodeEncodeError 必须映射 invalid_utf8，
        # 且不能落入通用 ValueError 分支变成 invalid_base64*。
        for tool_id in ("encoding.base64url", "encoding.base64"):
            for lang in ("zh-CN", "en"):
                result = self.registry.run(
                    tool_id, {"text": "a\ud800b", "mode": "encode"}, lang
                )
                self.assertFalse(result["ok"], result)
                self.assertEqual(result["error"]["code"], "invalid_utf8")

    def test_round_trip_and_default_mode(self):
        for text in ("中文 JWT 123", "a+b/c?d=e&f=g", "🚀 emoji"):
            encoded = self.registry.run("encoding.base64url", {"text": text})
            self.assertTrue(encoded["ok"], encoded)
            decoded = self.registry.run(
                "encoding.base64url", {"text": encoded["data"], "mode": "decode"}
            )
            self.assertTrue(decoded["ok"], decoded)
            self.assertEqual(decoded["data"], text)

    def test_bilingual_metadata(self):
        for lang in ("zh-CN", "en"):
            tool = self.registry.get("encoding.base64url", lang)
            self.assertEqual(tool["group"], "encoding")
            self.assertIn("Base64URL", tool["name"])
            params = {p["key"]: p for p in tool["params"]}
            self.assertEqual(params["mode"]["choices"], ["encode", "decode"])
            self.assertEqual(
                params["mode"]["choice_labels"]["encode"],
                self.registry.get("encoding.base64", lang)["params"][1]["choice_labels"]["encode"],
            )


class JwtDecodeTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()
        self.header = {"alg": "HS256", "typ": "JWT"}

    def decode(self, token, lang="zh-CN"):
        result = self.registry.run("encoding.jwt", {"token": token}, lang)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, code, token, lang=None):
        messages = []
        for current in ("zh-CN", "en"):
            result = self.registry.run("encoding.jwt", {"token": token}, current)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_full_token_with_times_and_future_exp(self):
        now = int(time.time())
        payload = {"sub": "123", "iat": now - 3600, "nbf": now - 1800, "exp": now + 3600}
        token = make_jwt(self.header, payload, "sig-part")
        data = self.decode(token)
        self.assertEqual(data["header"], self.header)
        self.assertEqual(data["payload"], payload)
        self.assertEqual(data["signature"], "sig-part")
        self.assertEqual([item["claim"] for item in data["times"]], ["iat", "exp", "nbf"])
        by_claim = {item["claim"]: item for item in data["times"]}
        for claim, value in (("iat", payload["iat"]), ("exp", payload["exp"]), ("nbf", payload["nbf"])):
            self.assertEqual(by_claim[claim]["value"], value)
            self.assertTrue(by_claim[claim]["utc"].endswith("Z"))
            expected_local = datetime.fromtimestamp(value).astimezone().isoformat(timespec="milliseconds")
            self.assertEqual(by_claim[claim]["local"], expected_local)
        self.assertFalse(data["expired"])
        self.assertGreater(data["expires_in_seconds"], 3500)
        self.assertLess(data["expires_in_seconds"], 3700)
        # 结果结构中不包含任何密钥字段。
        self.assertEqual(
            set(data.keys()),
            {"header", "payload", "signature", "times", "expired", "expires_in_seconds"},
        )
        self.assertNotIn("secret", json.dumps(data).lower())

    def test_expired_token_past_exp(self):
        now = time.time()
        token = make_jwt(self.header, {"sub": "x", "exp": now - 10, "iat": now - 100})
        data = self.decode(token)
        self.assertTrue(data["expired"])
        self.assertLess(data["expires_in_seconds"], 0)
        self.assertAlmostEqual(data["expires_in_seconds"], -10, delta=2)

    def test_out_of_range_exp_keeps_comparison_and_bigint_delta(self):
        huge_future = 10 ** 400
        token = make_jwt(self.header, {"exp": huge_future, "iat": huge_future})
        data = self.decode(token)
        self.assertFalse(data["expired"])
        self.assertIsInstance(data["expires_in_seconds"], int)
        self.assertGreater(data["expires_in_seconds"], 0)
        exp_claim = next(item for item in data["times"] if item["claim"] == "exp")
        self.assertIsNone(exp_claim["utc"])
        self.assertIsNone(exp_claim["local"])

        huge_past = -(10 ** 400)
        past = self.decode(make_jwt(self.header, {"exp": huge_past}))
        self.assertTrue(past["expired"])
        self.assertIsInstance(past["expires_in_seconds"], int)
        self.assertLess(past["expires_in_seconds"], 0)

    def test_no_time_claims(self):
        token = make_jwt(self.header, {"sub": "no-times"})
        data = self.decode(token)
        self.assertEqual(data["times"], [])
        self.assertIsNone(data["expired"])
        self.assertIsNone(data["expires_in_seconds"])

    def test_fractional_exp_and_bool_rejected_as_claim(self):
        token = make_jwt(self.header, {"exp": 1999999999.5, "iat": True, "nbf": False})
        data = self.decode(token)
        claims = {item["claim"]: item for item in data["times"]}
        self.assertIn("exp", claims)
        self.assertEqual(claims["exp"]["value"], 1999999999.5)
        self.assertNotIn("iat", claims)
        self.assertNotIn("nbf", claims)

    def test_bad_segment_count_and_empty_segments(self):
        for token in ("a.b", "a.b.c.d", ".b.c", "a..c", "a.b.", "   "):
            with self.subTest(token=token):
                self.assert_error("invalid_jwt", token)

    def test_empty_token_is_required_by_protocol(self):
        result = self.registry.run("encoding.jwt", {"token": ""})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "required")

    def test_bad_base64_segment(self):
        good = b64url(json.dumps(self.header).encode())
        payload = b64url(json.dumps({"sub": "x"}).encode())
        self.assert_error("invalid_jwt_segment", f"!!!.{payload}.sig")
        self.assert_error("invalid_jwt_segment", f"{good}.@@@.sig")

    def test_signature_segment_is_kept_raw_and_not_validated(self):
        # F-N7：仅 header/payload 两段做 base64url 解码；签名段原文保留，不校验字符集。
        good_header = b64url(json.dumps(self.header, separators=(",", ":")).encode())
        good_payload = b64url(json.dumps({"sub": "x"}, separators=(",", ":")).encode())
        data = self.decode(f"{good_header}.{good_payload}.!!!sig")
        self.assertEqual(data["signature"], "!!!sig")

    def test_non_finite_float_overflow_is_invalid_jwt_json(self):
        # F-M1：1e400/1e309 溢出为 inf 时不得走到序列化阶段的 invalid_result/500。
        # 注意：必须手工拼原始 JSON 文本；json.dumps 会写出 Infinity 字面量，
        # 那会走 parse_constant 的另一条已正确路径。
        header_segment = b64url(b'{"alg":"none"}')
        for raw in (
            b'{"exp":1e400}',
            b'{"x":1e400}',
            b"[1e309]",
            b'{"exp":-1e400}',
        ):
            with self.subTest(raw=raw):
                token = f"{header_segment}.{b64url(raw)}.sig"
                self.assert_error("invalid_jwt_json", token)

    def test_json_must_be_object(self):
        for raw in (b"[1,2,3]", b'"hello"', b"42", b"null", b"{not json", b"\xff\xfe"):
            with self.subTest(raw=raw):
                segment = b64url(raw)
                self.assert_error("invalid_jwt_json", f"{segment}.{segment}.sig")

    def test_oversized_token(self):
        token = "a.b." + "x" * 1_048_577
        self.assert_error("jwt_input_too_large", token)

    def test_bilingual_metadata_and_no_secret_param(self):
        for lang in ("zh-CN", "en"):
            tool = self.registry.get("encoding.jwt", lang)
            self.assertEqual(tool["group"], "encoding")
            self.assertEqual([p["key"] for p in tool["params"]], ["token"])
            self.assertTrue(tool["name"])
        en = self.registry.get("encoding.jwt", "en")
        self.assertIn("no signature verification", en["name"].lower())
        zh = self.registry.get("encoding.jwt", "zh-CN")
        self.assertIn("不验签", zh["name"])
