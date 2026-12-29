from ...core import ParamSpec, ToolResult, ToolSpec
from ._shared import TEXT_PARAM


_CONVERSIONS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "capitalize": str.capitalize,
    "swapcase": str.swapcase,
}


def _run(*, text: str, mode: str) -> ToolResult:
    return {"ok": True, "data": _CONVERSIONS[mode](text)}


SPEC = ToolSpec(
    id="text.case",
    group="text",
    name_zh="大小写转换",
    name_en="Change case",
    params=(
        TEXT_PARAM,
        ParamSpec(
            "mode", "enum", required=False, default="upper", choices=tuple(_CONVERSIONS),
            label_zh="转换方式", label_en="Conversion",
        ),
    ),
    run=_run,
)
