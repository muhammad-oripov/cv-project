from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class AdminUserResponse(BaseModel):
    username: str


class ZoneUpsert(BaseModel):
    id: str = "default-zone"
    camera_id: str = "default"
    name: str = "Main workplace"
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)


class ZoneResponse(ZoneUpsert):
    updated_at: str


class EventResponse(BaseModel):
    id: int
    camera_id: str
    zone_id: str
    event_type: str
    status: str
    message: str
    duration_seconds: float | None = None
    snapshot_path: str | None = None
    snapshot_url: str | None = None
    review_status: str = "unreviewed"
    review_note: str | None = None
    reviewed_at: str | None = None
    created_at: str


class EventReviewUpdate(BaseModel):
    review_status: str = Field(pattern="^(unreviewed|confirmed|false_alarm|ignored)$")
    review_note: str | None = None


class NotificationTestResponse(BaseModel):
    enabled: bool
    sent: bool
    message: str


class ScheduleUpdate(BaseModel):
    enabled: bool
    timezone: str = "Asia/Tashkent"
    workdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5])
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    break_start: str | None = Field(default="", pattern=r"^$|^\d{2}:\d{2}$")
    break_end: str | None = Field(default="", pattern=r"^$|^\d{2}:\d{2}$")


class ScheduleResponse(ScheduleUpdate):
    id: str
    active_now: bool
    updated_at: str


class AbsenceIncidentResponse(BaseModel):
    alert_id: int
    recovery_id: int | None = None
    started_at: str
    recovered_at: str | None = None
    duration_seconds: float | None = None
    review_status: str
    review_note: str | None = None


class AbsenceReportResponse(BaseModel):
    period_start: str
    period_end: str
    incident_count: int
    completed_incident_count: int
    total_downtime_seconds: float
    average_downtime_seconds: float
    longest_downtime_seconds: float
    confirmed_alert_count: int
    false_alarm_count: int
    unreviewed_alert_count: int
    incidents: list[AbsenceIncidentResponse]
