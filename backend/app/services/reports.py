from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import csv
from io import StringIO
from typing import Any

from .presence import EVENT_ABSENCE_ALERT, EVENT_RECOVERED
from .schedule import normalize_schedule


def get_report_window(schedule: dict[str, Any], period: str, start: str | None = None, end: str | None = None) -> tuple[datetime, datetime]:
    timezone_name = normalize_schedule(schedule)["timezone"]
    try:
        local_tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        local_tz = timezone.utc

    if start and end:
        start_dt = datetime.fromisoformat(start).replace(tzinfo=local_tz)
        end_dt = datetime.fromisoformat(end).replace(tzinfo=local_tz) + timedelta(days=1)
        return start_dt.astimezone(timezone.utc), end_dt.astimezone(timezone.utc)

    now = datetime.now(local_tz)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if period == "week":
        local_start = day_start - timedelta(days=day_start.weekday())
    elif period == "month":
        local_start = day_start.replace(day=1)
    else:
        local_start = day_start

    return local_start.astimezone(timezone.utc), now.astimezone(timezone.utc)


def build_absence_report(events: list[dict[str, Any]], start_utc: datetime, end_utc: datetime) -> dict[str, Any]:
    alerts = [event for event in events if event["event_type"] == EVENT_ABSENCE_ALERT]
    incidents = _pair_incidents(events)
    counted_incidents = [incident for incident in incidents if incident["review_status"] != "false_alarm"]
    durations = [incident["duration_seconds"] for incident in counted_incidents if incident["duration_seconds"] is not None]

    total_seconds = sum(durations)
    completed = len(durations)
    return {
        "period_start": start_utc.isoformat(),
        "period_end": end_utc.isoformat(),
        "incident_count": len(alerts),
        "completed_incident_count": completed,
        "total_downtime_seconds": total_seconds,
        "average_downtime_seconds": total_seconds / completed if completed else 0,
        "longest_downtime_seconds": max(durations) if durations else 0,
        "confirmed_alert_count": sum(1 for event in alerts if event.get("review_status") == "confirmed"),
        "false_alarm_count": sum(1 for event in alerts if event.get("review_status") == "false_alarm"),
        "unreviewed_alert_count": sum(1 for event in alerts if event.get("review_status", "unreviewed") == "unreviewed"),
        "incidents": incidents,
    }


def build_absence_csv(report: dict[str, Any]) -> str:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "alert_id",
            "recovery_id",
            "started_at",
            "recovered_at",
            "duration_minutes",
            "review_status",
            "review_note",
        ]
    )
    for incident in report["incidents"]:
        duration = incident["duration_seconds"]
        writer.writerow(
            [
                incident["alert_id"],
                incident["recovery_id"] or "",
                incident["started_at"],
                incident["recovered_at"] or "",
                round(duration / 60, 2) if duration is not None else "",
                incident["review_status"],
                incident["review_note"] or "",
            ]
        )
    return output.getvalue()


def _pair_incidents(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    incidents: list[dict[str, Any]] = []
    active_alert: dict[str, Any] | None = None

    for event in events:
        if event["event_type"] == EVENT_ABSENCE_ALERT:
            active_alert = event
            incidents.append(
                {
                    "alert_id": event["id"],
                    "recovery_id": None,
                    "started_at": event["created_at"],
                    "recovered_at": None,
                    "duration_seconds": None,
                    "review_status": event.get("review_status", "unreviewed"),
                    "review_note": event.get("review_note") or "",
                }
            )
        elif event["event_type"] == EVENT_RECOVERED and active_alert is not None:
            incidents[-1]["recovery_id"] = event["id"]
            incidents[-1]["recovered_at"] = event["created_at"]
            incidents[-1]["duration_seconds"] = event.get("duration_seconds")
            active_alert = None

    return incidents

