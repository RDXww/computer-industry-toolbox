import re

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


_MAX_INPUT = 1_048_576
_BITS = (16, 32, 64)


def _validate_bits(bits: int) -> None:
    if bits not in _BITS:
        raise ToolError("invalid_endian_bits")


def _integer_bytes(value: str, bits: int) -> bytes:
    _validate_bits(bits)
    token = value.strip()
    if not re.fullmatch(r"(?:0[xX][0-9a-fA-F]+|[0-9]+)", token):
        raise ToolError("invalid_endian_value")
    hexadecimal = token[:2].lower() == "0x"
    digits = (token[2:] if hexadecimal else token).lstrip("0") or "0"
    if len(digits) > 20:
        raise ToolError("endian_integer_range", str(bits))
    number = int(digits, 16 if hexadecimal else 10)
    if number >= 1 << bits:
        raise ToolError("endian_integer_range", str(bits))
    return number.to_bytes(bits // 8, "big")


def _hex_bytes(value: str) -> bytes:
    token = value.strip()
    if token[:2].lower() == "0x":
        token = token[2:]
    try:
        raw = bytes.fromhex(token)
    except ValueError:
        raise ToolError("invalid_endian_hex") from None
    if not raw:
        raise ToolError("invalid_endian_hex")
    return raw


def _run(*, value: str, mode: str, bits: int, operation: str, byte_order: str) -> ToolResult:
    limit = 128 if mode == "integer" else _MAX_INPUT
    if len(value) > limit:
        raise ToolError("misc_input_too_large", str(limit))
    _validate_bits(bits)
    if mode == "integer":
        raw = _integer_bytes(value, bits)
    else:
        raw = _hex_bytes(value)
    swapped = raw[::-1]
    if operation == "swap":
        data = {"input_hex": raw.hex(), "output_hex": swapped.hex()}
        if mode == "integer":
            data["result"] = int.from_bytes(swapped, "big")
    else:
        big, little = (swapped, raw) if mode == "hex" and byte_order == "little" else (raw, swapped)
        data = {"big_endian": big.hex(), "little_endian": little.hex()}
    return {"ok": True, "data": {"bits": len(raw) * 8, **data}}


SPEC = ToolSpec(
    id="misc.endian",
    group="misc",
    name_zh="字节序翻转",
    name_en="Endian byte-order converter",
    params=(
        ParamSpec("value", "string", label_zh="整数或十六进制字节串", label_en="Integer or hexadecimal bytes"),
        ParamSpec(
            "mode", "enum", required=False, default="integer", choices=("integer", "hex"),
            label_zh="输入类型", label_en="Input type",
        ),
        ParamSpec(
            "bits", "int", required=False, default=32,
            label_zh="整数位宽（16、32 或 64）", label_en="Integer width (16, 32 or 64 bits)",
        ),
        ParamSpec(
            "operation", "enum", required=False, default="swap", choices=("swap", "display"),
            label_zh="操作", label_en="Operation",
        ),
        ParamSpec(
            "byte_order", "enum", required=False, default="big", choices=("big", "little"),
            label_zh="显示时字节串的输入顺序", label_en="Input order for displaying hex bytes",
        ),
    ),
    run=_run,
)
