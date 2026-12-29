import colorsys
import re

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


_FORMATS = ("hex", "rgb", "hsl")
_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
_MAX_INPUT = 128


def _parse_hex(value: str) -> tuple[int, int, int]:
    token = value.strip()
    if token.startswith("#"):
        token = token[1:]
    if len(token) == 3:
        token = "".join(character * 2 for character in token)
    if len(token) != 6 or re.fullmatch(r"[0-9a-fA-F]{6}", token) is None:
        raise ToolError("invalid_color")
    number = int(token, 16)
    return number >> 16, (number >> 8) & 255, number & 255


def _parse_rgb(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(
        rf"\s*rgb\(\s*({_NUMBER}%?)\s*,\s*({_NUMBER}%?)\s*,\s*({_NUMBER}%?)\s*\)\s*",
        value,
        re.IGNORECASE,
    )
    if match is None:
        raise ToolError("invalid_color")
    channels = []
    for token in match.groups():
        is_percent = token.endswith("%")
        number = float(token[:-1] if is_percent else token)
        if not 0 <= number <= (100 if is_percent else 255):
            raise ToolError("color_range")
        channels.append(_round(number * 255 / 100) if is_percent else _round(number))
    return channels[0], channels[1], channels[2]


def _parse_hsl(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(
        rf"\s*hsl\(\s*({_NUMBER})(?:deg)?\s*,\s*({_NUMBER})%\s*,\s*({_NUMBER})%\s*\)\s*",
        value,
        re.IGNORECASE,
    )
    if match is None:
        raise ToolError("invalid_color")
    hue = float(match.group(1)) % 360
    saturation = float(match.group(2))
    lightness = float(match.group(3))
    if not 0 <= saturation <= 100 or not 0 <= lightness <= 100:
        raise ToolError("color_range")
    red, green, blue = colorsys.hls_to_rgb(
        hue / 360, lightness / 100, saturation / 100
    )
    return _round(red * 255), _round(green * 255), _round(blue * 255)


def _round(number: float) -> int:
    return int(round(number, 10) + 0.5)


def _parse(value: str, source: str) -> tuple[int, int, int]:
    if source == "auto":
        token = value.strip().lower()
        if token.startswith("rgb("):
            source = "rgb"
        elif token.startswith("hsl("):
            source = "hsl"
        else:
            source = "hex"
    if source == "hex":
        return _parse_hex(value)
    if source == "rgb":
        return _parse_rgb(value)
    return _parse_hsl(value)


def _run(*, value: str, source: str, target: str) -> ToolResult:
    if len(value) > _MAX_INPUT:
        raise ToolError("misc_input_too_large", str(_MAX_INPUT))
    red, green, blue = _parse(value, source)
    hue, lightness, saturation = colorsys.rgb_to_hls(red / 255, green / 255, blue / 255)
    degrees = round(hue * 360, 2) % 360
    saturation = round(saturation * 100, 2)
    lightness = round(lightness * 100, 2)
    formats = {
        "hex": f"#{red:02X}{green:02X}{blue:02X}",
        "rgb": f"rgb({red}, {green}, {blue})",
        "hsl": f"hsl({degrees:g}, {saturation:g}%, {lightness:g}%)",
    }
    return {"ok": True, "data": formats if target == "all" else formats[target]}


SPEC = ToolSpec(
    id="misc.color",
    group="misc",
    name_zh="颜色格式互转",
    name_en="Color format converter",
    params=(
        ParamSpec("value", "string", label_zh="颜色值", label_en="Color value"),
        ParamSpec(
            "source", "enum", required=False, default="auto",
            choices=("auto", *_FORMATS), label_zh="输入格式", label_en="Input format",
        ),
        ParamSpec(
            "target", "enum", required=False, default="all",
            choices=(*_FORMATS, "all"), label_zh="输出格式", label_en="Output format",
        ),
    ),
    run=_run,
)
