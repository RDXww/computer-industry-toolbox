import operator

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._integers import BASES, format_integer, parse_integer


_BINARY_OPS = {"and": operator.and_, "or": operator.or_, "xor": operator.xor}
_MAX_LEFT_SHIFT = 1_000_000


def _calculate(op: str, left: int, right: str | None, base: int) -> int:
    if op == "not":
        return ~left
    if not right:
        raise ToolError("required", "right")
    if op in _BINARY_OPS:
        return _BINARY_OPS[op](left, parse_integer(right, base, "right"))
    count = parse_integer(right, 10, "right")
    if count < 0:
        raise ToolError("negative_shift")
    if op == "shr":
        return left >> count
    if count > _MAX_LEFT_SHIFT:
        raise ToolError("shift_too_large", str(_MAX_LEFT_SHIFT))
    return left << count


def _run(*, op: str, left: str, right: str | None, base: str) -> ToolResult:
    radix = int(base)
    result = _calculate(op, parse_integer(left, radix, "left"), right, radix)
    return {"ok": True, "data": format_integer(result, radix)}


SPEC = ToolSpec(
    id="numeric.bitwise",
    group="numeric",
    name_zh="按位运算与移位",
    name_en="Bitwise operations and shifts",
    params=(
        ParamSpec(
            "op", "enum", choices=(*_BINARY_OPS, "not", "shl", "shr"),
            label_zh="运算", label_en="Operation",
        ),
        ParamSpec("left", "string", label_zh="左操作数", label_en="Left operand"),
        ParamSpec(
            "right", "string", required=False,
            label_zh="右操作数或十进制移位量（取反时留空）",
            label_en="Right operand or decimal shift count (omit for NOT)",
        ),
        ParamSpec(
            "base", "enum", required=False, default="10", choices=BASES,
            label_zh="操作数与结果进制", label_en="Operand and result base",
        ),
    ),
    run=_run,
)
