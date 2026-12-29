import base64

from ._shared import codec_spec


def _encode(text: str) -> str:
    return base64.b32encode(text.encode("utf-8")).decode("ascii")


def _decode(text: str) -> str:
    encoded = text.encode("ascii").upper()
    raw = base64.b32decode(encoded)
    if base64.b32encode(raw) != encoded:
        raise ValueError
    return raw.decode("utf-8")


SPEC = codec_spec("base32", "Base32 编解码", "Base32", _encode, _decode)
