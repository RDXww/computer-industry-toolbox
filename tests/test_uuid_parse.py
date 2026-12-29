import unittest
import uuid

from toolbox.tools import build_registry


FIXED = "550e8400-e29b-41d4-a716-446655440000"


class UuidParseTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def parse(self, value, lang="zh-CN"):
        result = self.registry.run("misc.uuid", {"value": value}, lang)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, code, value):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run("misc.uuid", {"value": value}, lang)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_standard_v4(self):
        data = self.parse(FIXED)
        self.assertTrue(data["valid"])
        self.assertEqual(data["canonical"], FIXED)
        self.assertEqual(data["hex"], FIXED.replace("-", ""))
        self.assertEqual(data["urn"], f"urn:uuid:{FIXED}")
        self.assertEqual(data["braced"], "{" + FIXED + "}")
        self.assertEqual(data["version"], 4)
        self.assertEqual(data["variant"], uuid.RFC_4122)
        self.assertTrue(data["rfc4122_variant"])
        self.assertFalse(data["nil"])
        self.assertFalse(data["max"])

    def test_accepts_hex_braces_urn_and_uppercase(self):
        expected = self.parse(FIXED)
        variants = [
            FIXED.replace("-", ""),
            "{" + FIXED + "}",
            "urn:uuid:" + FIXED,
            "URN:UUID:" + FIXED.upper(),
            "{" + FIXED.upper() + "}",
            "  " + FIXED + "  ",
            "{urn:uuid:" + FIXED + "}",
        ]
        for value in variants:
            with self.subTest(value=value):
                self.assertEqual(self.parse(value), expected)

    def test_nil_uuid(self):
        data = self.parse("00000000-0000-0000-0000-000000000000")
        self.assertTrue(data["nil"])
        self.assertIsNone(data["version"])
        self.assertFalse(data["max"])
        self.assertEqual(data["canonical"], "00000000-0000-0000-0000-000000000000")

    def test_max_uuid(self):
        data = self.parse("ffffffff-ffff-ffff-ffff-ffffffffffff")
        self.assertTrue(data["max"])
        self.assertFalse(data["nil"])
        self.assertEqual(data["hex"], "f" * 32)

    def test_empty_string_is_required_by_protocol(self):
        # 全局参数绑定契约：必填文本为空字符串时先返回 required，不会进入工具。
        result = self.registry.run("misc.uuid", {"value": ""})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "required")

    def test_invalid_inputs(self):
        for value in (
            "   ",
            "not-a-uuid",
            "550e8400-e29b-41d4-a716-44665544000",
            "550e8400-e29b-41d4-a716-4466554400000",
            "550e8400e29b41d4a71644665544000",
            "550e8400-e29b-41d4-a716-44665544000g",
            "550e8400-e29b-41d4-a716446655440000",
            "550e8400e29b-41d4-a716-446655440000",
            "{550e8400-e29b-41d4-a716-446655440000",
            "550e8400-e29b-41d4-a716-446655440000}",
            "urn:uuid:not-hex",
        ):
            with self.subTest(value=value):
                self.assert_error("invalid_uuid", value)

    def test_bilingual_metadata(self):
        for lang in ("zh-CN", "en"):
            tool = self.registry.get("misc.uuid", lang)
            self.assertEqual(tool["group"], "misc")
            self.assertEqual([p["key"] for p in tool["params"]], ["value"])
            self.assertTrue(tool["name"])
        zh = self.registry.get("misc.uuid", "zh-CN")
        en = self.registry.get("misc.uuid", "en")
        self.assertNotEqual(zh["name"], en["name"])
        self.assertNotEqual(zh["params"][0]["label"], en["params"][0]["label"])
