import re

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import CODEC_PARAMS


_ESCAPES = re.compile(r"(?:\\u[0-9A-Fa-f]{4})+|(?:\\x[0-9A-Fa-f]{2})+|\\\\|\\")


def _encode(text: str, style: str) -> str:
    charset, width = ("utf-16-be", 2) if style == "u" else ("utf-8", 1)
    prefix = "\\" + style
    return prefix + text.encode(charset).hex(" ", width).replace(" ", prefix)


def _decode_run(match: re.Match) -> str:
    token = match.group()
    if token == "\\\\":
        return "\\"
    if token == "\\":
        raise ToolError("invalid_unicode_escape")
    prefix = token[:2]
    raw = bytes.fromhex(token.replace(prefix, ""))
    return raw.decode("utf-16-be" if prefix == r"\u" else "utf-8")


def _run(*, text: str, mode: str, style: str) -> ToolResult:
    try:
        result = _encode(text, style) if mode == "encode" else _ESCAPES.sub(_decode_run, text)
    except UnicodeError:
        raise ToolError("invalid_unicode_escape") from None
    return {"ok": True, "data": result}


SPEC = ToolSpec(
    id="encoding.unicode_escape",
    group="encoding",
    name_zh="Unicode 转义",
    name_en="Unicode escapes",
    params=(
        *CODEC_PARAMS,
        ParamSpec(
            "style", "enum", required=False, default="u", choices=("u", "x"),
            label_zh="转义格式（仅编码）", label_en="Escape style (encoding only)",
        ),
    ),
    run=_run,
)
