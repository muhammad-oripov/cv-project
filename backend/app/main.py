from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings, get_settings
from .database import Database
from .schemas import (
    AbsenceReportResponse,
    AdminUserResponse,
    EventResponse,
    EventReviewUpdate,
    LoginRequest,
    NotificationTestResponse,
    ScheduleResponse,
    ScheduleUpdate,
    ZoneResponse,
    ZoneUpsert,
)
from .services.auth import create_session_token, verify_admin_password, verify_session_token
from .services.monitor import MonitorService
from .services.notifier import TelegramNotifier
from .services.reports import build_absence_csv, build_absence_report, get_report_window
from .services.schedule import normalize_schedule, schedule_is_active, serialize_workdays


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.snapshot_dir.mkdir(parents=True, exist_ok=True)

    database = Database(settings.database_path)
    database.initialize(
        camera_id=settings.camera_id,
        camera_name=settings.camera_name,
        source_type=settings.camera_source_type,
        source=settings.camera_source,
        local_timezone=settings.local_timezone,
    )
    notifier = TelegramNotifier(settings)
    monitor = MonitorService(settings, database, notifier)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.monitor_enabled:
            monitor.start()
        try:
            yield
        finally:
            monitor.stop()

    app = FastAPI(title="Workplace Presence Monitoring", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.database = database
    app.state.notifier = notifier
    app.state.monitor = monitor

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def require_admin_session(request: Request, call_next):
        if request.method == "OPTIONS" or not _path_requires_auth(request.url.path):
            return await call_next(request)

        token = request.cookies.get(settings.session_cookie_name)
        if verify_session_token(settings, token) is None:
            return JSONResponse({"detail": "Not authenticated"}, status_code=status.HTTP_401_UNAUTHORIZED)

        return await call_next(request)

    app.mount("/snapshots", StaticFiles(directory=settings.snapshot_dir), name="snapshots")

    @app.post("/api/auth/login", response_model=AdminUserResponse)
    def login(payload: LoginRequest, response: Response) -> dict[str, str]:
        if not verify_admin_password(settings, payload.username, payload.password):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

        response.set_cookie(
            key=settings.session_cookie_name,
            value=create_session_token(settings, payload.username),
            max_age=settings.session_max_age_seconds,
            httponly=True,
            secure=settings.session_cookie_secure,
            samesite=settings.session_cookie_samesite,
            path="/",
        )
        return {"username": settings.admin_username}

    @app.post("/api/auth/logout")
    def logout(response: Response) -> dict[str, bool]:
        response.delete_cookie(
            key=settings.session_cookie_name,
            secure=settings.session_cookie_secure,
            samesite=settings.session_cookie_samesite,
            path="/",
        )
        return {"ok": True}

    @app.get("/api/auth/me", response_model=AdminUserResponse)
    def me() -> dict[str, str]:
        return {"username": settings.admin_username}

    @app.get("/api/cameras")
    def list_cameras() -> list[dict[str, Any]]:
        return database.list_cameras()

    @app.get("/api/status")
    def get_status() -> dict[str, Any]:
        return monitor.get_status()

    @app.get("/api/zones/{camera_id}", response_model=ZoneResponse)
    def get_zone(camera_id: str) -> dict[str, Any]:
        zone = database.get_zone(camera_id)
        if zone is None:
            raise HTTPException(status_code=404, detail="Zone not found")
        return zone

    @app.post("/api/zones", response_model=ZoneResponse)
    def upsert_zone(zone: ZoneUpsert) -> dict[str, Any]:
        _validate_zone_bounds(zone)
        if database.get_camera(zone.camera_id) is None:
            raise HTTPException(status_code=404, detail="Camera not found")
        return database.upsert_zone(zone.model_dump())

    @app.get("/api/events", response_model=list[EventResponse])
    def list_events(
        limit: int = Query(default=100, ge=1, le=500),
        event_type: str | None = None,
    ) -> list[dict[str, Any]]:
        events = database.list_events(limit=limit, event_type=event_type)
        return [_with_snapshot_url(event) for event in events]

    @app.patch("/api/events/{event_id}/review", response_model=EventResponse)
    def update_event_review(event_id: int, payload: EventReviewUpdate) -> dict[str, Any]:
        event = database.update_event_review(event_id, payload.review_status, payload.review_note)
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        return _with_snapshot_url(event)

    @app.get("/api/schedule", response_model=ScheduleResponse)
    def get_schedule() -> dict[str, Any]:
        schedule = normalize_schedule(database.get_schedule())
        schedule["active_now"] = schedule_is_active(database.get_schedule())
        return schedule

    @app.put("/api/schedule", response_model=ScheduleResponse)
    def update_schedule(payload: ScheduleUpdate) -> dict[str, Any]:
        if not payload.workdays:
            raise HTTPException(status_code=422, detail="At least one workday is required")
        row = database.update_schedule(
            {
                "enabled": payload.enabled,
                "timezone": payload.timezone,
                "workdays": serialize_workdays(payload.workdays),
                "start_time": payload.start_time,
                "end_time": payload.end_time,
                "break_start": payload.break_start or "",
                "break_end": payload.break_end or "",
            }
        )
        schedule = normalize_schedule(row)
        schedule["active_now"] = schedule_is_active(row)
        return schedule

    @app.get("/api/reports/absence", response_model=AbsenceReportResponse)
    def absence_report(
        period: str = Query(default="today", pattern="^(today|week|month)$"),
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        schedule = database.get_schedule()
        start_utc, end_utc = get_report_window(schedule, period, start, end)
        events = database.list_events_between(start_utc.isoformat(), end_utc.isoformat())
        return build_absence_report(events, start_utc, end_utc)

    @app.get("/api/reports/absence.csv", response_class=PlainTextResponse)
    def absence_report_csv(
        period: str = Query(default="today", pattern="^(today|week|month)$"),
        start: str | None = None,
        end: str | None = None,
    ) -> PlainTextResponse:
        schedule = database.get_schedule()
        start_utc, end_utc = get_report_window(schedule, period, start, end)
        events = database.list_events_between(start_utc.isoformat(), end_utc.isoformat())
        report = build_absence_report(events, start_utc, end_utc)
        return PlainTextResponse(
            build_absence_csv(report),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=absence-report.csv"},
        )

    @app.get("/api/stream/{camera_id}")
    def stream(camera_id: str) -> StreamingResponse:
        if camera_id != settings.camera_id:
            raise HTTPException(status_code=404, detail="Camera not found")
        return StreamingResponse(
            monitor.mjpeg_frames(),
            media_type="multipart/x-mixed-replace; boundary=frame",
        )

    @app.post("/api/notifications/test", response_model=NotificationTestResponse)
    def test_notification() -> dict[str, Any]:
        sent = notifier.send_message("Workplace monitoring test notification.")
        if notifier.enabled:
            message = "Telegram test sent." if sent else "Telegram test failed."
        else:
            message = "Telegram is not configured."
        return {"enabled": notifier.enabled, "sent": sent, "message": message}

    @app.websocket("/ws/status")
    async def status_socket(websocket: WebSocket) -> None:
        token = websocket.cookies.get(settings.session_cookie_name)
        if verify_session_token(settings, token) is None:
            await websocket.close(code=1008)
            return

        await websocket.accept()
        try:
            while True:
                await websocket.send_json(monitor.get_status())
                await asyncio.sleep(1)
        except WebSocketDisconnect:
            return

    return app


def _validate_zone_bounds(zone: ZoneUpsert) -> None:
    if zone.x + zone.width > 1:
        raise HTTPException(status_code=422, detail="Zone exceeds frame width")
    if zone.y + zone.height > 1:
        raise HTTPException(status_code=422, detail="Zone exceeds frame height")


def _with_snapshot_url(event: dict[str, Any]) -> dict[str, Any]:
    snapshot_path = event.get("snapshot_path")
    event["snapshot_url"] = f"/snapshots/{Path(snapshot_path).name}" if snapshot_path else None
    return event


def _path_requires_auth(path: str) -> bool:
    if path == "/api/auth/login":
        return False
    return path.startswith("/api/") or path.startswith("/snapshots/")


app = create_app()
