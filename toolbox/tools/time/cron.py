import re
from collections.abc import Iterator
from datetime import date, datetime, time, tzinfo

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import UTC, format_datetime, parse_datetime, parse_zone, wall_instants


_LIMITS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
_ITEM = re.compile(r"(\*|[0-9]+(?:-[0-9]+)?)(?:/([0-9]+))?")
_GREGORIAN_CYCLE_DAYS = 146097


def _field(text: str, minimum: int, maximum: int) -> set[int]:
    values = set()
    for part in text.split(","):
        match = _ITEM.fullmatch(part)
        if not match:
            raise ToolError("invalid_cron")
        span, stride = match.groups()
        step = int(stride or 1)
        if span == "*":
            first, last = minimum, maximum
        elif "-" in span:
            first, last = map(int, span.split("-"))
        elif stride is None:
            first = last = int(span)
        else:
            raise ToolError("invalid_cron")
        if not minimum <= first <= last <= maximum or step == 0:
            raise ToolError("invalid_cron")
        values.update(range(first, last + 1, step))
    return values


def _dates(start: date, months: set[int], days: set[int], weekdays: set[int],
           either_day: bool) -> Iterator[date]:
    first = start.toordinal()
    last = min(date.max.toordinal(), first + _GREGORIAN_CYCLE_DAYS)
    for ordinal in range(first, last + 1):
        day = date.fromordinal(ordinal)
        if day.month not in months:
            continue
        matches_day = day.day in days
        matches_weekday = day.isoweekday() % 7 in weekdays
        if either_day:
            if matches_day or matches_weekday:
                yield day
        elif matches_day and matches_weekday:
            yield day


def _next_five(expression: str, start: datetime, zone: tzinfo | None) -> list[str]:
    if len(expression) > 512:
        raise ToolError("invalid_cron")
    fields = expression.split()
    if len(fields) != 5:
        raise ToolError("invalid_cron")
    minutes, hours, days, months, weekdays = (
        _field(text, *limits) for text, limits in zip(fields, _LIMITS, strict=True)
    )
    weekdays = {number % 7 for number in weekdays}
    either_day = "*" not in fields[2] and "*" not in fields[4]
    first_day = start.astimezone(zone).date()
    times = [time(hour, minute) for hour in hours for minute in minutes]
    results = []
    for day in _dates(first_day, months, days, weekdays, either_day):
        candidates = sorted(
            instant
            for clock in times
            for instant in wall_instants(datetime.combine(day, clock), zone)
            if instant > start
        )
        for instant in candidates:
            results.append(format_datetime(instant, zone))
            if len(results) == 5:
                return results
    raise ToolError("cron_no_match")


def _run(*, expression: str, start: str, timezone: str) -> ToolResult:
    zone = parse_zone(timezone)
    try:
        after = parse_datetime(start, zone) if start.strip() else datetime.now(UTC)
        return {"ok": True, "data": _next_five(expression, after, zone)}
    except (OverflowError, OSError, ValueError):
        raise ToolError("time_out_of_range") from None


SPEC = ToolSpec(
    id="time.cron",
    group="time",
    name_zh="Cron 表达式解析（未来 5 次）",
    name_en="Cron expression (next 5 runs)",
    params=(
        ParamSpec(
            "expression", "string", label_zh="Cron 表达式（分 时 日 月 星期）",
            label_en="Cron expression (minute hour day month weekday)",
        ),
        ParamSpec(
            "start", "string", required=False, default="",
            label_zh="起点（不含，留空为当前时间）", label_en="Start (exclusive; leave blank for now)",
        ),
        ParamSpec(
            "timezone", "string", required=False, default="local",
            label_zh="调度时区（local、UTC、+08:00 或地区名）",
            label_en="Schedule time zone (local, UTC, +08:00 or region name)",
        ),
    ),
    run=_run,
)
