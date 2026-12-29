import codecs

from ._shared import codec_spec


def _transform(text: str) -> str:
    return codecs.encode(text, "rot_13")


SPEC = codec_spec("rot13", "ROT13 字母转换", "ROT13", _transform, _transform)
