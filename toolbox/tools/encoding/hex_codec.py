from binascii import unhexlify

from ._shared import codec_spec


def _encode(text: str) -> str:
    return text.encode("utf-8").hex()


def _decode(text: str) -> str:
    return unhexlify(text).decode("utf-8")


SPEC = codec_spec("hex", "十六进制编解码", "Hex", _encode, _decode)
