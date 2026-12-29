"""RFC 4648 §5 Base64URL 编解码共享实现。

解码同时容忍标准 Base64 的 ``+``/``/`` 字母表以及缺失或多余的 ``=`` 填充，
但会严格校验字符集、填充位置和末尾未使用位（非规范编码一律拒绝）。
"""

import base64
import binascii
import re

_ALPHABET = re.compile(r"^[A-Za-z0-9+/=]*$")


def encode_bytes(raw: bytes) -> str:
    """编码为无填充的 URL-safe Base64 字符串。"""
    return base64.b64encode(raw).decode("ascii").replace("+", "-").replace("/", "_").rstrip("=")


def decode_text(text: str) -> bytes:
    """解码 Base64URL 文本，兼容标准字母表与任意数量的尾部填充。

    字符集非法、长度非法、填充位置错误或末尾未使用位非零均抛出 ValueError。
    """
    if not isinstance(text, str) or not text:
        raise ValueError("empty base64url input")
    normalized = text.replace("-", "+").replace("_", "/")
    if not _ALPHABET.fullmatch(normalized):
        raise ValueError("invalid base64url alphabet")
    core = normalized.rstrip("=")
    if "=" in core:
        raise ValueError("padding must only appear at the end")
    if not core and "=" in normalized:
        # 空输入的规范形式是空串，纯填充（如 ====）属于非法填充。
        raise ValueError("padding without data")
    if len(core) % 4 == 1:
        raise ValueError("invalid base64url length")
    padded = core + "=" * ((-len(core)) % 4)
    try:
        raw = base64.b64decode(padded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("invalid base64url padding") from None
    # 重新编码并比对，拒绝末尾未使用位非零的非规范编码。
    if base64.b64encode(raw).decode("ascii").rstrip("=") != core:
        raise ValueError("non-canonical base64url trailing bits")
    return raw
