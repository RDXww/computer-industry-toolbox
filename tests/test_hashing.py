import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from toolbox.tools import build_registry


EMPTY_DIGESTS = {
    "md5": "d41d8cd98f00b204e9800998ecf8427e",
    "sha1": "da39a3ee5e6b4b0d3255bfef95601890afd80709",
    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "sha512": (
        "cf83e1357eefb8bdf1542850d66d8007d620e4050b5715dc83f4a921d36ce9ce"
        "47d0d13c5d85f2b0ff8318d2877eec2f63b931bd47417a81a538327af927da3e"
    ),
    "crc32": "00000000",
}
ABC_DIGESTS = {
    "md5": "900150983cd24fb0d6963f7d28e17f72",
    "sha1": "a9993e364706816aba3e25717850c26c9cd0d89d",
    "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    "sha512": (
        "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a"
        "2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f"
    ),
    "crc32": "352441c2",
}


@contextmanager
def mock_file_open(path):
    with patch("toolbox.tools.hashing.file_hash.Path") as path_type:
        file = path_type.return_value
        file.stat.side_effect = path.stat
        yield file.open


class HashingTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def assert_digest(self, tool, expected, **inputs):
        result = self.registry.run(f"hash.{tool}", inputs)
        self.assertEqual(result, {"ok": True, "data": expected})

    def assert_error(self, tool, code, **inputs):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"hash.{tool}", inputs, lang)
            self.assertIs(result["ok"], False, result)
            self.assertNotIn("data", result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_empty_string_vectors(self):
        for algorithm, expected in EMPTY_DIGESTS.items():
            with self.subTest(algorithm=algorithm):
                self.assert_digest(algorithm, expected, text="")

    def test_abc_vectors(self):
        for algorithm, expected in ABC_DIGESTS.items():
            with self.subTest(algorithm=algorithm):
                self.assert_digest(algorithm, expected, text="abc")

    def test_crc32_check_vector(self):
        self.assert_digest("crc32", "cbf43926", text="123456789")

    def test_hmac_rfc2202_and_rfc4231_case_2(self):
        vectors = {
            "md5": "750c783e6ab0b503eaa86e310a5db738",
            "sha1": "effcdf6ae5eb2fa2d27416d5f184df9c259a7c79",
            "sha256": "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
            "sha512": (
                "164b7a7bfcf819e2e395fbe73b56e0a387bd64222e831fd610270cd7ea250554"
                "9758bf75c05a994a6d034f65f8f0e6fdcaeab1a34d4a6b4b636e070a38bce737"
            ),
        }
        for algorithm, expected in vectors.items():
            with self.subTest(algorithm=algorithm):
                self.assert_digest(
                    "hmac", expected, key="Jefe", text="what do ya want for nothing?",
                    algorithm=algorithm,
                )

    def test_chinese_utf8_text_and_hmac_key(self):
        self.assert_digest(
            "sha256", "72726d8818f693066ceb69afa364218b692e62ea92b385782363780f47529c21",
            text="中文",
        )
        self.assert_digest(
            "hmac", "57d968db66b4a9c5ec4ca7646baf27da2b515b754c20156e00a2fb3230113913",
            key="密钥", text="中文",
        )

    def test_invalid_text_and_hmac_parameters(self):
        for algorithm in EMPTY_DIGESTS:
            with self.subTest(algorithm=algorithm):
                self.assert_error(algorithm, "invalid_text", text=123)
        self.assert_error("sha256", "invalid_unicode_text", text="\ud800")
        self.assert_error("hmac", "required", text="abc")
        self.assert_error("hmac", "invalid_enum", key="Jefe", algorithm="crc32")

    def test_empty_and_abc_file_vectors(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "中文 文件.bin"
            for content, vectors in ((b"", EMPTY_DIGESTS), (b"abc", ABC_DIGESTS)):
                path.write_bytes(content)
                for algorithm, expected in vectors.items():
                    with self.subTest(algorithm=algorithm, content=content):
                        self.assert_digest("file", expected, path=str(path), algorithm=algorithm)

    def test_binary_file_default_sha256(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "binary.bin"
            path.write_bytes(bytes(range(256)))
            self.assert_digest(
                "file", "40aff2e9d2d8922e47afd4648e6967497158785fbd1da870e7110266bf944880",
                path=str(path),
            )

    def test_million_a_sha256_with_bounded_reads(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "million.bin"
            with path.open("wb") as output:
                for _ in range(100):
                    output.write(b"a" * 10_000)
            with path.open("rb") as source, mock_file_open(path) as open_file:
                read = open_file.return_value.__enter__.return_value.read
                read.side_effect = source.read
                self.assert_digest(
                    "file", "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0",
                    path=str(path),
                )
                self.assertGreater(read.call_count, 1)
                for call in read.call_args_list:
                    self.assertGreater(call.args[0], 0)
                    self.assertLessEqual(call.args[0], 256 * 1024)

    def test_file_path_errors(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "missing.bin"
            self.assert_error("file", "file_not_found", path=str(path))
            self.assert_error("file", "not_regular_file", path=directory)
            self.assert_error("file", "invalid_enum", path=str(path), algorithm="unknown")
            path.touch()
            with mock_file_open(path) as open_file:
                open_file.side_effect = PermissionError
                self.assert_error("file", "file_permission_denied", path=str(path))

    def test_file_read_failure_does_not_return_partial_digest(self):
        with mock_file_open(Path(__file__)) as open_file:
            open_file.return_value.__enter__.return_value.read.side_effect = [b"abc", OSError()]
            result = self.registry.run("hash.file", {"path": __file__})
        self.assertIs(result["ok"], False)
        self.assertNotIn("data", result)
        self.assertEqual(result["error"]["code"], "file_read_error")

    def test_uuid4_version_variant_and_format(self):
        result = self.registry.run("hash.uuid4", {})
        self.assertIs(result["ok"], True, result)
        value = uuid.UUID(result["data"])
        self.assertEqual(value.version, 4)
        self.assertEqual(value.variant, uuid.RFC_4122)
        self.assertEqual(str(value), result["data"])

    def test_uuid4_rejects_parameters(self):
        self.assert_error("uuid4", "unknown_parameter", text="abc")

    def test_bilingual_catalog(self):
        for tool in (*EMPTY_DIGESTS, "hmac", "file", "uuid4"):
            with self.subTest(tool=tool):
                chinese = self.registry.get(f"hash.{tool}", "zh-CN")
                english = self.registry.get(f"hash.{tool}", "en")
                self.assertEqual(chinese["group_name"], "哈希与校验")
                self.assertEqual(english["group_name"], "Hashes and checksums")
                self.assertNotEqual(chinese["name"], english["name"])
                for left, right in zip(chinese["params"], english["params"], strict=True):
                    self.assertNotEqual(left["label"], right["label"])
