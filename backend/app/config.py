from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    return float(value)


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    return int(value)


def _env_list(name: str, default: list[str]) -> list[str]:
    value = os.getenv(name)
    if value is None:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    app_env: str = "development"
    public_base_url: str = "http://localhost:8000"
    local_timezone: str = "Asia/Tashkent"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    admin_username: str = "admin"
    admin_password: str = "change-me"
    session_secret: str = "change-me-dev-secret"
    session_cookie_name: str = "admin_session"
    session_cookie_secure: bool = False
    session_cookie_samesite: str = "lax"
    session_max_age_seconds: int = 28800
    data_dir: Path = PROJECT_ROOT / "data"
    camera_id: str = "default"
    camera_name: str = "Notebook webcam"
    camera_source_type: str = "webcam"
    camera_source: str = "0"
    yolo_model: str = "yolo11n.pt"
    detector_backend: str = "yolo"
    detection_confidence: float = 0.35
    absence_threshold_seconds: int = 30
    notification_cooldown_seconds: int = 600
    stream_fps: int = 10
    monitor_enabled: bool = True
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    @property
    def database_path(self) -> Path:
        return self.data_dir / "monitor.db"

    @property
    def snapshot_dir(self) -> Path:
        return self.data_dir / "snapshots"


def get_settings() -> Settings:
    _load_dotenv(PROJECT_ROOT / ".env")
    data_dir = Path(os.getenv("DATA_DIR", PROJECT_ROOT / "data")).resolve()
    yolo_model = _resolve_project_file(os.getenv("YOLO_MODEL", "yolo11n.pt"))
    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        public_base_url=os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/"),
        local_timezone=os.getenv("LOCAL_TIMEZONE", "Asia/Tashkent"),
        cors_origins=tuple(
            _env_list("CORS_ORIGINS", ["http://localhost:5173", "http://127.0.0.1:5173"])
        ),
        admin_username=os.getenv("ADMIN_USERNAME", "admin"),
        admin_password=os.getenv("ADMIN_PASSWORD", "change-me"),
        session_secret=os.getenv("SESSION_SECRET", "change-me-dev-secret"),
        session_cookie_name=os.getenv("SESSION_COOKIE_NAME", "admin_session"),
        session_cookie_secure=_env_bool("SESSION_COOKIE_SECURE", False),
        session_cookie_samesite=os.getenv("SESSION_COOKIE_SAMESITE", "lax"),
        session_max_age_seconds=_env_int("SESSION_MAX_AGE_SECONDS", 28800),
        data_dir=data_dir,
        camera_id=os.getenv("CAMERA_ID", "default"),
        camera_name=os.getenv("CAMERA_NAME", "Notebook webcam"),
        camera_source_type=os.getenv("CAMERA_SOURCE_TYPE", "webcam"),
        camera_source=os.getenv("CAMERA_SOURCE", "0"),
        yolo_model=yolo_model,
        detector_backend=os.getenv("DETECTOR_BACKEND", "yolo"),
        detection_confidence=_env_float("DETECTION_CONFIDENCE", 0.35),
        absence_threshold_seconds=_env_int("ABSENCE_THRESHOLD_SECONDS", 30),
        notification_cooldown_seconds=_env_int("NOTIFICATION_COOLDOWN_SECONDS", 600),
        stream_fps=max(1, _env_int("STREAM_FPS", 10)),
        monitor_enabled=_env_bool("MONITOR_ENABLED", True),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
    )


def _resolve_project_file(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    candidate = PROJECT_ROOT / path
    if candidate.exists():
        return str(candidate)
    return value
