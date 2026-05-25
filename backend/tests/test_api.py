import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock


FASTAPI_AVAILABLE = importlib.util.find_spec("fastapi") is not None


def _login(client) -> None:
    response = client.post("/api/auth/login", json={"username": "admin", "password": "change-me"})
    assert response.status_code == 200


@unittest.skipUnless(FASTAPI_AVAILABLE, "FastAPI dependencies are not installed")
class ApiTests(unittest.TestCase):
    def test_api_requires_admin_session(self) -> None:
        from fastapi.testclient import TestClient

        from backend.app.config import Settings
        from backend.app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(data_dir=Path(tmp), monitor_enabled=False)
            with TestClient(create_app(settings)) as client:
                blocked = client.get("/api/status")
                self.assertEqual(blocked.status_code, 401)

                bad_login = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
                self.assertEqual(bad_login.status_code, 401)

                _login(client)
                allowed = client.get("/api/status")
                self.assertEqual(allowed.status_code, 200)

    def test_create_zone_and_list_events(self) -> None:
        from fastapi.testclient import TestClient

        from backend.app.config import Settings
        from backend.app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(data_dir=Path(tmp), monitor_enabled=False)
            with TestClient(create_app(settings)) as client:
                _login(client)
                zone_response = client.post(
                    "/api/zones",
                    json={
                        "id": "default-zone",
                        "camera_id": "default",
                        "name": "Packing station",
                        "x": 0.1,
                        "y": 0.2,
                        "width": 0.5,
                        "height": 0.4,
                    },
                )
                self.assertEqual(zone_response.status_code, 200)
                self.assertEqual(zone_response.json()["name"], "Packing station")

                events_response = client.get("/api/events")
                self.assertEqual(events_response.status_code, 200)
                self.assertEqual(events_response.json(), [])

    def test_notification_endpoint_uses_notifier_without_real_telegram(self) -> None:
        from fastapi.testclient import TestClient

        from backend.app.config import Settings
        from backend.app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(
                data_dir=Path(tmp),
                monitor_enabled=False,
                telegram_bot_token="token",
                telegram_chat_id="chat",
            )
            app = create_app(settings)
            app.state.notifier.send_message = Mock(return_value=True)
            with TestClient(app) as client:
                _login(client)
                response = client.post("/api/notifications/test")
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()["sent"])
                app.state.notifier.send_message.assert_called_once()

    def test_schedule_report_and_event_review(self) -> None:
        from fastapi.testclient import TestClient

        from backend.app.config import Settings
        from backend.app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(data_dir=Path(tmp), monitor_enabled=False)
            app = create_app(settings)
            with TestClient(app) as client:
                _login(client)
                schedule_response = client.put(
                    "/api/schedule",
                    json={
                        "enabled": True,
                        "timezone": "Asia/Tashkent",
                        "workdays": [0, 1, 2, 3, 4, 5],
                        "start_time": "08:00",
                        "end_time": "20:00",
                        "break_start": "",
                        "break_end": "",
                    },
                )
                self.assertEqual(schedule_response.status_code, 200)
                self.assertTrue(schedule_response.json()["enabled"])

                alert_id = app.state.database.create_event(
                    camera_id="default",
                    zone_id="default-zone",
                    event_type="absence_alert",
                    status="alert",
                    message="No worker detected.",
                    duration_seconds=30,
                )
                app.state.database.create_event(
                    camera_id="default",
                    zone_id="default-zone",
                    event_type="recovered",
                    status="ok",
                    message="Worker returned.",
                    duration_seconds=125,
                )

                review_response = client.patch(
                    f"/api/events/{alert_id}/review",
                    json={"review_status": "confirmed", "review_note": "Checked by supervisor"},
                )
                self.assertEqual(review_response.status_code, 200)
                self.assertEqual(review_response.json()["review_status"], "confirmed")

                report_response = client.get("/api/reports/absence?period=today")
                self.assertEqual(report_response.status_code, 200)
                report = report_response.json()
                self.assertEqual(report["incident_count"], 1)
                self.assertEqual(report["completed_incident_count"], 1)
                self.assertEqual(report["total_downtime_seconds"], 125)

                csv_response = client.get("/api/reports/absence.csv?period=today")
                self.assertEqual(csv_response.status_code, 200)
                self.assertIn("alert_id,recovery_id", csv_response.text)


if __name__ == "__main__":
    unittest.main()
