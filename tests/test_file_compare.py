import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from toolbox.tools import build_registry


EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class FileCompareTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()
        # F-N5：临时目录建在系统 temp（不再污染项目根），目录名与文件名均含中文和空格。
        self.tmp = Path(tempfile.mkdtemp(prefix="toolbox-compare-"))
        self.sub = self.tmp / "中文 目录"
        self.sub.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, data):
        path = self.sub / name
        path.write_bytes(data)
        return path

    def compare(self, path_a, path_b, algorithm="sha256", lang="zh-CN"):
        result = self.registry.run(
            "hash.compare",
            {"path_a": str(path_a), "path_b": str(path_b), "algorithm": algorithm},
            lang,
        )
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, code, field, path_a, path_b, algorithm="sha256"):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(
                "hash.compare",
                {"path_a": str(path_a), "path_b": str(path_b), "algorithm": algorithm},
                lang,
            )
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], code)
            self.assertIn(field, result["error"]["message"])
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_identical_files(self):
        data = "中文内容 abc 123".encode("utf-8")
        a = self.write("a 文件.bin", data)
        b = self.write("b 文件.bin", data)
        result = self.compare(a, b)
        self.assertTrue(result["identical"])
        self.assertEqual(result["size_a"], len(data))
        self.assertEqual(result["size_b"], len(data))
        self.assertIsNone(result["first_difference_offset"])
        self.assertEqual(result["hash_a"], hashlib.sha256(data).hexdigest())
        self.assertEqual(result["hash_b"], result["hash_a"])
        # 与既有 hash.file 工具结果一致。
        single = self.registry.run("hash.file", {"path": str(a), "algorithm": "sha256"})
        self.assertEqual(result["hash_a"], single["data"])

    def test_different_content_reports_offset(self):
        a = self.write("a.bin", b"0123456789")
        b = self.write("b.bin", b"0123X56789")
        result = self.compare(a, b)
        self.assertFalse(result["identical"])
        self.assertEqual(result["first_difference_offset"], 4)
        self.assertNotEqual(result["hash_a"], result["hash_b"])
        self.assertEqual(result["size_a"], 10)
        self.assertEqual(result["size_b"], 10)

    def test_different_sizes(self):
        a = self.write("a.bin", b"abcdef")
        b = self.write("b.bin", b"abc")
        result = self.compare(a, b)
        self.assertFalse(result["identical"])
        self.assertEqual(result["size_a"], 6)
        self.assertEqual(result["size_b"], 3)
        self.assertEqual(result["first_difference_offset"], 3)

    def test_empty_files(self):
        a = self.write("empty-a.bin", b"")
        b = self.write("empty-b.bin", b"")
        result = self.compare(a, b)
        self.assertTrue(result["identical"])
        self.assertEqual(result["size_a"], 0)
        self.assertEqual(result["hash_a"], EMPTY_SHA256)
        self.assertIsNone(result["first_difference_offset"])

    def test_same_path_self_compare(self):
        a = self.write("same.bin", b"same bytes")
        result = self.compare(a, a)
        self.assertTrue(result["identical"])
        self.assertEqual(result["first_difference_offset"], None)

    def test_crc32_algorithm(self):
        a = self.write("a.bin", b"123456789")
        b = self.write("b.bin", b"123456789")
        result = self.compare(a, b, algorithm="crc32")
        self.assertTrue(result["identical"])
        self.assertEqual(result["algorithm"], "crc32")
        self.assertEqual(result["hash_a"], "cbf43926")

    def test_large_files_across_chunks(self):
        block = bytes((index * 7 + 3) % 256 for index in range(4096))
        content = block * 80  # 320 KiB，超过 256 KiB 分块大小
        a = self.write("large-a.bin", content)
        changed = bytearray(content)
        changed[280_000] ^= 0xFF
        b = self.write("large-b.bin", bytes(changed))
        result = self.compare(a, b)
        self.assertFalse(result["identical"])
        self.assertEqual(result["first_difference_offset"], 280_000)
        self.assertEqual(result["size_a"], len(content))
        self.assertEqual(result["hash_a"], hashlib.sha256(content).hexdigest())
        self.assertEqual(result["hash_b"], hashlib.sha256(bytes(changed)).hexdigest())

        same = self.write("large-c.bin", content)
        identical = self.compare(a, same)
        self.assertTrue(identical["identical"])
        self.assertIsNone(identical["first_difference_offset"])

    def test_exact_chunk_boundary_and_first_difference_in_second_block(self):
        # 256 KiB 分块边界两侧（F 报告 5.3#6 补充分块矩阵）。
        chunk = 256 * 1024
        first_block = bytes((index * 13 + 5) % 256 for index in range(chunk))

        # 恰好一个分块：完全相同，无差异偏移。
        one_a = self.write("one-a.bin", first_block)
        one_b = self.write("one-b.bin", first_block)
        identical = self.compare(one_a, one_b)
        self.assertTrue(identical["identical"])
        self.assertIsNone(identical["first_difference_offset"])

        # 恰好 256KiB + 1 字节：差异在第二块首字节，偏移恰为 256KiB。
        two = first_block + b"Z"
        two_a = self.write("two-a.bin", two)
        changed_first = bytearray(two)
        changed_first[chunk] = ord("Y")
        two_b = self.write("two-b.bin", bytes(changed_first))
        boundary = self.compare(two_a, two_b)
        self.assertFalse(boundary["identical"])
        self.assertEqual(boundary["first_difference_offset"], chunk)

        # 第二块中部出现首差：偏移为 chunk + 50。
        three = first_block + bytes(range(51))
        three_a = self.write("three-a.bin", three)
        changed_mid = bytearray(three)
        changed_mid[chunk + 50] ^= 0xFF
        three_b = self.write("three-b.bin", bytes(changed_mid))
        middle = self.compare(three_a, three_b)
        self.assertFalse(middle["identical"])
        self.assertEqual(middle["first_difference_offset"], chunk + 50)

    def test_missing_and_directory_errors_identify_field(self):
        existing = self.write("exists.bin", b"x")
        missing = self.sub / "missing.bin"
        self.assert_error("file_not_found", "path_a", missing, existing)
        self.assert_error("file_not_found", "path_b", existing, missing)
        self.assert_error("not_regular_file", "path_a", self.sub, existing)
        self.assert_error("not_regular_file", "path_b", existing, self.sub)

    def test_bilingual_metadata(self):
        for lang in ("zh-CN", "en"):
            tool = self.registry.get("hash.compare", lang)
            self.assertEqual(tool["group"], "hash")
            self.assertEqual([p["key"] for p in tool["params"]], ["path_a", "path_b", "algorithm"])
            self.assertEqual(tool["params"][2]["choices"], ["md5", "sha1", "sha256", "sha512", "crc32"])
        zh = self.registry.get("hash.compare", "zh-CN")
        en = self.registry.get("hash.compare", "en")
        self.assertNotEqual(zh["name"], en["name"])
        self.assertNotEqual(zh["params"][0]["label"], en["params"][0]["label"])
