import math
import re
import struct
from decimal import Decimal

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


_LAYOUTS = {"single": (">f", 8, 23), "double": (">d", 11, 52)}


def _resolve_single_midpoint(text: str, number: float) -> float:
    spacing = math.ldexp(1.0, max(math.frexp(number)[1] - 24, -149))
    if abs(number) % spacing != spacing / 2:
        return number
    original = Decimal(text)
    rounded = Decimal.from_float(number)
    if original == rounded:
        return number
    return math.nextafter(number, math.inf if original > rounded else -math.inf)


def _pack(text: str, layout: str) -> bytes:
    try:
        number = float(text)
    except ValueError:
        raise ToolError("invalid_float") from None
    if math.isinf(number) and text.lower().lstrip("+-") not in ("inf", "infinity"):
        raise ToolError("float_overflow")
    if layout == ">f" and math.isfinite(number):
        number = _resolve_single_midpoint(text, number)
    try:
        return struct.pack(layout, number)
    except OverflowError:
        raise ToolError("float_overflow") from None


def _read_pattern(text: str, exponent_width: int, mantissa_width: int) -> bytes:
    width = 1 + exponent_width + mantissa_width
    if re.fullmatch(rf"0[xX][0-9a-fA-F]{{{width // 4}}}", text):
        return bytes.fromhex(text[2:])
    if "|" in text:
        fields = [part.strip() for part in text.split("|")]
        if [len(field) for field in fields] != [1, exponent_width, mantissa_width]:
            raise ToolError("invalid_bit_pattern", str(width))
        text = "".join(fields)
    else:
        text = "".join(text.split())
    if len(text) != width or not re.fullmatch("[01]+", text):
        raise ToolError("invalid_bit_pattern", str(width))
    return int(text, 2).to_bytes(width // 8, "big")


def _run(*, value: str, precision: str, mode: str) -> ToolResult:
    layout, exponent_width, mantissa_width = _LAYOUTS[precision]
    if mode == "encode":
        raw = _pack(value.strip(), layout)
    else:
        raw = _read_pattern(value.strip(), exponent_width, mantissa_width)

    bits = "".join(f"{byte:08b}" for byte in raw)
    sign = bits[0]
    exponent = bits[1:1 + exponent_width]
    mantissa = bits[-mantissa_width:]
    number = struct.unpack(layout, raw)[0]
    return {
        "ok": True,
        "data": {
            "sign": sign,
            "exponent": exponent,
            "mantissa": mantissa,
            "grouped": f"{sign} | {exponent} | {mantissa}",
            "bits": bits,
            "hex": "0x" + raw.hex(),
            "value": repr(number),
            "exact": str(Decimal.from_float(number)),
        },
    }


SPEC = ToolSpec(
    id="numeric.ieee754",
    group="numeric",
    name_zh="IEEE 754 浮点位模式",
    name_en="IEEE 754 floating-point layout",
    params=(
        ParamSpec("value", "string", label_zh="浮点数或位模式", label_en="Float or bit pattern"),
        ParamSpec(
            "precision", "enum", required=False, default="double", choices=tuple(_LAYOUTS),
            label_zh="精度", label_en="Precision",
        ),
        ParamSpec(
            "mode", "enum", required=False, default="encode", choices=("encode", "decode"),
            label_zh="转换方向（浮点数 ↔ 位模式）", label_en="Direction (float ↔ bits)",
        ),
    ),
    run=_run,
)
