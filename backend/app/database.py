from __future__ import annotations

from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
import sqlite3
from collections.abc import Iterator
from typing import Any


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = RLock()

    def initialize(self, camera_id: str, camera_name: str, source_type: str, source: str, local_timezone: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connection() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS cameras (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS zones (
                    id TEXT PRIMARY KEY,
                    camera_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    x REAL NOT NULL,
                    y REAL NOT NULL,
                    width REAL NOT NULL,
                    height REAL NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(camera_id) REFERENCES cameras(id)
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    camera_id TEXT NOT NULL,
                    zone_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    message TEXT NOT NULL,
                    duration_seconds REAL,
                    snapshot_path TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS schedules (
                    id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL,
                    timezone TEXT NOT NULL,
                    workdays TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    break_start TEXT,
                    break_end TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._ensure_column(conn, "events", "review_status", "TEXT NOT NULL DEFAULT 'unreviewed'")
            self._ensure_column(conn, "events", "review_note", "TEXT")
            self._ensure_column(conn, "events", "reviewed_at", "TEXT")
            now = _now_iso()
            conn.execute(
                """
                INSERT INTO cameras (id, name, source_type, source, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    source_type=excluded.source_type,
                    source=excluded.source
                """,
                (camera_id, camera_name, source_type, source, now),
            )
            existing_zone = conn.execute(
                "SELECT id FROM zones WHERE camera_id = ? LIMIT 1",
                (camera_id,),
            ).fetchone()
            if existing_zone is None:
                conn.execute(
                    """
                    INSERT INTO zones (id, camera_id, name, x, y, width, height, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("default-zone", camera_id, "Main workplace", 0.2, 0.2, 0.6, 0.6, now),
                )
            existing_schedule = conn.execute("SELECT id FROM schedules WHERE id = 'default'").fetchone()
            if existing_schedule is None:
                conn.execute(
                    """
                    INSERT INTO schedules (
                        id, enabled, timezone, workdays, start_time, end_time,
                        break_start, break_end, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("default", 0, local_timezone, "0,1,2,3,4,5", "08:00", "20:00", "", "", now),
                )

    def get_camera(self, camera_id: str) -> dict[str, Any] | None:
        with self._lock, self._connection() as conn:
            row = conn.execute("SELECT * FROM cameras WHERE id = ?", (camera_id,)).fetchone()
            return _row_to_dict(row)

    def list_cameras(self) -> list[dict[str, Any]]:
        with self._lock, self._connection() as conn:
            rows = conn.execute("SELECT * FROM cameras ORDER BY created_at ASC").fetchall()
            return [_row_to_dict(row) for row in rows if row is not None]

    def get_zone(self, camera_id: str) -> dict[str, Any] | None:
        with self._lock, self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM zones WHERE camera_id = ? ORDER BY updated_at DESC LIMIT 1",
                (camera_id,),
            ).fetchone()
            return _row_to_dict(row)

    def upsert_zone(self, zone: dict[str, Any]) -> dict[str, Any]:
        now = _now_iso()
        zone_id = zone.get("id") or "default-zone"
        name = zone.get("name") or "Main workplace"
        with self._lock, self._connection() as conn:
            conn.execute(
                """
                INSERT INTO zones (id, camera_id, name, x, y, width, height, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    camera_id=excluded.camera_id,
                    name=excluded.name,
                    x=excluded.x,
                    y=excluded.y,
                    width=excluded.width,
                    height=excluded.height,
                    updated_at=excluded.updated_at
                """,
                (
                    zone_id,
                    zone["camera_id"],
                    name,
                    zone["x"],
                    zone["y"],
                    zone["width"],
                    zone["height"],
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM zones WHERE id = ?", (zone_id,)).fetchone()
            result = _row_to_dict(row)
            if result is None:
                raise RuntimeError("zone upsert failed")
            return result

    def create_event(
        self,
        camera_id: str,
        zone_id: str,
        event_type: str,
        status: str,
        message: str,
        duration_seconds: float | None = None,
        snapshot_path: str | None = None,
    ) -> int:
        with self._lock, self._connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO events (
                    camera_id, zone_id, event_type, status, message,
                    duration_seconds, snapshot_path, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    camera_id,
                    zone_id,
                    event_type,
                    status,
                    message,
                    duration_seconds,
                    snapshot_path,
                    _now_iso(),
                ),
            )
            return int(cursor.lastrowid)

    def update_event_snapshot(self, event_id: int, snapshot_path: str) -> None:
        with self._lock, self._connection() as conn:
            conn.execute(
                "UPDATE events SET snapshot_path = ? WHERE id = ?",
                (snapshot_path, event_id),
            )

    def update_event_review(self, event_id: int, review_status: str, review_note: str | None) -> dict[str, Any] | None:
        with self._lock, self._connection() as conn:
            conn.execute(
                """
                UPDATE events
                SET review_status = ?, review_note = ?, reviewed_at = ?
                WHERE id = ?
                """,
                (review_status, review_note or "", _now_iso(), event_id),
            )
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            return _row_to_dict(row)

    def list_events(self, limit: int = 100, event_type: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        with self._lock, self._connection() as conn:
            if event_type:
                rows = conn.execute(
                    """
                    SELECT * FROM events
                    WHERE event_type = ?
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (event_type, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM events
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [_row_to_dict(row) for row in rows if row is not None]

    def list_events_between(self, start_iso: str, end_iso: str) -> list[dict[str, Any]]:
        with self._lock, self._connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM events
                WHERE created_at >= ? AND created_at < ?
                ORDER BY created_at ASC, id ASC
                """,
                (start_iso, end_iso),
            ).fetchall()
            return [_row_to_dict(row) for row in rows if row is not None]

    def get_schedule(self) -> dict[str, Any]:
        with self._lock, self._connection() as conn:
            row = conn.execute("SELECT * FROM schedules WHERE id = 'default'").fetchone()
            result = _row_to_dict(row)
            if result is None:
                raise RuntimeError("default schedule is missing")
            return result

    def update_schedule(self, schedule: dict[str, Any]) -> dict[str, Any]:
        with self._lock, self._connection() as conn:
            conn.execute(
                """
                INSERT INTO schedules (
                    id, enabled, timezone, workdays, start_time, end_time,
                    break_start, break_end, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    enabled=excluded.enabled,
                    timezone=excluded.timezone,
                    workdays=excluded.workdays,
                    start_time=excluded.start_time,
                    end_time=excluded.end_time,
                    break_start=excluded.break_start,
                    break_end=excluded.break_end,
                    updated_at=excluded.updated_at
                """,
                (
                    "default",
                    1 if schedule["enabled"] else 0,
                    schedule["timezone"],
                    schedule["workdays"],
                    schedule["start_time"],
                    schedule["end_time"],
                    schedule.get("break_start") or "",
                    schedule.get("break_end") or "",
                    _now_iso(),
                ),
            )
            row = conn.execute("SELECT * FROM schedules WHERE id = 'default'").fetchone()
            result = _row_to_dict(row)
            if result is None:
                raise RuntimeError("schedule update failed")
            return result

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _ensure_column(self, conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}
