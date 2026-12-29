import re
from html import escape
from html.entities import html5

from ._shared import codec_spec


_ENTITY = re.compile(r"&(?:([A-Za-z][A-Za-z0-9]*;)|#([0-9]+);|#[xX]([0-9A-Fa-f]+);)?")


def _replace_entity(match: re.Match) -> str:
    name, decimal, hexadecimal = match.groups()
    if name in html5:
        return html5[name]
    if not decimal and not hexadecimal:
        raise ValueError
    value = int(decimal) if decimal else int(hexadecimal, 16)
    if not 0 < value <= 0x10FFFF or 0xD800 <= value <= 0xDFFF:
        raise ValueError
    return chr(value)


def _decode(text: str) -> str:
    return _ENTITY.sub(_replace_entity, text)


SPEC = codec_spec("html", "HTML 实体", "HTML entities", escape, _decode)
