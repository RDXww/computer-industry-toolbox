"""crypto.xor 测试：已知字节向量、hex/base64 往返、严格编码与 UTF-8 错误、
密钥/长度边界、不安全警告双语与 key 零回显。"""

import base64
import json
import re
import unittest

from toolbox.tools import build_registry
from toolbox.tools.crypto import xor_tool

KEY_MARKER = "Zz-Xor-Key-9f3k!Q"


class XorBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def call(self, **args):
        return self.registry.run("crypto.xor", args)

    def test_known_vectors_hex(self):
        first = self.call(mode="encode", text="B", key="A", output="hex")
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["data"]["ciphertext"], "03")
        self.assertEqual(first["data"]["encoding"], "hex")

        second = self.call(mode="encode", text="abc", key="AB", output="hex")
        self.assertEqual(second["data"]["ciphertext"], "202022")

    def test_hex_roundtrip(self):
        encoded = self.call(mode="encode", text="Hello, 工具箱!", key="secret-key")
        self.assertTrue(encoded["ok"], encoded)
        decoded = self.call(
            mode="decode", text=encoded["data"]["ciphertext"],
            key="secret-key", output="hex",
        )
        self.assertTrue(decoded["ok"], decoded)
        self.assertEqual(decoded["data"]["text"], "Hello, 工具箱!")

    def test_base64_roundtrip_with_unicode(self):
        encoded = self.call(
            mode="encode", text="中文与 emoji 🔐", key="k", output="base64"
        )
        self.assertTrue(encoded["ok"], encoded)
        ciphertext = encoded["data"]["ciphertext"]
        # 标准 Base64 字母表，含填充。
        self.assertRegex(ciphertext, r"^[A-Za-z0-9+/]+=*$")
        decoded = self.call(
            mode="decode", text=ciphertext, key="k", output="base64"
        )
        self.assertEqual(decoded["data"]["text"], "中文与 emoji 🔐")

    def test_cyclic_key_lengths(self):
        # key 比 text 短与长都能正确还原。
        for key in ("A", "AB", "ABCDEFGH"):
            text = "abcdefghijklmnop"
            encoded = self.call(mode="encode", text=text, key=key)
            decoded = self.call(
                mode="decode", text=encoded["data"]["ciphertext"], key=key
            )
            self.assertEqual(decoded["data"]["text"], text)

    def test_defaults_are_encode_and_hex(self):
        result = self.call(text="B", key="A")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["mode"], "encode")
        self.assertEqual(result["data"]["encoding"], "hex")
        self.assertEqual(result["data"]["ciphertext"], "03")

    def test_insecure_warning_bilingual(self):
        for mode in ("encode", "decode"):
            with self.subTest(mode=mode):
                args = {"mode": mode, "key": "A"}
                if mode == "encode":
                    args["text"] = "B"
                else:
                    args["text"] = "03"
                result = self.call(**args)
                warning = result["data"]["warning"]
                self.assertEqual(warning["code"], "insecure_xor")
                self.assertTrue(warning["message_zh"])
                self.assertTrue(warning["message_en"])
                self.assertIs(warning["secure"], False)
                self.assertIs(warning["authentication"], False)


class XorErrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def assert_error(self, code, **args):
        result = self.registry.run("crypto.xor", args)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"]["code"], code, result)
        return result

    def test_required_and_empty_key(self):
        self.assert_error("required", mode="encode", text="abc")
        self.assert_error("required", mode="encode", text="abc", key="")
        self.assert_error("required", mode="encode", key="k")

    def test_key_too_long(self):
        self.assert_error(
            "invalid_xor_key", mode="encode", text="abc", key="k" * 4097
        )
        # 边界 4096 字符可用。
        ok = self.registry.run("crypto.xor", {
            "mode": "encode", "text": "abc", "key": "k" * 4096,
        })
        self.assertTrue(ok["ok"], ok)

    def test_text_too_large(self):
        self.assert_error(
            "misc_input_too_large",
            mode="encode", text="x" * (xor_tool.TEXT_MAX_CHARS + 1), key="k",
        )
        # 边界：恰好 1,048,576 字符接受（+1 已在上面拒绝）。
        ok = self.registry.run("crypto.xor", {
            "mode": "encode",
            "text": "00" * (xor_tool.TEXT_MAX_CHARS // 2),
            "key": "k",
            "output": "hex",
        })
        self.assertTrue(ok["ok"], ok)
        self.assertEqual(ok["data"]["ciphertext_bytes"], xor_tool.TEXT_MAX_CHARS)

    def test_invalid_hex_ciphertext(self):
        self.assert_error(
            "invalid_hex", mode="decode", text="zz", key="A", output="hex"
        )
        self.assert_error(
            "invalid_hex", mode="decode", text="abc", key="A", output="hex"
        )

    def test_invalid_base64_ciphertext(self):
        self.assert_error(
            "invalid_base64", mode="decode", text="!!!not-base64!!!",
            key="A", output="base64",
        )
        # F6 严格填充：畸形单填充 "AB="（长度 3 且带 '='）必须拒绝，
        # 不得像旧实现那样静默补成 "AB==" 接受。
        self.assert_error(
            "invalid_base64", mode="decode", text="AB=", key="A", output="base64"
        )
        # 合法双填充与省略填充的无填充形式均接受（解码出同一字节 0x00，XOR 'A' -> 'A'）。
        for value in ("AB==", "AB"):
            with self.subTest(value=value):
                result = self.registry.run("crypto.xor", {
                    "mode": "decode", "text": value, "key": "A", "output": "base64",
                })
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["data"]["text"], "A")

    def test_invalid_utf8_after_xor_returns_only_length_and_position(self):
        # ff fe XOR 0x41('A') = be bf，是非法 UTF-8 起始序列。
        result = self.assert_error(
            "invalid_utf8", mode="decode", text="fffe", key="A", output="hex"
        )
        # 安全 M1：消息不得包含任何恢复字节 hex（旧实现泄漏 bebf）。
        self.assertNotIn("bebf", result["error"]["message"].lower())
        self.assertIn("2", result["error"]["message"])
        # 直接调用 ToolSpec 时 details 只允许长度与位置，不含候选 hex/预览字节数。
        from toolbox.core import ToolError
        with self.assertRaises(ToolError) as ctx:
            xor_tool.SPEC.run(mode="decode", text="fffe", key="A", output="hex")
        self.assertEqual(ctx.exception.code, "invalid_utf8")
        details = ctx.exception.details
        self.assertEqual(details["candidate_bytes"], 2)
        self.assertEqual(details["position"], 0)
        self.assertNotIn("candidate_hex", details)
        self.assertNotIn("preview_bytes", details)
        self.assertEqual(set(details), {"candidate_bytes", "position"})

    def test_invalid_utf8_does_not_leak_key_hex_prefix(self):
        # 攻击构造：key='K'*300（0x4b 重复），密文前缀 00 经 XOR 后恢复出 key 前缀，
        # 旧实现把前 256 恢复字节 hex 放进 details，等于回显 key 前缀。
        key = "K" * 300
        result = self.registry.run("crypto.xor", {
            "mode": "decode", "text": "00" * 256 + "ff",
            "key": key, "output": "hex",
        })
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"]["code"], "invalid_utf8")
        serialized = json.dumps(result, ensure_ascii=False)
        # 字面 key 与重复 hex 前缀均不得出现。
        self.assertNotIn(key, serialized)
        self.assertNotIn("4b" * 32, serialized.lower())
        self.assertNotIn("4B" * 32, serialized)
        # 错误消息中所有偶数长度 hex 串解码后，都不得等于/包含 key 字节前缀。
        key_bytes = key.encode("utf-8")
        prefix = key_bytes[:32]
        for token in re.findall(r"[0-9a-fA-F]{2,}", result["error"]["message"]):
            if len(token) % 2:
                continue
            try:
                raw = bytes.fromhex(token)
            except ValueError:
                continue
            self.assertFalse(raw.startswith(prefix) or prefix in raw, token)
        # details 同样不得携带任何恢复字节内容。
        from toolbox.core import ToolError
        with self.assertRaises(ToolError) as ctx:
            xor_tool.SPEC.run(
                mode="decode", text="00" * 256 + "ff", key=key, output="hex"
            )
        self.assertEqual(set(ctx.exception.details), {"candidate_bytes", "position"})
        self.assertEqual(ctx.exception.details["candidate_bytes"], 257)
        self.assertEqual(ctx.exception.details["position"], 256)

    def test_invalid_utf8_base64_path(self):
        # 同样的非法字节以标准 Base64（/v4=）给出。
        self.assert_error(
            "invalid_utf8", mode="decode", text="/v4=", key="A", output="base64"
        )

    def test_invalid_enum(self):
        self.assert_error("invalid_enum", mode="encode", text="a", key="k", output="b64")
        self.assert_error("invalid_enum", mode="encrypt", text="a", key="k")


class XorSecretNoEchoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def test_key_never_in_outputs(self):
        cases = [
            {"mode": "encode", "text": "secret plaintext", "key": KEY_MARKER},
            {"mode": "decode", "text": "030303", "key": KEY_MARKER},
            {"mode": "encode", "text": "a", "key": KEY_MARKER * 2049},
            {"mode": "decode", "text": "zz", "key": KEY_MARKER},
        ]
        for args in cases:
            with self.subTest(mode=args["mode"]):
                result = self.registry.run("crypto.xor", args)
                self.assertNotIn(
                    KEY_MARKER, json.dumps(result, ensure_ascii=False)
                )


if __name__ == "__main__":
    unittest.main()
