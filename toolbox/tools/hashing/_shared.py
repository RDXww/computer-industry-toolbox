import hashlib
from binascii import crc32
from collections.abc import Iterable

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


TEXT_PARAM = ParamSpec(
    "text", "text", required=False, default="",
    label_zh="输入文本（可为空）", label_en="Input text (may be empty)",
)
ALGORITHM_PARAM = ParamSpec(
    "algorithm", "enum", required=False, default="sha256",
    choices=("md5", "sha1", "sha256", "sha512"), label_zh="摘要算法", label_en="Digest algorithm",
)


def utf8(text: str) -> bytes:
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        raise ToolError("invalid_unicode_text") from None


def digest_hex(algorithm: str, chunks: Iterable[bytes]) -> str:
    if algorithm == "crc32":
        checksum = 0
        for chunk in chunks:
            checksum = crc32(chunk, checksum)
        return f"{checksum:08x}"

    try:
        digest = hashlib.new(algorithm)
    except ValueError:
        raise ToolError("digest_unavailable", algorithm) from None
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()


def digest_spec(algorithm: str, name_zh: str, name_en: str) -> ToolSpec:
    def run(*, text: str) -> ToolResult:
        return {"ok": True, "data": digest_hex(algorithm, (utf8(text),))}

    return ToolSpec(f"hash.{algorithm}", "hash", name_zh, name_en, (TEXT_PARAM,), run)
