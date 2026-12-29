import json
import string
import unittest
from pathlib import Path
from unittest.mock import patch

from toolbox.tools import build_registry


class MiscTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def convert(self, tool, **params):
        result = self.registry.run(f"misc.{tool}", params)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, tool, code, **params):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"misc.{tool}", params, lang)
            self.assertEqual(set(result), {"ok", "error"})
            self.assertIs(result["ok"], False)
            self.assertEqual(set(result["error"]), {"code", "message"})
            self.assertEqual(result["error"]["code"], code)
            message = result["error"]["message"]
            self.assertTrue(message.strip())
            self.assertNotIn("Traceback", message)
            self.assertNotIn("{field}", message)
            messages.append(message)
        self.assertNotEqual(*messages)
        return messages

    def test_registry_includes_six_bilingual_tools(self):
        tools = [tool for tool in self.registry.list_tools() if tool["group"] == "misc"]
        self.assertEqual([tool["id"] for tool in tools], [
            "misc.color", "misc.endian", "misc.codepage", "misc.randstr", "misc.naming",
            "misc.uuid",
        ])
        for chinese in tools:
            english = self.registry.get(chinese["id"], "en")
            self.assertEqual(chinese["group_name"], "杂项工具")
            self.assertEqual(english["group_name"], "Miscellaneous tools")
            self.assertRegex(chinese["name"], r"[一-鿿]")
            self.assertRegex(english["name"], "[a-zA-Z]")
            self.assertNotEqual(chinese["name"], english["name"])
            for left, right in zip(chinese["params"], english["params"], strict=True):
                self.assertEqual(left["key"], right["key"])
                self.assertRegex(left["label"], r"[一-鿿]")
                self.assertRegex(right["label"], "[a-zA-Z]")
                self.assertNotEqual(left["label"], right["label"])

    def test_choice_labels_exist_without_fallback(self):
        directory = Path(__file__).resolve().parents[1] / "toolbox" / "locales"
        for lang in ("zh-CN", "en"):
            catalog = json.loads((directory / f"{lang}.json").read_text(encoding="utf-8"))
            for tool in self.registry.list_tools(lang):
                if tool["group"] != "misc":
                    continue
                for param in tool["params"]:
                    for choice in param["choices"]:
                        label = catalog[f"choice.{choice}"]
                        self.assertTrue(label.strip())
                        self.assertEqual(param["choice_labels"][choice], label)

    def test_color_normalizes_all_inputs(self):
        expected = {"hex": "#336699", "rgb": "rgb(51, 102, 153)", "hsl": "hsl(210, 50%, 40%)"}
        for value in ("#369", " #336699 ", "RGB(51,102, 153)", "hsl(210deg,50%,40%)"):
            with self.subTest(value=value):
                self.assertEqual(self.convert("color", value=value), expected)
        self.assertEqual(self.convert("color", value="#aBc", target="hex"), "#AABBCC")

    def test_color_limits_percentages_and_hue_wrapping(self):
        for value, expected in (
            ("rgb(100%, 50%, 0%)", "#FF8000"), ("hsl(210,100%,50%)", "#0080FF"),
            ("hsl(-120, 100%, 50%)", "#0000FF"), ("hsl(360,100%,50%)", "#FF0000"),
        ):
            self.assertEqual(self.convert("color", value=value, target="hex"), expected)
        self.assertEqual(self.convert("color", value="#000", target="hsl"), "hsl(0, 0%, 0%)")
        self.assertEqual(self.convert("color", value="#fff", target="rgb"), "rgb(255, 255, 255)")

    def test_color_hsl_round_trip_preserves_byte_precision(self):
        for value in ("#010203", "#ABCDEF", "#FE0102", "#808080", "#123456"):
            hsl = self.convert("color", value=value, source="hex", target="hsl")
            self.assertEqual(self.convert("color", value=hsl, source="hsl", target="hex"), value)

    def test_color_errors(self):
        for value in ("#1234", "#ggg", "rgb(1,2)", "hsl(0,50,50)", "rgb(nan,1,2)", " "):
            self.assert_error("color", "invalid_color", value=value)
        for value in ("rgb(256, 0, 0)", "rgb(0, -1, 0)", "hsl(0,101%,50%)", "hsl(0,0%,-1%)"):
            self.assert_error("color", "color_range", value=value)
        self.assert_error("color", "invalid_color", value="#abc", source="rgb")
        self.assert_error("color", "invalid_enum", value="#abc", target="cmyk")

    def test_color_rejects_alpha_forms(self):
        for value in ("#1234", "#11223344", "rgba(1, 2, 3, 0.5)", "rgb(1, 2, 3, 0.5)"):
            with self.subTest(value=value):
                self.assert_error("color", "invalid_color", value=value)

    def test_endian_integer_swap_keeps_fixed_width(self):
        for bits, value, expected in (
            (16, "4660", "3412"), ("32", "0x12345678", "78563412"),
            (64, "0x0123456789abcdef", "efcdab8967452301"), (32, "1", "01000000"),
        ):
            with self.subTest(bits=bits):
                data = self.convert("endian", bits=bits, value=value)
                self.assertEqual(data["bits"], int(bits))
                self.assertEqual(data["output_hex"], expected)
                self.assertEqual(data["result"], int(expected, 16))

    def test_endian_display_shows_both_orders(self):
        expected = {"bits": 32, "big_endian": "00112233", "little_endian": "33221100"}
        self.assertEqual(self.convert("endian", value="0x112233", operation="display"), expected)
        for order, value in (("big", "00 11 22 33"), ("little", "33221100")):
            data = self.convert("endian", mode="hex", operation="display", byte_order=order, value=value)
            self.assertEqual(data, expected)

    def test_endian_swaps_whole_byte_strings_not_nibbles(self):
        data = self.convert("endian", mode="hex", operation="swap", value="0x00 ab CD")
        self.assertEqual(data, {"bits": 24, "input_hex": "00abcd", "output_hex": "cdab00"})
        raw = "00" + "fa" * 4096
        self.assertEqual(self.convert("endian", mode="hex", value=raw)["output_hex"], "fa" * 4096 + "00")

    def test_endian_integer_limits(self):
        for bits in (16, 32, 64):
            data = self.convert("endian", value=str((1 << bits) - 1), bits=bits)
            self.assertEqual(data["output_hex"], "ff" * (bits // 8))
            self.assert_error("endian", "endian_integer_range", value=str(1 << bits), bits=bits)
        self.assert_error("endian", "invalid_endian_bits", value="42", bits=24)
        for value in ("-1", "0x", "123.5", "0xGG"):
            self.assert_error("endian", "invalid_endian_value", value=value)

    def test_endian_rejects_malformed_bytes(self):
        for value in (" ", "abc", "xx", "a b", "0x", "00zz", "12-3-4"):
            self.assert_error("endian", "invalid_endian_hex", mode="hex", value=value)

    def test_endian_rejects_odd_length_byte_strings(self):
        for value in ("abc", "0xabc", "12 3"):
            with self.subTest(value=value):
                self.assert_error("endian", "invalid_endian_hex", mode="hex", value=value)

    def test_endian_validates_width_even_for_hex_display(self):
        self.assert_error(
            "endian", "invalid_endian_bits", mode="hex", value="00 11", bits=24,
        )

    def test_codepage_transcodes_all_six_encodings(self):
        vectors = {
            "utf-8": "41", "gbk": "41", "gb18030": "41", "latin-1": "41",
            "utf-16le": "4100", "utf-16be": "0041",
        }
        for source, raw in vectors.items():
            for target, expected in vectors.items():
                with self.subTest(source=source, target=target):
                    data = self.convert("codepage", text=raw, mode="convert_hex", source=source, target=target)
                    self.assertEqual(data, {"text": "A", "hex": expected})

    def test_codepage_non_ascii_and_explicit_utf16_order(self):
        for source, target, text, expected in (
            ("utf-8", "gbk", "中文", "d6d0cec4"), ("latin-1", "utf-8", "é", "c3a9"),
            ("utf-8", "latin-1", "é", "e9"), ("gbk", "utf-16le", "中", "2d4e"),
            ("utf-16le", "utf-16be", "中", "4e2d"), ("utf-8", "gb18030", "\U00010000", "90308130"),
        ):
            with self.subTest(target=target):
                data = self.convert("codepage", text=text, source=source, target=target)
                self.assertEqual(data, {"text": text, "hex": expected})
                decoded = self.convert("codepage", text=expected, mode="convert_hex", source=target)
                self.assertEqual(decoded["text"], text)

    def test_codepage_repair_restores_original_bytes(self):
        for source, text, expected, raw in (
            ("gbk", "浣犲ソ", "你好", "e4bda0e5a5bd"), ("latin-1", "cafÃ©", "café", "636166c3a9"),
        ):
            data = self.convert("codepage", text=text, mode="repair", source=source, target="utf-8")
            self.assertEqual(data, {"text": expected, "hex": raw})
        self.assert_error("codepage", "irreversible_text", text="\ufffd", mode="repair")

    def test_codepage_invalid_bytes_include_encoding_and_offset(self):
        for source, raw, offset in (
            ("utf-8", "41 ff", 1), ("gbk", "81", 0), ("gb18030", "90 30", 0),
            ("utf-16le", "41 00 ff", 2), ("utf-16be", "d8 00", 0),
        ):
            messages = self.assert_error(
                "codepage", "invalid_codepage_bytes", mode="convert_hex", source=source, text=raw,
            )
            for message in messages:
                self.assertIn(f"{source.upper()} @ {offset}", message)

    def test_codepage_reports_invalid_hex_and_unmappable_text(self):
        for text in ("a", "zz", "中", "0x12", "4 1"):
            self.assert_error("codepage", "invalid_codepage_hex", text=text, mode="convert_hex")
        self.assert_error("codepage", "invalid_enum", text="abc", source="utf-7")
        self.assert_error("codepage", "unmappable_character", text="中", source="latin-1")
        messages = self.assert_error("codepage", "unmappable_character", text="😀", target="gbk")
        for message in messages:
            self.assertIn("U+1F600", message)
        self.assert_error("codepage", "invalid_codepage_bytes", text="ÿ", mode="repair", source="latin-1")

    def test_codepage_strips_matching_utf16_bom(self):
        for charset, bom, payload in (("utf-16le", "fffe", "4100"), ("utf-16be", "feff", "0041")):
            with self.subTest(charset=charset):
                data = self.convert(
                    "codepage", text=bom + payload, mode="convert_hex",
                    source=charset, target="utf-8",
                )
                self.assertEqual(data, {"text": "A", "hex": "41"})

    def test_randstr_alphabets_and_length(self):
        alphanumeric = string.ascii_letters + string.digits
        alphabets = {
            "letters": string.ascii_letters, "digits": string.digits,
            "upper": string.ascii_uppercase, "lower": string.ascii_lowercase,
            "symbols": string.punctuation, "hex": "0123456789abcdef", "base64": alphanumeric + "+/",
            "alphanumeric": alphanumeric, "all_chars": alphanumeric + string.punctuation,
        }
        self.assertEqual(len(self.convert("randstr")), 16)
        for charset, allowed in alphabets.items():
            with self.subTest(charset=charset):
                value = self.convert("randstr", length="63", charset=charset)
                self.assertEqual(len(value), 63)
                self.assertLessEqual(set(value), set(allowed))

    def test_randstr_uses_secrets_for_each_character(self):
        with patch("secrets.choice", side_effect=["a", "b", "c"]) as choose:
            self.assertEqual(self.convert("randstr", length=3, charset="lower"), "abc")
            self.assertEqual(choose.call_count, 3)
            choose.assert_called_with(string.ascii_lowercase)

    def test_randstr_errors_before_generation(self):
        with patch("secrets.choice") as choose:
            self.assert_error("randstr", "randstr_invalid_length", length=-1)
            self.assert_error("randstr", "randstr_length_too_large", length=1_048_577)
            for length in (True, "", "1.2"):
                self.assert_error("randstr", "invalid_int", length=length)
            self.assert_error("randstr", "invalid_enum", charset="unknown")
            choose.assert_not_called()

    def test_naming_converts_between_every_pair(self):
        forms = {
            "snake_case": "my_http_server", "camelCase": "myHttpServer", "PascalCase": "MyHttpServer",
            "kebab-case": "my-http-server", "CONSTANT_CASE": "MY_HTTP_SERVER", "Title Case": "My Http Server",
        }
        for text in forms.values():
            for target, expected in forms.items():
                with self.subTest(text=text, target=target):
                    self.assertEqual(self.convert("naming", text=text, target=target), expected)

    def test_naming_handles_acronyms_digits_and_separators(self):
        self.assertEqual(self.convert("naming", text="XMLHttpRequest"), "xmlHttpRequest")
        actual = self.convert("naming", text="__parseHTTP2Response--ID  ", target="snake_case")
        self.assertEqual(actual, "parse_http_2_response_id")
        self.assertEqual(self.convert("naming", text="用户_名称", target="Title Case"), "用户 名称")

    def test_naming_keeps_numeric_words_and_collapses_separators(self):
        cases = (
            ("version 2 alpha", "snake_case", "version_2_alpha"),
            ("version 2 alpha", "camelCase", "version2Alpha"),
            ("HTTP2Server", "CONSTANT_CASE", "HTTP_2_SERVER"),
            ("foo---bar___baz", "Title Case", "Foo Bar Baz"),
        )
        for text, target, expected in cases:
            with self.subTest(text=text, target=target):
                self.assertEqual(self.convert("naming", text=text, target=target), expected)

    def test_naming_invalid_names_and_style(self):
        for text in ("  ", "--__", "a/b", "hello!", "\x00"):
            self.assert_error("naming", "invalid_name", text=text)
        self.assert_error("naming", "invalid_enum", text="name", target="flat")

    def test_empty_inputs(self):
        self.assert_error("color", "required", value="")
        self.assert_error("endian", "required", value="")
        self.assert_error("naming", "required", text="")
        self.assertEqual(self.convert("codepage", text=""), {"text": "", "hex": ""})
        self.assertEqual(self.convert("randstr", length=0), "")

    def test_oversized_inputs(self):
        self.assert_error("color", "misc_input_too_large", value="#" + "0" * 128)
        self.assert_error("endian", "misc_input_too_large", value="1" * 129)
        self.assert_error("endian", "misc_input_too_large", value="00" * 524_289, mode="hex")
        self.assert_error("codepage", "misc_input_too_large", text="中" * 1_048_577)
        self.assert_error("naming", "misc_input_too_large", text="a" * 4097)


if __name__ == "__main__":
    unittest.main()
