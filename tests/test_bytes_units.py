import re
import unittest

from toolbox.tools import build_registry
from toolbox.tools.numeric.bytes_units import UNITS


class BytesUnitsTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def convert(self, value, from_unit, to_unit, lang="zh-CN"):
        result = self.registry.run(
            "numeric.bytes",
            {"value": value, "from_unit": from_unit, "to_unit": to_unit},
            lang,
        )
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, code, **inputs):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run("numeric.bytes", inputs, lang)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_binary_and_decimal_vectors(self):
        cases = [
            ("1", "KiB", "B", "1024"),
            ("8", "bit", "B", "1"),
            ("1", "MB", "B", "1000000"),
            ("1", "MiB", "B", "1048576"),
            ("1", "GiB", "B", "1073741824"),
            ("1.5", "MiB", "B", "1572864"),
            ("1", "TiB", "GiB", "1024"),
            ("1", "GB", "MB", "1000"),
            ("1024", "KiB", "MiB", "1"),
            ("1", "Kibit", "bit", "1024"),
            ("1", "MiB", "Kibit", "8192"),
            ("1", "MiB", "bit", "8388608"),
            ("1", "PB", "TB", "1000"),
            ("1", "PiB", "TiB", "1024"),
        ]
        for value, source, target, expected in cases:
            with self.subTest(value=value, source=source, target=target):
                data = self.convert(value, source, target)
                self.assertEqual(data["result"], expected)
                self.assertEqual(data["from_unit"], source)
                self.assertEqual(data["to_unit"], target)
                self.assertEqual(data["value"], value)

    def test_bits_and_bytes_exact_strings(self):
        data = self.convert("1", "KiB", "MiB")
        self.assertEqual(data["bits"], "8192")
        self.assertEqual(data["bytes"], "1024")
        data = self.convert("1.5", "MiB", "B")
        self.assertEqual(data["bits"], "12582912")
        self.assertEqual(data["bytes"], "1572864")
        # 小数输入的精确 bit/byte 值保留小数。
        data = self.convert("1.5", "bit", "B")
        self.assertEqual(data["bits"], "1.5")
        self.assertEqual(data["bytes"], "0.1875")

    def test_bidirectional_consistency(self):
        # 选择二进制/十进制换算后仍为有限短小数、可精确往返的单位对。
        pairs = [("KiB", "MB"), ("Mibit", "MiB"), ("KB", "KiB"), ("Kibit", "KiB"), ("B", "bit")]
        for source, target in pairs:
            with self.subTest(pair=(source, target)):
                forward = self.convert("123.456", source, target)
                backward = self.convert(forward["result"], target, source)
                self.assertEqual(backward["result"], "123.456")

    def test_large_number_without_precision_loss(self):
        data = self.convert("1000000000000000000000000000000", "B", "KiB")
        self.assertEqual(data["result"], "976562500000000000000000000")
        self.assertEqual(data["bits"], "8000000000000000000000000000000")
        self.assertEqual(data["bytes"], "1000000000000000000000000000000")

    def test_result_capped_to_28_significant_digits(self):
        data = self.convert("1.2345678901234567890123456789", "KB", "KiB")
        self.assertEqual(data["result"], "1.205632705198688270519868827")
        significant = re.sub(r"[^1-9]", "", data["result"].lstrip("0").replace(".", ""))
        self.assertLessEqual(len(significant), 28)
        # bit/Byte 精确值不受 28 位显示上限影响。
        self.assertEqual(data["bytes"], "1234.5678901234567890123456789")
        self.assertEqual(data["bits"], "9876.5431209876543120987654312")

    def test_ascii_digits_only_with_whitespace_and_trailing_dot(self):
        # F-N2：仅接受 ASCII 十进制数字；首尾空白 strip，允许 “1.” 尾点写法。
        self.assertEqual(self.convert(" 12 ", "B", "B")["value"], "12")
        self.assertEqual(self.convert("1.", "B", "B")["value"], "1")
        self.assert_error("invalid_decimal", value="１２３", from_unit="B", to_unit="B")

    def test_input_length_boundary_128_accepted_129_rejected(self):
        data = self.convert("1" * 128, "B", "B")
        self.assertEqual(data["value"], "1" * 128)
        self.assert_error("invalid_decimal", value="1" * 129, from_unit="B", to_unit="B")

    def test_28_significant_digit_round_half_even_kat(self):
        # B→B 不引入换算因子，直接锁定 _format_result 的五成双舍入。
        # 29 位有效数字、末位恰为 5：保留位为偶数 8 时舍掉。
        even_kept = self.convert(
            "0.12345678901234567890123456785", "B", "B"
        )
        self.assertEqual(even_kept["result"], "0.1234567890123456789012345678")
        # 保留位为奇数 9 时入一位并产生连续进位，尾零由固定写法去掉。
        odd_kept = self.convert(
            "0.12345678901234567890123456795", "B", "B"
        )
        self.assertEqual(odd_kept["result"], "0.123456789012345678901234568")

    def test_invalid_and_negative(self):
        self.assert_error("negative_number", value="-1", from_unit="B", to_unit="KiB")
        self.assert_error("negative_number", value="-0.01", from_unit="B", to_unit="KiB")
        for bad in ("abc", "1e3", "NaN", "Infinity", "1.2.3", "  ", "0x10", "1" * 129):
            with self.subTest(bad=bad):
                self.assert_error("invalid_decimal", value=bad, from_unit="B", to_unit="KiB")

    def test_bilingual_choices(self):
        self.assertEqual(len(UNITS), 16)
        for lang in ("zh-CN", "en"):
            tool = self.registry.get("numeric.bytes", lang)
            self.assertEqual(tool["group"], "numeric")
            params = {p["key"]: p for p in tool["params"]}
            for key in ("from_unit", "to_unit"):
                self.assertEqual(params[key]["choices"], list(UNITS))
                labels = params[key]["choice_labels"]
                self.assertEqual(set(labels), set(UNITS))
                self.assertTrue(all(labels.values()))
        zh = self.registry.get("numeric.bytes", "zh-CN")
        en = self.registry.get("numeric.bytes", "en")
        self.assertNotEqual(zh["name"], en["name"])
        self.assertNotEqual(
            zh["params"][1]["choice_labels"]["KiB"], en["params"][1]["choice_labels"]["KiB"]
        )
