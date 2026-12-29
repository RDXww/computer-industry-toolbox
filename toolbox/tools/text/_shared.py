import re
import unicodedata
from collections.abc import Iterator

from ...core import ParamSpec


TEXT_PARAM = ParamSpec(
    "text", "text", required=False, default="",
    label_zh="输入文本（可为空）", label_en="Input text (may be empty)",
)
_WORD_CANDIDATE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*|[^\x00-\x7f]")
_HAN_NAMES = ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")
_LINE_BREAK = re.compile(r"\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]")


def words(text: str) -> Iterator[str]:
    for match in _WORD_CANDIDATE.finditer(text):
        word = match.group()
        if word[0].isascii() or unicodedata.name(word, "").startswith(_HAN_NAMES):
            yield word


def join_lines(text: str, lines: list[str]) -> str:
    first_break = _LINE_BREAK.search(text)
    if not first_break:
        return text
    separator = first_break.group()
    ending = separator if _LINE_BREAK.fullmatch(text[-1]) or not lines[-1] else ""
    return separator.join(lines) + ending
