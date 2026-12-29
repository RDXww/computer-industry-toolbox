import sys
import unittest
from itertools import permutations

from toolbox.tools import build_registry


class NumericTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def calculate(self, tool, **inputs):
        result = self.registry.run(f"numeric.{tool}", inputs)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, tool, code, **inputs):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"numeric.{tool}", inputs, lang)
            self.assertIs(result["ok"], False, result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_all_base_pairs(self):
        forms = {"2": "11111111", "8": "377", "10": "255", "16": "ff", "36": "73"}
        for source, target in permutations(forms, 2):
            with self.subTest(source=source, target=target):
                result = self.calculate("base", value=forms[source], from_base=source, to_base=target)
                self.assertEqual(result, forms[target])

    def test_zero_signs_prefixes_and_letters(self):
        for base in ("2", "8", "10", "16", "36"):
            self.assertEqual(self.calculate("base", value="-000", from_base=base, to_base=base), "0")
        self.assertEqual(self.calculate("base", value="-0XfF", from_base="16", to_base="10"), "-255")
        self.assertEqual(self.calculate("base", value="+0o17", from_base="8"), "1111")
        self.assertEqual(self.calculate("base", value="-Zz", from_base="36", to_base="10"), "-1295")

    def test_ten_thousand_digit_integer_without_changing_limit(self):
        get_limit = getattr(sys, "get_int_max_str_digits", lambda: None)
        before = get_limit()
        value = "-" + "9" * 10_000
        expected = format(1 - 10 ** 10_000, "x")
        self.assertEqual(self.calculate("base", value=value, to_base="16"), expected)
        self.assertEqual(self.calculate("base", value=expected, from_base="16", to_base="10"), value)
        self.assertEqual(get_limit(), before)

    def test_large_base36_with_internal_zero_blocks(self):
        digits = "1" + "0" * 5_000 + "z"
        expected = format(36 ** 5_001 + 35, "b")
        self.assertEqual(self.calculate("base", value=digits, from_base="36"), expected)
        self.assertEqual(self.calculate("base", value=expected, from_base="2", to_base="36"), digits)

    def test_invalid_integer_or_base(self):
        for text, base in (("2", "2"), ("8", "8"), ("0x0x1", "16"), ("1.5", "10"), ("-", "36")):
            with self.subTest(text=text):
                self.assert_error("base", "invalid_integer", value=text, from_base=base)
        self.assert_error("base", "invalid_enum", value="1", to_base="3")

    def test_bitwise_boolean_operations(self):
        for operation, expected in (("and", "8"), ("or", "14"), ("xor", "6")):
            with self.subTest(op=operation):
                actual = self.calculate("bitwise", op=operation, left="12", right="10")
                self.assertEqual(actual, expected)
        self.assertEqual(self.calculate("bitwise", op="not", left="0"), "-1")
        self.assertEqual(self.calculate("bitwise", op="not", left="-1"), "0")
        self.assertEqual(self.calculate("bitwise", op="and", left="-1", right="ff", base="16"), "ff")

    def test_arithmetic_shifts(self):
        self.assertEqual(self.calculate("bitwise", op="shr", left="-9", right="2"), "-3")
        self.assertEqual(self.calculate("bitwise", op="shl", left="-4", right="0"), "-4")
        self.assertEqual(self.calculate("bitwise", op="shl", left="1", right="10", base="16"), "400")
        self.assertEqual(self.calculate("bitwise", op="shr", left="1", right="9" * 5000), "0")

    def test_bitwise_large_integer(self):
        value = "1" + "0" * 5_000
        self.assertEqual(self.calculate("bitwise", op="shl", left=value, right="1"), "2" + "0" * 5_000)
        self.assertEqual(self.calculate("bitwise", op="xor", left=value, right=value), "0")

    def test_missing_operand_and_invalid_shifts(self):
        self.assert_error("bitwise", "required", op="xor", left="1")
        self.assert_error("bitwise", "invalid_integer", op="or", left="2", right="bad")
        self.assert_error("bitwise", "negative_shift", op="shr", left="1", right="-2")
        self.assert_error("bitwise", "shift_too_large", op="shl", left="1", right="99999999999999")

    def test_point_one_fields_exact_value_and_reverse(self):
        vectors = (
            ("single", "0x3dcccccd", "01111011", "10011001100110011001101",
             "0.100000001490116119384765625"),
            ("double", "0x3fb999999999999a", "01111111011",
             "1001100110011001100110011001100110011001100110011010",
             "0.1000000000000000055511151231257827021181583404541015625"),
        )
        for precision, hex_value, exponent, mantissa, exact in vectors:
            with self.subTest(precision=precision):
                data = self.calculate("ieee754", value="0.1", precision=precision)
                self.assertEqual(data["hex"], hex_value)
                self.assertEqual(data["sign"], "0")
                self.assertEqual(data["exponent"], exponent)
                self.assertEqual(data["mantissa"], mantissa)
                self.assertEqual(data["grouped"], f"0 | {exponent} | {mantissa}")
                self.assertEqual(data["bits"], "0" + exponent + mantissa)
                self.assertEqual(data["exact"], exact)
                for field in ("bits", "grouped", "hex"):
                    decoded = self.calculate("ieee754", value=data[field], mode="decode", precision=precision)
                    self.assertEqual(decoded, data)

    def test_signed_zero_and_negative_number(self):
        for precision, width in (("single", 32), ("double", 64)):
            for value, sign in (("0", "0"), ("-0", "1")):
                data = self.calculate("ieee754", value=value, precision=precision)
                self.assertEqual(data["bits"], sign + "0" * (width - 1))
                decoded = self.calculate("ieee754", value=data["bits"], precision=precision, mode="decode")
                self.assertEqual(decoded["value"], value + ".0")
        self.assertEqual(self.calculate("ieee754", value="-2.5")["hex"], "0xc004000000000000")

    def test_largest_finite_and_smallest_subnormal(self):
        for precision, largest, smallest in (
            ("single", "0x7f7fffff", "0x00000001"),
            ("double", "0x7fefffffffffffff", "0x0000000000000001"),
        ):
            for pattern in (largest, smallest):
                with self.subTest(pattern=pattern):
                    decoded = self.calculate("ieee754", precision=precision, mode="decode", value=pattern)
                    encoded = self.calculate("ieee754", precision=precision, value=decoded["exact"])
                    self.assertEqual(encoded["hex"], pattern)

    def test_single_precision_midpoint_rounding(self):
        midpoint = "1.000000059604644775390625"
        for value, expected in ((midpoint, "0x3f800000"), (midpoint + "1", "0x3f800001")):
            self.assertEqual(self.calculate("ieee754", value=value, precision="single")["hex"], expected)

    def test_infinity_and_nan_preserve_raw_bits(self):
        for pattern, expected in (("0xff800000", "-inf"), ("0x7fc00042", "nan")):
            data = self.calculate("ieee754", precision="single", mode="decode", value=pattern)
            self.assertEqual(data["value"], expected)
            self.assertEqual(data["hex"], pattern)

    def test_invalid_float_and_pattern(self):
        self.assert_error("ieee754", "invalid_float", value="abc")
        self.assert_error("ieee754", "float_overflow", value="1e40", precision="single")
        self.assert_error("ieee754", "float_overflow", value="1e999")
        for value in ("0x00", "101", "0" * 63 + "2", "00 | 0 | " + "0" * 61):
            self.assert_error("ieee754", "invalid_bit_pattern", mode="decode", value=value)

    def test_bilingual_group_and_options(self):
        for tool in ("base", "bitwise", "ieee754"):
            zh = self.registry.get(f"numeric.{tool}", "zh-CN")
            en = self.registry.get(f"numeric.{tool}", "en")
            self.assertEqual(zh["group_name"], "数值与位运算")
            self.assertNotEqual(zh["group_name"], en["group_name"])
            for left, right in zip(zh["params"], en["params"], strict=True):
                self.assertNotEqual(left["label"], right["label"])
                for choice in left["choices"]:
                    self.assertNotEqual(left["choice_labels"][choice], right["choice_labels"][choice])
