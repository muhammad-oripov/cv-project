from __future__ import annotations

from dataclasses import dataclass


STATUS_OK = "ok"
STATUS_PENDING = "absence_pending"
STATUS_ALERT = "alert"
STATUS_OUTSIDE_SCHEDULE = "outside_schedule"

EVENT_ABSENCE_ALERT = "absence_alert"
EVENT_ABSENCE_REMINDER = "absence_reminder"
EVENT_RECOVERED = "recovered"


@dataclass(frozen=True)
class Zone:
    id: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Detection:
    label: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2, (self.y1 + self.y2) / 2)


@dataclass(frozen=True)
class PresenceTransition:
    status: str
    event_type: str | None = None
    duration_seconds: float | None = None
    should_notify: bool = False
    message: str = ""


@dataclass
class PresenceState:
    status: str = STATUS_OK
    absent_since: float | None = None
    last_alert_at: float | None = None


def bbox_center_inside_zone(detection: Detection, zone: Zone) -> bool:
    center_x, center_y = detection.center
    return (
        zone.x <= center_x <= zone.x + zone.width
        and zone.y <= center_y <= zone.y + zone.height
    )


def has_person_in_zone(
    detections: list[Detection],
    zone: Zone,
    min_confidence: float,
) -> bool:
    return count_people_in_zone(detections, zone, min_confidence) > 0


def count_people_in_zone(
    detections: list[Detection],
    zone: Zone,
    min_confidence: float,
) -> int:
    return sum(
        1
        for detection in detections
        if detection.label == "person"
        and detection.confidence >= min_confidence
        and bbox_center_inside_zone(detection, zone)
    )


class PresenceStateMachine:
    def __init__(self, absence_threshold_seconds: int, notification_cooldown_seconds: int):
        self.absence_threshold_seconds = absence_threshold_seconds
        self.notification_cooldown_seconds = notification_cooldown_seconds
        self.state = PresenceState()

    def reset(self) -> None:
        self.state = PresenceState()

    def update(self, now_seconds: float, person_present: bool) -> PresenceTransition:
        if person_present:
            return self._handle_present(now_seconds)
        return self._handle_absent(now_seconds)

    def _handle_present(self, now_seconds: float) -> PresenceTransition:
        if self.state.status == STATUS_ALERT and self.state.absent_since is not None:
            duration = max(0.0, now_seconds - self.state.absent_since)
            self.state = PresenceState(status=STATUS_OK)
            return PresenceTransition(
                status=STATUS_OK,
                event_type=EVENT_RECOVERED,
                duration_seconds=duration,
                message=f"Worker presence recovered after {duration:.0f}s absence.",
            )

        self.state = PresenceState(status=STATUS_OK)
        return PresenceTransition(status=STATUS_OK, message="Worker present.")

    def _handle_absent(self, now_seconds: float) -> PresenceTransition:
        if self.state.status == STATUS_OK or self.state.absent_since is None:
            self.state.status = STATUS_PENDING
            self.state.absent_since = now_seconds
            return PresenceTransition(
                status=STATUS_PENDING,
                duration_seconds=0.0,
                message="Absence timer started.",
            )

        duration = max(0.0, now_seconds - self.state.absent_since)
        if self.state.status == STATUS_PENDING and duration >= self.absence_threshold_seconds:
            self.state.status = STATUS_ALERT
            self.state.last_alert_at = now_seconds
            return PresenceTransition(
                status=STATUS_ALERT,
                event_type=EVENT_ABSENCE_ALERT,
                duration_seconds=duration,
                should_notify=True,
                message=f"No worker detected in the zone for {duration:.0f}s.",
            )

        if self.state.status == STATUS_ALERT:
            last_alert_at = self.state.last_alert_at or now_seconds
            if now_seconds - last_alert_at >= self.notification_cooldown_seconds:
                self.state.last_alert_at = now_seconds
                return PresenceTransition(
                    status=STATUS_ALERT,
                    event_type=EVENT_ABSENCE_REMINDER,
                    duration_seconds=duration,
                    should_notify=True,
                    message=f"Worker still absent for {duration:.0f}s.",
                )

        return PresenceTransition(
            status=self.state.status,
            duration_seconds=duration,
            message=f"Worker absent for {duration:.0f}s.",
        )
