from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any


def normalize_schedule(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "enabled": bool(row["enabled"]),
        "timezone": row["timezone"],
        "workdays": _parse_workdays(row["workdays"]),
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "break_start": row.get("break_start") or "",
        "break_end": row.get("break_end") or "",
        "updated_at": row["updated_at"],
    }


def serialize_workdays(workdays: list[int]) -> str:
    cleaned = sorted({day for day in workdays if 0 <= day <= 6})
    return ",".join(str(day) for day in cleaned)


def schedule_is_active(schedule: dict[str, Any], at_utc: datetime | None = None) -> bool:
    normalized = normalize_schedule(schedule)
    if not normalized["enabled"]:
        return True

    try:
        local_tz = ZoneInfo(normalized["timezone"])
    except ZoneInfoNotFoundError:
        local_tz = timezone.utc

    now = at_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local_now = now.astimezone(local_tz)

    start = _parse_time(normalized["start_time"])
    end = _parse_time(normalized["end_time"])
    current = local_now.time()
    weekday = local_now.weekday()
    workdays = set(normalized["workdays"])

    if start <= end:
        active_day = weekday in workdays
    else:
        active_day = weekday in workdays if current >= start else ((weekday - 1) % 7) in workdays

    if not active_day or not _time_in_window(current, start, end):
        return False

    break_start = normalized.get("break_start")
    break_end = normalized.get("break_end")
    if break_start and break_end and _time_in_window(current, _parse_time(break_start), _parse_time(break_end)):
        return False

    return True


def _parse_workdays(value: str | list[int]) -> list[int]:
    if isinstance(value, list):
        return sorted({int(day) for day in value if 0 <= int(day) <= 6})
    if not value:
        return []
    return sorted({int(part) for part in value.split(",") if part.strip().isdigit() and 0 <= int(part) <= 6})


def _parse_time(value: str) -> time:
    hour, minute = value.split(":", 1)
    return time(hour=int(hour), minute=int(minute))


def _time_in_window(current: time, start: time, end: time) -> bool:
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end

