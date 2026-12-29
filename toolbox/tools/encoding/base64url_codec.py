from ._base64url import decode_text, encode_bytes
from ._shared import codec_spec


def _encode(text: str) -> str:
    return encode_bytes(text.encode("utf-8"))


def _decode(text: str) -> str:
    return decode_text(text).decode("utf-8")


SPEC = codec_spec(
    "base64url",
    "Base64URL 编解码（无填充）",
    "Base64URL codec (no padding)",
    _encode,
    _decode,
)
