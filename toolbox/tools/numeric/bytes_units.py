import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


# 每个单位对应的 bit 数，全部使用整数精确表示。
_UNIT_BITS = {
    "bit": 1,
    "Kibit": 1024,
    "Mibit": 1024 ** 2,
    "Gibit": 1024 ** 3,
    "Tibit": 1024 ** 4,
    "B": 8,
    "KiB": 8 * 1024,
    "MiB": 8 * 1024 ** 2,
    "GiB": 8 * 1024 ** 3,
    "TiB": 8 * 1024 ** 4,
    "PiB": 8 * 1024 ** 5,
    "KB": 8 * 1000,
    "MB": 8 * 1000 ** 2,
    "GB": 8 * 1000 ** 3,
    "TB": 8 * 1000 ** 4,
    "PB": 8 * 1000 ** 5,
}
UNITS = tuple(_UNIT_BITS)

# 仅接受 ASCII 十进制数字（[0-9]），显式拒绝全角 Unicode 数字（如 １２３）；
# 首尾空白由调用前的 strip 处理，并允许 “1.” 这种尾点写法。
_NUMBER_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z")
_MAX_INPUT = 128
_MAX_RESULT_SIGNIFICANT = 28


def _format_exact(value: Decimal) -> str:
    """固定小数写法，去掉尾零；整数不带小数点，不使用科学计数法。"""
    if value == 0:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _format_result(value: Decimal) -> str:
    """结果最多保留 28 位有效数字（四舍六入五成双），其余精确输出。"""
    if value == 0:
        return "0"
    _, digits, exponent = value.as_tuple()
    if len(digits) <= _MAX_RESULT_SIGNIFICANT:
        return _format_exact(value)
    most_significant = exponent + len(digits) - 1
    quantum = Decimal(1).scaleb(most_significant - (_MAX_RESULT_SIGNIFICANT - 1))
    return _format_exact(value.quantize(quantum, rounding=ROUND_HALF_EVEN))


def _run(*, value: str, from_unit: str, to_unit: str) -> ToolResult:
    text = value.strip()
    if len(text) > _MAX_INPUT or not _NUMBER_RE.fullmatch(text):
        raise ToolError("invalid_decimal", "value")
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ToolError("invalid_decimal", "value") from None
    if number < 0:
        raise ToolError("negative_number", "value")

    with localcontext() as context:
        # 输入最长 128 字符且单位因子为整数，400 位精度足以保证 bit/Byte 精确值。
        context.prec = 400
        bits = number * Decimal(_UNIT_BITS[from_unit])
        bytes_value = bits / Decimal(8)
        result = bits / Decimal(_UNIT_BITS[to_unit])
        data = {
            "value": _format_exact(number),
            "from_unit": from_unit,
            "to_unit": to_unit,
            "result": _format_result(result),
            "bits": _format_exact(bits),
            "bytes": _format_exact(bytes_value),
        }
    return {"ok": True, "data": data}


_UNIT_PARAMS = (
    ParamSpec(
        "from_unit", "enum", required=False, default="B", choices=UNITS,
        label_zh="源单位", label_en="From unit",
    ),
    ParamSpec(
        "to_unit", "enum", required=False, default="KiB", choices=UNITS,
        label_zh="目标单位", label_en="To unit",
    ),
)

SPEC = ToolSpec(
    id="numeric.bytes",
    group="numeric",
    name_zh="容量单位换算",
    name_en="Data size unit conversion",
    params=(
        ParamSpec(
            "value", "text",
            label_zh="数值（十进制，如 1.5、1024）",
            label_en="Value (decimal, e.g. 1.5 or 1024)",
        ),
        *_UNIT_PARAMS,
    ),
    run=_run,
)
