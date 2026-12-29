import re
from datetime import datetime, timedelta

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import UTC, format_datetime, parse_datetime, parse_zone


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _run(*, value: str, mode: str, unit: str, timezone: str) -> ToolResult:
    zone = parse_zone(timezone)
    tick = timedelta(milliseconds=1) if unit == "milliseconds" else timedelta(seconds=1)
    try:
        if mode == "to_timestamp":
            instant = parse_datetime(value, zone)
            return {"ok": True, "data": (instant - _EPOCH) // tick}
        if not re.fullmatch(r"[+-]?[0-9]{1,18}", value.strip()):
            raise ToolError("invalid_timestamp")
        instant = _EPOCH + int(value) * tick
        return {"ok": True, "data": format_datetime(instant, zone, unit)}
    except (OverflowError, OSError, ValueError):
        raise ToolError("time_out_of_range") from None


SPEC = ToolSpec(
    id="time.timestamp",
    group="time",
    name_zh="时间戳与日期互转",
    name_en="Unix timestamp and date conversion",
    params=(
        ParamSpec(
            "value", "string", label_zh="时间戳或日期时间（YYYY-MM-DD HH:MM:SS.sss）",
            label_en="Timestamp or date and time (YYYY-MM-DD HH:MM:SS.sss)",
        ),
        ParamSpec(
            "mode", "enum", required=False, default="to_datetime",
            choices=("to_datetime", "to_timestamp"), label_zh="转换方向", label_en="Direction",
        ),
        ParamSpec(
            "unit", "enum", required=False, default="seconds", choices=("seconds", "milliseconds"),
            label_zh="时间戳单位", label_en="Timestamp unit",
        ),
        ParamSpec(
            "timezone", "string", required=False, default="UTC",
            label_zh="时区（UTC 或 local 本地时区）", label_en="Time zone (UTC or local)",
        ),
    ),
    run=_run,
)
