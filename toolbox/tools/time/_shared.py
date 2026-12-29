import re
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ...core import ToolError


UTC = timezone.utc
_DATE_TIME = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2})"
    r"(?:[ T]([0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,3})?)?)"
    r"(Z|[+-][0-9]{2}:[0-5][0-9](?::[0-5][0-9])?)?)?"
)


def parse_zone(value: str) -> tzinfo | None:
    name = value.strip()
    if name.lower() == "local":
        return None
    if name.upper() in ("UTC", "Z"):
        return UTC
    offset = re.fullmatch(r"(?:UTC)?([+-])([0-9]{1,2})(?::?([0-5][0-9]))?", name, re.I)
    if offset and int(offset[2]) < 24:
        delta = timedelta(hours=int(offset[2]), minutes=int(offset[3] or 0))
        return timezone(delta if offset[1] == "+" else -delta)
    if len(name) <= 128 and re.fullmatch(r"[A-Za-z][A-Za-z0-9_+/-]*", name):
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            pass
    raise ToolError("invalid_timezone")


def wall_instants(wall: datetime, zone: tzinfo | None) -> set[datetime]:
    instants = set()
    for fold in (0, 1):
        instant = wall.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == wall:
            instants.add(instant)
    return instants


def parse_datetime(value: str, zone: tzinfo | None) -> datetime:
    match = _DATE_TIME.fullmatch(value.strip())
    if not match:
        raise ToolError("invalid_datetime")
    day, clock, offset = match.groups(default="")
    if "." in clock:
        clock = clock.ljust(12, "0")
    if offset == "Z":
        offset = "+00:00"
    try:
        parsed = datetime.fromisoformat(f"{day}T{clock or '00:00'}{offset}")
    except ValueError:
        raise ToolError("invalid_datetime") from None
    if parsed.tzinfo is not None:
        return parsed.astimezone(UTC)
    instants = wall_instants(parsed, zone)
    if not instants:
        raise ToolError("nonexistent_time")
    return min(instants)


def format_datetime(instant: datetime, zone: tzinfo | None, unit: str = "seconds") -> str:
    if instant.microsecond:
        unit = "milliseconds"
    return instant.astimezone(zone).isoformat(sep=" ", timespec=unit)
