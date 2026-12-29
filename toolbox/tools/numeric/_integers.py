from ...core import ToolError


BASES = ("2", "8", "10", "16", "36")
_FORMATS = {2: "b", 8: "o", 16: "x"}
_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def _parse_digits(digits: str, base: int) -> int:
    if base in _FORMATS or len(digits) <= 128:
        return int(digits, base)
    middle = len(digits) // 2
    high = _parse_digits(digits[:middle], base)
    low = _parse_digits(digits[middle:], base)
    return high * base ** (len(digits) - middle) + low


def parse_integer(text: str, base: int, field: str) -> int:
    digits = text.strip()
    negative = digits.startswith("-")
    if digits.startswith(("+", "-")):
        digits = digits[1:]
    if not digits.isascii() or not digits.isalnum():
        raise ToolError("invalid_integer", field)
    try:
        value = _parse_digits(digits, base)
    except ValueError:
        raise ToolError("invalid_integer", field) from None
    return -value if negative else value


def _format_unsigned(value: int, base: int) -> str:
    if value.bit_length() > 256:
        width = value.bit_length() // (2 * base.bit_length())
        high, low = divmod(value, base ** width)
        return _format_unsigned(high, base) + _format_unsigned(low, base).zfill(width)
    if base == 10:
        return str(value)
    digits = []
    while value:
        value, remainder = divmod(value, base)
        digits.append(_DIGITS[remainder])
    return "".join(reversed(digits)) or "0"


def format_integer(value: int, base: int) -> str:
    if base in _FORMATS:
        return format(value, _FORMATS[base])
    sign = "-" if value < 0 else ""
    return sign + _format_unsigned(abs(value), base)
