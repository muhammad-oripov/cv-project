import unittest
from datetime import datetime, timezone

from backend.app.services.reports import build_absence_report
from backend.app.services.schedule import schedule_is_active, serialize_workdays


class ScheduleTests(unittest.TestCase):
    def test_disabled_schedule_is_always_active(self) -> None:
        schedule = {
            "id": "default",
            "enabled": 0,
            "timezone": "Asia/Tashkent",
            "workdays": "0",
            "start_time": "08:00",
            "end_time": "09:00",
            "break_start": "",
            "break_end": "",
            "updated_at": "",
        }
        self.assertTrue(schedule_is_active(schedule, datetime(2026, 5, 24, 1, 0, tzinfo=timezone.utc)))

    def test_enabled_schedule_checks_workday_and_time(self) -> None:
        schedule = {
            "id": "default",
            "enabled": 1,
            "timezone": "UTC",
            "workdays": "0,1,2,3,4",
            "start_time": "08:00",
            "end_time": "17:00",
            "break_start": "12:00",
            "break_end": "13:00",
            "updated_at": "",
        }
        self.assertTrue(schedule_is_active(schedule, datetime(2026, 5, 22, 10, 0, tzinfo=timezone.utc)))
        self.assertFalse(schedule_is_active(schedule, datetime(2026, 5, 22, 12, 30, tzinfo=timezone.utc)))
        self.assertFalse(schedule_is_active(schedule, datetime(2026, 5, 23, 10, 0, tzinfo=timezone.utc)))

    def test_serialize_workdays_sorts_and_deduplicates(self) -> None:
        self.assertEqual(serialize_workdays([5, 1, 1, 8, -1, 0]), "0,1,5")


class ReportTests(unittest.TestCase):
    def test_report_pairs_alert_and_recovery(self) -> None:
        events = [
            {
                "id": 1,
                "event_type": "absence_alert",
                "created_at": "2026-05-22T10:00:00+00:00",
                "review_status": "confirmed",
                "review_note": "",
            },
            {
                "id": 2,
                "event_type": "recovered",
                "created_at": "2026-05-22T10:03:00+00:00",
                "duration_seconds": 180,
                "review_status": "unreviewed",
                "review_note": "",
            },
        ]
        report = build_absence_report(
            events,
            datetime(2026, 5, 22, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 5, 23, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(report["incident_count"], 1)
        self.assertEqual(report["completed_incident_count"], 1)
        self.assertEqual(report["total_downtime_seconds"], 180)
        self.assertEqual(report["confirmed_alert_count"], 1)


if __name__ == "__main__":
    unittest.main()
