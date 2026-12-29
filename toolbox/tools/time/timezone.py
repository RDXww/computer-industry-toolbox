from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import format_datetime, parse_datetime, parse_zone


def _run(*, value: str, from_tz: str, to_tz: str) -> ToolResult:
    source = parse_zone(from_tz)
    target = parse_zone(to_tz)
    try:
        instant = parse_datetime(value, source)
        return {"ok": True, "data": format_datetime(instant, target)}
    except (OverflowError, OSError, ValueError):
        raise ToolError("time_out_of_range") from None


SPEC = ToolSpec(
    id="time.timezone",
    group="time",
    name_zh="时区换算",
    name_en="Time zone conversion",
    params=(
        ParamSpec(
            "value", "string", label_zh="日期时间（YYYY-MM-DD HH:MM:SS，显式偏移优先）",
            label_en="Date and time (YYYY-MM-DD HH:MM:SS, explicit offset takes priority)",
        ),
        ParamSpec(
            "from_tz", "string", required=False, default="UTC",
            label_zh="源时区（UTC、local、+08:00 或地区名）",
            label_en="Source time zone (UTC, local, +08:00 or region name)",
        ),
        ParamSpec(
            "to_tz", "string", required=False, default="local",
            label_zh="目标时区（如 Asia/Shanghai）", label_en="Target time zone (e.g. Asia/Shanghai)",
        ),
    ),
    run=_run,
)
