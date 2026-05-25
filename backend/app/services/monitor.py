from __future__ import annotations

import base64
from pathlib import Path
from threading import Event, Lock, Thread
import time
from typing import Any, Iterator

from ..config import Settings
from ..database import Database
from .detector import DisabledDetector, PersonDetector, YoloPersonDetector
from .notifier import TelegramNotifier
from .presence import (
    Detection,
    EVENT_ABSENCE_ALERT,
    PresenceStateMachine,
    STATUS_OUTSIDE_SCHEDULE,
    Zone,
    count_people_in_zone,
)
from .schedule import normalize_schedule, schedule_is_active


PLACEHOLDER_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQFxQYGBcU"
    "FhYaHSUfGhsjHBYWICwgIyYnKSopGR8tMC0oMCUoKSj/2wBDAQcHBwoIChMKChMoGhYaKCgoKCgo"
    "KCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCj/wAARCAABAAMDAREA"
    "AhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAX/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oADAMB"
    "AAIRAxEAPwCdAB//xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAEFAqf/xAAUEQEAAAAAAAAA"
    "AAAAAAAAAAAA/9oACAEDAQE/ASf/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oACAECAQE/ASf/xAAU"
    "EAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAY/Al//xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEB"
    "AAE/IV//2gAMAwEAAgADAAAAEP/EABQRAQAAAAAAAAAAAAAAAAAAABD/2gAIAQMBAT8QH//EABQR"
    "AQAAAAAAAAAAAAAAAAAAABD/2gAIAQIBAT8QH//EABQQAQAAAAAAAAAAAAAAAAAAABD/2gAIAQEA"
    "AT8QH//Z"
)


class MonitorService:
    def __init__(self, settings: Settings, database: Database, notifier: TelegramNotifier):
        self.settings = settings
        self.database = database
        self.notifier = notifier
        self._stop = Event()
        self._thread: Thread | None = None
        self._lock = Lock()
        self._latest_jpeg = PLACEHOLDER_JPEG
        self._latest_status: dict[str, Any] = {
            "camera_id": settings.camera_id,
            "status": "starting",
            "message": "Monitor is starting.",
            "person_present": False,
            "people_count_in_zone": 0,
            "schedule_active": True,
            "duration_seconds": None,
            "updated_at": None,
        }
        self._state_machine = PresenceStateMachine(
            settings.absence_threshold_seconds,
            settings.notification_cooldown_seconds,
        )

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = Thread(target=self._run, name="presence-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

    def get_status(self) -> dict[str, Any]:
        zone = self.database.get_zone(self.settings.camera_id)
        with self._lock:
            status = dict(self._latest_status)
        status["zone"] = zone
        return status

    def mjpeg_frames(self) -> Iterator[bytes]:
        delay = 1 / max(1, self.settings.stream_fps)
        while not self._stop.is_set():
            with self._lock:
                frame = self._latest_jpeg
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Cache-Control: no-cache\r\n\r\n"
                + frame
                + b"\r\n"
            )
            time.sleep(delay)

    def _run(self) -> None:
        camera = _build_camera_source(self.settings)
        detector = _build_detector(self.settings)
        interval = 1 / max(1, self.settings.stream_fps)

        while not self._stop.is_set():
            started_at = time.time()
            frame = camera.read()
            if frame is None:
                self._set_status(
                    {
                        "camera_id": self.settings.camera_id,
                        "status": "camera_unavailable",
                        "message": camera.error_message,
                        "person_present": False,
                        "people_count_in_zone": 0,
                        "schedule_active": False,
                        "duration_seconds": None,
                        "updated_at": time.time(),
                    }
                )
                time.sleep(1)
                continue

            zone_row = self.database.get_zone(self.settings.camera_id)
            zone = _zone_from_row(zone_row)
            detections = detector.detect(frame)
            people_count = count_people_in_zone(detections, zone, self.settings.detection_confidence)
            person_present = people_count > 0
            schedule_row = self.database.get_schedule()
            is_active_schedule = schedule_is_active(schedule_row)
            if is_active_schedule:
                transition = self._state_machine.update(time.time(), person_present)
            else:
                self._state_machine.reset()
                transition = _OutsideScheduleTransition()
            annotated = _draw_overlays(frame, detections, zone, transition.status, people_count)
            encoded = _encode_jpeg(annotated)

            if encoded:
                with self._lock:
                    self._latest_jpeg = encoded

            self._set_status(
                {
                    "camera_id": self.settings.camera_id,
                    "status": transition.status,
                    "message": transition.message,
                    "person_present": person_present,
                    "people_count_in_zone": people_count,
                    "schedule_active": is_active_schedule,
                    "schedule": normalize_schedule(schedule_row),
                    "duration_seconds": transition.duration_seconds,
                    "updated_at": time.time(),
                }
            )

            if transition.event_type:
                self._record_transition(zone, transition, encoded)

            elapsed = time.time() - started_at
            time.sleep(max(0.0, interval - elapsed))

        camera.release()

    def _record_transition(self, zone: Zone, transition: Any, frame_jpeg: bytes | None) -> None:
        event_id = self.database.create_event(
            camera_id=self.settings.camera_id,
            zone_id=zone.id,
            event_type=transition.event_type,
            status=transition.status,
            message=transition.message,
            duration_seconds=transition.duration_seconds,
        )

        snapshot_name: str | None = None
        if transition.event_type == EVENT_ABSENCE_ALERT and frame_jpeg:
            snapshot_name = f"event-{event_id}.jpg"
            self.settings.snapshot_dir.mkdir(parents=True, exist_ok=True)
            (self.settings.snapshot_dir / snapshot_name).write_bytes(frame_jpeg)
            self.database.update_event_snapshot(event_id, snapshot_name)

        if transition.should_notify:
            snapshot_url = ""
            if snapshot_name:
                snapshot_url = f"\nSnapshot: {self.settings.public_base_url}/snapshots/{snapshot_name}"
            self.notifier.send_message(
                "Workplace absence alert\n"
                f"Camera: {self.settings.camera_name}\n"
                f"Zone: {zone.id}\n"
                f"Event ID: {event_id}\n"
                f"Duration: {transition.duration_seconds:.0f}s"
                f"{snapshot_url}"
            )

    def _set_status(self, status: dict[str, Any]) -> None:
        with self._lock:
            self._latest_status = status


class _CameraSource:
    error_message = "Camera is unavailable."

    def read(self) -> Any | None:
        return None

    def release(self) -> None:
        return None


class _OutsideScheduleTransition:
    status = STATUS_OUTSIDE_SCHEDULE
    event_type = None
    duration_seconds = None
    should_notify = False
    message = "Outside working schedule; absence alerts are paused."


class _OpenCVCameraSource(_CameraSource):
    def __init__(self, source: str):
        self.error_message = "Camera frame is unavailable."
        self._cv2 = None
        self._capture = None
        try:
            import cv2

            self._cv2 = cv2
            opencv_source: int | str = int(source) if source.isdigit() else source
            self._capture = cv2.VideoCapture(opencv_source)
            if not self._capture.isOpened():
                self.error_message = f"Could not open camera source {source}."
        except Exception as exc:
            self.error_message = f"OpenCV camera unavailable: {exc}"

    def read(self) -> Any | None:
        if self._capture is None or not self._capture.isOpened():
            return None
        ok, frame = self._capture.read()
        if not ok:
            return None
        return frame

    def release(self) -> None:
        if self._capture is not None:
            self._capture.release()


def _build_camera_source(settings: Settings) -> _CameraSource:
    return _OpenCVCameraSource(settings.camera_source)


def _build_detector(settings: Settings) -> PersonDetector:
    if settings.detector_backend.lower() != "yolo":
        return DisabledDetector(f"Detector backend {settings.detector_backend} disabled.")
    try:
        return YoloPersonDetector(settings.yolo_model, settings.detection_confidence)
    except Exception as exc:
        return DisabledDetector(f"YOLO detector unavailable: {exc}")


def _zone_from_row(row: dict[str, Any] | None) -> Zone:
    if row is None:
        return Zone(id="default-zone", x=0.2, y=0.2, width=0.6, height=0.6)
    return Zone(
        id=row["id"],
        x=float(row["x"]),
        y=float(row["y"]),
        width=float(row["width"]),
        height=float(row["height"]),
    )


def _draw_overlays(frame: Any, detections: list[Detection], zone: Zone, status: str, people_count: int) -> Any:
    try:
        import cv2
    except Exception:
        return frame

    height, width = frame.shape[:2]
    zone_color = (22, 163, 74) if status == "ok" else (245, 158, 11)
    if status == "alert":
        zone_color = (220, 38, 38)

    x1 = int(zone.x * width)
    y1 = int(zone.y * height)
    x2 = int((zone.x + zone.width) * width)
    y2 = int((zone.y + zone.height) * height)
    cv2.rectangle(frame, (x1, y1), (x2, y2), zone_color, 2)
    cv2.putText(frame, status.upper(), (x1 + 8, max(24, y1 + 24)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, zone_color, 2)
    cv2.putText(
        frame,
        f"people in zone: {people_count}",
        (x1 + 8, max(50, y1 + 52)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.62,
        zone_color,
        2,
    )

    for detection in detections:
        dx1 = int(detection.x1 * width)
        dy1 = int(detection.y1 * height)
        dx2 = int(detection.x2 * width)
        dy2 = int(detection.y2 * height)
        cv2.rectangle(frame, (dx1, dy1), (dx2, dy2), (14, 116, 144), 2)
        label = f"person {detection.confidence:.2f}"
        cv2.putText(frame, label, (dx1, max(18, dy1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (14, 116, 144), 2)

    return frame


def _encode_jpeg(frame: Any) -> bytes | None:
    try:
        import cv2

        ok, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            return None
        return buffer.tobytes()
    except Exception:
        return None
