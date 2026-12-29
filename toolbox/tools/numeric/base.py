from ...core import ParamSpec, ToolResult, ToolSpec
from ._integers import BASES, format_integer, parse_integer


def _run(*, value: str, from_base: str, to_base: str) -> ToolResult:
    number = parse_integer(value, int(from_base), "value")
    return {"ok": True, "data": format_integer(number, int(to_base))}


SPEC = ToolSpec(
    id="numeric.base",
    group="numeric",
    name_zh="整数进制转换",
    name_en="Integer base conversion",
    params=(
        ParamSpec("value", "string", label_zh="整数", label_en="Integer"),
        ParamSpec(
            "from_base", "enum", required=False, default="10", choices=BASES,
            label_zh="输入进制", label_en="Input base",
        ),
        ParamSpec(
            "to_base", "enum", required=False, default="2", choices=BASES,
            label_zh="输出进制", label_en="Output base",
        ),
    ),
    run=_run,
)
