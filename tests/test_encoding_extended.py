import unittest
from itertools import permutations

from toolbox.tools import build_registry


class ExtendedEncodingTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def convert(self, tool, text, **options):
        result = self.registry.run(f"encoding.{tool}", {"text": text, **options})
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, tool, code, **inputs):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"encoding.{tool}", inputs, lang)
            self.assertIs(result["ok"], False, result)
            self.assertNotIn("data", result)
            self.assertEqual(result["error"]["code"], code)
            message = result["error"]["message"]
            self.assertTrue(message.strip())
            self.assertFalse(message.startswith("error."))
            messages.append(message)
        self.assertNotEqual(*messages)
        return messages

    def test_chinese_utf8_to_gbk_and_back(self):
        encoded = self.convert("charset", "中文", source="utf-8", target="gbk")
        self.assertEqual(encoded, {"text": "中文", "hex": "d6d0cec4"})
        decoded = self.convert("charset", encoded["hex"], mode="convert_hex", source="gbk")
        self.assertEqual(decoded, {"text": "中文", "hex": "e4b8ade69687"})

    def test_mixed_gbk_conversion_and_failure_stage(self):
        expected = {"text": "A中文B", "hex": "41e4b8ade6968742"}
        for mode, text in (("convert", "A中文B"), ("convert_hex", "41 D6 D0\nCE C4 42")):
            with self.subTest(mode=mode):
                self.assertEqual(self.convert("charset", text, mode=mode, source="gbk"), expected)

        for text, mode, source, target, code, chinese, english in (
            ("41 D 6", "convert_hex", "gbk", "utf-8", "invalid_hex",
             "十六进制解析失败", "Hex parsing failed"),
            ("41D6D0CE", "convert_hex", "gbk", "utf-8", "invalid_charset_bytes",
             "源字节解码失败：GBK 在字节偏移 3", "Source decoding failed: GBK at byte offset 3"),
            ("A中😀B", "convert", "gbk", "utf-8", "unmappable_character",
             "源字符集校验失败", "Source validation failed"),
            ("A中😀B", "convert", "utf-8", "gbk", "unmappable_character",
             "目标编码失败", "Target encoding failed"),
        ):
            with self.subTest(text=text, source=source, target=target):
                messages = self.assert_error(
                    "charset", code, text=text, mode=mode, source=source, target=target
                )
                self.assertIn(chinese, messages[0])
                self.assertIn(english, messages[1])
                if code == "unmappable_character":
                    self.assertIn("第 3 个字符", messages[0])
                    self.assertIn("character 3", messages[1])
                    for message in messages:
                        self.assertIn("U+1F600", message)
                        self.assertIn("GBK", message)

    def test_all_charset_pairs(self):
        samples = {"utf-8": "c3a9", "latin-1": "e9", "utf-16": "fffee900", "gbk": "a8a6"}
        for source, target in permutations(samples, 2):
            with self.subTest(source=source, target=target):
                result = self.convert(
                    "charset", samples[source], mode="convert_hex", source=source, target=target
                )
                self.assertEqual(result, {"text": "é", "hex": samples[target]})

    def test_utf16_byte_order(self):
        self.assertEqual(self.convert("charset", "你好", target="utf-16")["hex"], "fffe604f7d59")
        for raw in ("fffe604f7d59", "feff4f60597d"):
            result = self.convert("charset", raw, mode="convert_hex", source="utf-16")
            self.assertEqual(result["text"], "你好")

    def test_unmappable_characters_in_both_directions(self):
        for source, target in (("utf-8", "gbk"), ("gbk", "utf-8")):
            with self.subTest(source=source, target=target):
                messages = self.assert_error(
                    "charset", "unmappable_character", text="中文😀", source=source, target=target
                )
                for message in messages:
                    self.assertIn("U+1F600", message)
                    self.assertIn("GBK", message)
        self.assert_error("charset", "unmappable_character", text="中文", target="latin-1")

    def test_invalid_charset_bytes(self):
        for source, raw in (("gbk", "d6"), ("utf-8", "ff"), ("utf-16", "fffe00")):
            with self.subTest(source=source):
                self.assert_error(
                    "charset", "invalid_charset_bytes", text=raw, source=source, mode="convert_hex"
                )
        self.assert_error("charset", "invalid_hex", text="gg", mode="convert_hex")
        self.assert_error(
            "charset", "missing_utf16_bom", text="604f7d59", source="utf-16", mode="convert_hex"
        )

    def test_repair_chinese_misread_as_gbk(self):
        result = self.convert("charset", "浣犲ソ", mode="repair", source="gbk", target="utf-8")
        self.assertEqual(result, {"text": "你好", "hex": "e4bda0e5a5bd"})

    def test_repair_gbk_misread_as_latin1(self):
        result = self.convert("charset", "ÖÐÎÄ", mode="repair", source="latin-1", target="gbk")
        self.assertEqual(result, {"text": "中文", "hex": "d6d0cec4"})

    def test_repair_rejects_lost_or_invalid_bytes(self):
        self.assert_error("charset", "irreversible_text", text="中\ufffd", mode="repair")
        self.assert_error("charset", "invalid_charset_bytes", text="ÿ", source="latin-1", mode="repair")

    def test_unicode_escape_utf16_surrogate_pair(self):
        escaped = self.convert("unicode_escape", "中文😀")
        self.assertEqual(escaped, r"\u4e2d\u6587\ud83d\ude00")
        self.assertEqual(self.convert("unicode_escape", escaped, mode="decode"), "中文😀")

    def test_unicode_escape_utf8_bytes(self):
        escaped = self.convert("unicode_escape", "中文\n", style="x")
        self.assertEqual(escaped, r"\xe4\xb8\xad\xe6\x96\x87\x0a")
        self.assertEqual(self.convert("unicode_escape", escaped, mode="decode"), "中文\n")

    def test_mixed_escapes_decode_once(self):
        text = r"输入：\u4E2D\xE6\x96\x87 \\u0041"
        self.assertEqual(self.convert("unicode_escape", text, mode="decode"), r"输入：中文 \u0041")

    def test_invalid_unicode_escapes(self):
        for text in (r"\u123", r"\uZZZZ", r"\ud800", r"\udc00", r"\xg1", r"\xe4\xb8", r"\xff"):
            with self.subTest(text=text):
                self.assert_error("unicode_escape", "invalid_unicode_escape", text=text, mode="decode")

    def test_morse_words_digits_and_punctuation(self):
        code = "... --- ... / .---- ..--- ...-- ..--.."
        self.assertEqual(self.convert("morse", "sos 123?"), code)
        self.assertEqual(self.convert("morse", code, mode="decode"), "SOS 123?")

    def test_morse_rejects_unsupported_text_and_bad_codes(self):
        self.assert_error("morse", "unsupported_morse_text", text="SOS中文")
        for text in ("... // ---", "......", "..x"):
            self.assert_error("morse", "invalid_morse", text=text, mode="decode")

    def test_rot13_preserves_chinese_and_case(self):
        self.assertEqual(self.convert("rot13", "Hello 中文 123!"), "Uryyb 中文 123!")
        self.assertEqual(self.convert("rot13", "Uryyb 中文 123!", mode="decode"), "Hello 中文 123!")

    def test_rot13_invalid_inputs(self):
        self.assert_error("rot13", "invalid_text", text=123)
        self.assert_error("rot13", "invalid_enum", text="中文", mode="unknown")

    def test_bilingual_metadata(self):
        for tool in ("charset", "unicode_escape", "morse", "rot13"):
            with self.subTest(tool=tool):
                chinese = self.registry.get(f"encoding.{tool}", "zh-CN")
                english = self.registry.get(f"encoding.{tool}", "en")
                self.assertEqual(chinese["group"], "encoding")
                self.assertNotEqual(chinese["name"], english["name"])
                for left, right in zip(chinese["params"], english["params"], strict=True):
                    self.assertNotEqual(left["label"], right["label"])
                    self.assertEqual(left["choices"], right["choices"])
                    if left["key"] in ("mode", "style"):
                        self.assertNotEqual(left["choice_labels"], right["choice_labels"])
