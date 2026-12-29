import base64

from ._shared import codec_spec


def _encode(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _decode(text: str) -> str:
    raw = base64.b64decode(text, validate=True)
    if base64.b64encode(raw).decode("ascii") != text:
        raise ValueError
    return raw.decode("utf-8")


SPEC = codec_spec("base64", "Base64 编解码", "Base64", _encode, _decode)
