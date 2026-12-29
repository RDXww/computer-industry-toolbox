from datetime import timedelta

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import parse_datetime, parse_zone


_MICROS_PER_SECOND = 1_000_000
_MICROS_PER_MILLISECOND = 1_000
_SECONDS_PER_DAY = 86_400


def _decompose(total_seconds: int) -> tuple[dict, dict]:
    absolute = abs(total_seconds)
    days, remainder = divmod(absolute, _SECONDS_PER_DAY)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    breakdown = {"days": days, "hours": hours, "minutes": minutes, "seconds": seconds}
    sign = -1 if total_seconds < 0 else 1
    signed = {key: sign * value for key, value in breakdown.items()}
    return breakdown, signed


def _run(*, start: str, end: str, timezone: str) -> ToolResult:
    zone = parse_zone(timezone)
    try:
        start_instant = parse_datetime(start, zone)
        end_instant = parse_datetime(end, zone)
        delta = end_instant - start_instant
    except ToolError:
        raise
    except (OverflowError, OSError, ValueError):
        raise ToolError("time_out_of_range") from None

    total_microseconds = delta // timedelta(microseconds=1)
    # seconds/milliseconds 均为向下取整（floor）的带符号整数；
    # breakdown/breakdown_signed 按 floor 秒分解，不含毫秒分量，
    # 其加权和（days*86400+hours*3600+minutes*60+seconds）等于 seconds，
    # 而不是精确总时长；精确总量请用 total_seconds/total_milliseconds。
    seconds = total_microseconds // _MICROS_PER_SECOND
    milliseconds = total_microseconds // _MICROS_PER_MILLISECOND
    if total_microseconds % _MICROS_PER_SECOND == 0:
        # 整秒差值返回 int，避免 9000.0 这类浮点。
        total_seconds = seconds
    else:
        # 非整秒返回保留微秒精度的 float；round(..., 6) 消除二进制浮点尾差。
        total_seconds = round(total_microseconds / _MICROS_PER_SECOND, 6)
    breakdown, breakdown_signed = _decompose(seconds)

    if total_microseconds > 0:
        direction = "forward"
    elif total_microseconds < 0:
        direction = "backward"
    else:
        direction = "equal"

    return {
        "ok": True,
        "data": {
            "start_iso": start_instant.isoformat(),
            "end_iso": end_instant.isoformat(),
            "direction": direction,
            "seconds": seconds,
            "total_seconds": total_seconds,
            "milliseconds": milliseconds,
            # 毫秒总量：亚毫秒部分向下取整（与 milliseconds 同值）。
            "total_milliseconds": milliseconds,
            "days": breakdown_signed["days"],
            "breakdown": breakdown,
            "breakdown_signed": breakdown_signed,
        },
    }


SPEC = ToolSpec(
    id="time.date_diff",
    group="time",
    name_zh="日期时间差计算",
    name_en="Date and time difference",
    params=(
        ParamSpec(
            "start", "text",
            label_zh="开始时间（YYYY-MM-DD HH:MM:SS，可带毫秒与偏移）",
            label_en="Start (YYYY-MM-DD HH:MM:SS, optional milliseconds and offset)",
        ),
        ParamSpec(
            "end", "text",
            label_zh="结束时间（格式同开始时间）",
            label_en="End (same format as start)",
        ),
        ParamSpec(
            "timezone", "string", required=False, default="local",
            label_zh="时区（UTC/local/固定偏移/IANA 名）",
            label_en="Time zone (UTC/local/fixed offset/IANA name)",
        ),
    ),
    run=_run,
)
