import re
from urllib.parse import quote, unquote

from ._shared import codec_spec


def _encode(text: str) -> str:
    return quote(text, safe="")


def _decode(text: str) -> str:
    if re.search(r"%(?![0-9a-fA-F]{2})", text):
        raise ValueError
    return unquote(text, errors="strict")


SPEC = codec_spec("url", "URL 编解码", "URL encoding", _encode, _decode)
