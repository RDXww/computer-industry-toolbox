import unittest

from toolbox.tools import build_registry


class EncodingTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def assert_conversion(self, codec, mode, text, expected):
        result = self.registry.run(f"encoding.{codec}", {"text": text, "mode": mode})
        self.assertEqual(result, {"ok": True, "data": expected})

    def assert_invalid(self, codec, *samples, code=None):
        for text in samples:
            with self.subTest(codec=codec, text=text):
                messages = set()
                for lang in ("zh-CN", "en"):
                    inputs = {"mode": "decode", "text": text}
                    result = self.registry.run(f"encoding.{codec}", inputs, lang)
                    self.assertIs(result["ok"], False)
                    self.assertEqual(set(result), {"ok", "error"})
                    self.assertEqual(set(result["error"]), {"code", "message"})
                    self.assertEqual(result["error"]["code"], code or f"invalid_{codec}")
                    message = result["error"]["message"]
                    self.assertTrue(message.strip())
                    self.assertFalse(message.startswith("error."))
                    messages.add(message)
                self.assertEqual(len(messages), 2)

    def test_base64_encode(self):
        self.assert_conversion("base64", "encode", "hello", "aGVsbG8=")

    def test_base64_decode(self):
        self.assert_conversion("base64", "decode", "5Lit5paH", "中文")

    def test_base64_invalid(self):
        self.assert_invalid("base64", "!!!!", "Zg", "Zg===", "Zh==", "aGVs\nbG8=")

    def test_base32_encode(self):
        self.assert_conversion("base32", "encode", "foo", "MZXW6===")

    def test_base32_decode(self):
        self.assert_conversion("base32", "decode", "mzxw6ytboi======", "foobar")

    def test_base32_invalid(self):
        self.assert_invalid("base32", "M0======", "MZXW6", "MZ======", "========")

    def test_hex_encode(self):
        self.assert_conversion("hex", "encode", "中文", "e4b8ade69687")

    def test_hex_decode(self):
        self.assert_conversion("hex", "decode", "48690A", "Hi\n")

    def test_hex_invalid(self):
        self.assert_invalid("hex", "abc", "zz", "41 42", "0x41")

    def test_url_encode(self):
        self.assert_conversion("url", "encode", "中 /+&%", "%E4%B8%AD%20%2F%2B%26%25")

    def test_url_decode(self):
        self.assert_conversion("url", "decode", "a+b%20%2f%2520", "a+b /%20")

    def test_url_invalid(self):
        self.assert_invalid("url", "%", "%2", "%zz", "ok%20bad%2G")

    def test_html_encode(self):
        self.assert_conversion("html", "encode", "<&>\"'", "&lt;&amp;&gt;&quot;&#x27;")

    def test_html_decode(self):
        self.assert_conversion("html", "decode", "&copy;&#20013;&#x1F600;&amp;lt;", "©中😀&lt;")

    def test_html_invalid(self):
        self.assert_invalid(
            "html", "&bogus;", "&amp", "&#xZZ;", "&#0;", "&#xD800;", "&#1114112;"
        )

    def test_non_utf8_bytes(self):
        for codec, text in (("base64", "/w=="), ("base32", "74======"), ("hex", "ff"), ("url", "%FF")):
            self.assert_invalid(codec, text, code="invalid_utf8")

    def test_unicode_round_trip_and_default_mode(self):
        text = " 中文\n+/&amp; % 💡 "
        for codec in ("base64", "base32", "hex", "url", "html"):
            with self.subTest(codec=codec):
                result = self.registry.run(f"encoding.{codec}", {"text": text})
                self.assertIs(result["ok"], True)
                self.assert_conversion(codec, "decode", result["data"], text)

    def test_bilingual_catalog(self):
        for lang, group, labels in (
            ("zh-CN", "编码转换", {"encode": "编码", "decode": "解码"}),
            ("en", "Encoding", {"encode": "Encode", "decode": "Decode"}),
        ):
            tools = {tool["id"]: tool for tool in self.registry.list_tools(lang)}
            for codec in ("base64", "base32", "hex", "url", "html"):
                with self.subTest(codec=codec, lang=lang):
                    tool = tools[f"encoding.{codec}"]
                    self.assertEqual(tool["group"], "encoding")
                    self.assertEqual(tool["group_name"], group)
                    params = {param["key"]: param for param in tool["params"]}
                    self.assertEqual(params["mode"]["choice_labels"], labels)
