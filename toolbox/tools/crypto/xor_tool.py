"""crypto.xor：重复密钥循环 XOR 编解码（**教学/混淆用途，不安全**）。

安全声明：重复密钥 XOR 不是加密——没有完整性与认证，密钥复用会被已知明文攻击、
统计分析与频率分析破解，密钥长度也不提供真正的安全边界。本工具仅用于演示 XOR
运算、简单混淆与教学，**不得用于保护真实秘密或传输敏感数据**；真实保密请使用
经过审计的现代 AEAD 方案（标准库不提供，见 docs/CRYPTO.md 的 native sidecar 路线）。

实现口径：按 UTF-8 字节循环异或；encode 输出 hex 或标准 Base64 密文，decode 按所选
编码解析密文后异或并严格按 UTF-8 解码。解码得到非法 UTF-8 时返回
``invalid_utf8``（错误消息键为 XOR 专用模板）；**错误只返回恢复字节总长度与首个非法
位置，不返回任何恢复字节内容（含 hex 预览）**，避免调用方构造可还原密钥片段的密文
（安全审查 M1，安全优先，有意覆盖 CRYPTO_SPEC B.6/C “附候选字节 hex” 的原要求）。
"""

from __future__ import annotations

import base64
import binascii
import re

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._messages import bi

TEXT_MAX_CHARS = 1_048_576
KEY_MAX_CHARS = 4_096

_HEX_RE = re.compile(r"^[0-9a-fA-F]*$")
_B64_RE = re.compile(r"^[A-Za-z0-9+/]*={0,2}$")

_PARAM_MODE = ParamSpec(
    "mode", "enum", required=False, default="encode", choices=("encode", "decode"),
    label_zh="模式（encode 编码加密 / decode 解码还原）",
    label_en="Mode (encode / decode)",
)
_PARAM_TEXT = ParamSpec(
    "text", "text",
    label_zh="输入文本（encode 为明文；decode 为 hex/base64 密文）",
    label_en="Input text (plaintext for encode; hex/base64 ciphertext for decode)",
)
_PARAM_KEY = ParamSpec(
    "key", "secret",
    label_zh="XOR 密钥（两模式均必填，非空，最长 4096 字符；按 UTF-8 字节循环使用）",
    label_en="XOR key (required in both modes, non-empty, up to 4096 chars; cycled over UTF-8 bytes)",
)
_PARAM_OUTPUT = ParamSpec(
    "output", "enum", required=False, default="hex", choices=("hex", "base64"),
    label_zh="密文编码（encode 输出格式；decode 按此格式解析输入）",
    label_en="Ciphertext encoding (output format for encode; input format for decode)",
)


def _insecure_warning() -> dict:
    return bi(
        "insecure_xor",
        "重复密钥 XOR 不是加密：没有完整性校验与身份认证，密钥复用可被已知明文或统计分析破解，"
        "仅用于教学与轻量混淆，不得保护真实秘密。",
        "Repeating-key XOR is not encryption: it provides no integrity or authentication, and key "
        "reuse is broken by known-plaintext or statistical attacks. Use it only for teaching or "
        "light obfuscation; never protect real secrets with it.",
        secure=False,
        authentication=False,
    )


def _validate_text_length(text: str) -> None:
    if len(text) > TEXT_MAX_CHARS:
        # 复用通用长度错误码：field 位置传上限数值（与 randstr/codepage 的既有约定一致）。
        raise ToolError("misc_input_too_large", str(TEXT_MAX_CHARS))


def _validate_key(key: str) -> bytes:
    if not isinstance(key, str) or not key:
        raise ToolError("required", "key")
    if len(key) > KEY_MAX_CHARS:
        raise ToolError("invalid_xor_key", "key", max_length=KEY_MAX_CHARS)
    return key.encode("utf-8")


def _xor_bytes(data: bytes, key_bytes: bytes) -> bytes:
    result = bytearray(len(data))
    key_length = len(key_bytes)
    for index, value in enumerate(data):
        result[index] = value ^ key_bytes[index % key_length]
    return bytes(result)


def _decode_base64_ciphertext(value: str) -> bytes:
    # 严格填充（安全审查 N5）：
    # - 允许省略末尾 '=' 的无填充输入，按核心长度补全后解码；
    # - 一旦出现 '='：总长度必须为 4 的倍数、'=' 仅在末尾（正则已保证）、
    #   填充数必须与核心长度 mod 4 匹配（mod2→2 个、mod3→1 个，mod1 非法）；
    # - 解码后用 b64encode 规范化重编码复核填充长度自洽。
    # 说明：按整改裁定，不强制 RFC 4648 §3.5 末组未使用位清零，因此像 "AB=="
    # （末组含非零未使用位）与无填充 "AB" 仍接受；XOR 只消费解码后的字节，
    # 未使用位不影响结果，真正的安全问题（畸形填充被静默补全接受，如 "AB="）已拒绝。
    if not _B64_RE.fullmatch(value):
        raise ToolError("invalid_base64", "text")
    if "=" in value:
        core, _, tail = value.partition("=")
        # 正则保证 '=' 只出现在末尾；partition 的第三段是首个 '=' 之后的字符，
        # 故实际填充数 = 1 + len(tail)。
        padding_count = 1 + len(tail)
        if not core or len(value) % 4 != 0:
            raise ToolError("invalid_base64", "text")
        expected_padding = (-len(core)) % 4
        # expected_padding 为 0（核心 mod4=0 却带填充）或 3（核心 mod4=1，
        # base64 不可能有 3 个填充）均非法；其余必须与实际填充数一致。
        if expected_padding in (0, 3) or padding_count != expected_padding:
            raise ToolError("invalid_base64", "text")
        padded = value
    else:
        if len(value) % 4 == 1:
            raise ToolError("invalid_base64", "text")
        padded = value + "=" * ((-len(value)) % 4)
    try:
        raw = base64.b64decode(padded, validate=True)
    except (binascii.Error, ValueError):
        raise ToolError("invalid_base64", "text") from None
    canonical = base64.b64encode(raw).decode("ascii")
    if len(canonical) != len(padded):
        raise ToolError("invalid_base64", "text")
    return raw


def _decode_ciphertext(text: str, encoding: str) -> bytes:
    if encoding == "hex":
        if not _HEX_RE.fullmatch(text) or len(text) % 2:
            raise ToolError("invalid_hex", "text")
        try:
            return bytes.fromhex(text)
        except ValueError:
            raise ToolError("invalid_hex", "text") from None
    return _decode_base64_ciphertext(text)


def _encode(*, text: str, key: str, output: str) -> ToolResult:
    _validate_text_length(text)
    key_bytes = _validate_key(key)
    plaintext_bytes = text.encode("utf-8")
    ciphertext_bytes = _xor_bytes(plaintext_bytes, key_bytes)
    if output == "hex":
        ciphertext = ciphertext_bytes.hex()
    else:
        ciphertext = base64.b64encode(ciphertext_bytes).decode("ascii")
    return {
        "ok": True,
        "data": {
            "mode": "encode",
            "encoding": output,
            "ciphertext": ciphertext,
            "ciphertext_bytes": len(ciphertext_bytes),
            "warning": _insecure_warning(),
        },
    }


def _decode(*, text: str, key: str, output: str) -> ToolResult:
    _validate_text_length(text)
    key_bytes = _validate_key(key)
    ciphertext_bytes = _decode_ciphertext(text, output)
    recovered_bytes = _xor_bytes(ciphertext_bytes, key_bytes)
    try:
        plaintext = recovered_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        # 安全审查 M1：不得回显任何恢复字节内容（hex 预览等于泄露密钥片段，
        # 构造密文前缀即可还原 key 前缀）；仅保留非敏感的总长度与首个非法位置。
        # code 保持 invalid_utf8（契约），用 XOR 专用消息模板渲染。
        raise ToolError(
            "invalid_utf8", "text",
            message_key="invalid_xor_utf8",
            candidate_bytes=len(recovered_bytes),
            position=exc.start,
        ) from None
    return {
        "ok": True,
        "data": {
            "mode": "decode",
            "encoding": output,
            "text": plaintext,
            "ciphertext_bytes": len(ciphertext_bytes),
            "warning": _insecure_warning(),
        },
    }


def _run(*, mode: str, text: str, key: str, output: str) -> ToolResult:
    if mode == "decode":
        return _decode(text=text, key=key, output=output)
    return _encode(text=text, key=key, output=output)


SPEC = ToolSpec(
    id="crypto.xor",
    group="crypto",
    name_zh="重复密钥 XOR 加解密（教学）",
    name_en="Repeating-key XOR codec (educational)",
    params=(_PARAM_MODE, _PARAM_TEXT, _PARAM_KEY, _PARAM_OUTPUT),
    run=_run,
)
