"""Server-side settings for the LectureIO FastAPI backend."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("lectureio.api.config")

REPO_ROOT = Path(__file__).resolve().parents[2]
VERSION = "0.1.0"

_TRUTHY = {"1", "true", "yes", "on"}


def default_data_dir() -> Path:
    return REPO_ROOT / "outputs" / "jobs"


def default_frontend_dist() -> Path:
    return REPO_ROOT / "frontend" / "dist"


def _env_path(key: str, default: Path) -> Path:
    raw = os.environ.get(key)
    if raw is None or not raw.strip():
        return default
    path = Path(raw.strip()).expanduser()
    return path if path.is_absolute() else (REPO_ROOT / path)


def _env_float(key: str, default: float, *, minimum: float = 0.0) -> float:
    raw = os.environ.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        logger.warning("Invalid %s=%r; using default %s", key, raw, default)
        return default
    if value < minimum:
        logger.warning("%s must be >= %s; using default %s", key, minimum, default)
        return default
    return value


def _env_int(key: str, default: int, *, minimum: int = 1) -> int:
    raw = os.environ.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        logger.warning("Invalid %s=%r; using default %s", key, raw, default)
        return default
    if value < minimum:
        logger.warning("%s must be >= %s; using default %s", key, minimum, default)
        return default
    return value


@dataclass(frozen=True)
class ServerSettings:
    """Configuration read from environment (or injected directly in tests)."""

    mock_pipeline: bool = False
    data_dir: Path = field(default_factory=default_data_dir)
    max_upload_mb: float = 200.0
    max_audio_minutes: float = 20.0
    max_workers: int = 1
    retention_hours: float = 168.0
    job_timeout_sec: float | None = 7200.0
    frontend_dist: Path = field(default_factory=default_frontend_dist)
    cors_origins: tuple[str, ...] = ()
    # Per-stage simulated delay in mock mode; 5 stages -> ~0.75 s by default.
    mock_delay: float = 0.15
    ffmpeg_timeout_sec: float = 900.0

    @classmethod
    def from_env(cls) -> "ServerSettings":
        mock_raw = os.environ.get("LECTUREIO_MOCK_PIPELINE", "0").strip().lower()
        timeout_raw = os.environ.get("LECTUREIO_JOB_TIMEOUT", "").strip()
        timeout: float | None = 7200.0
        if timeout_raw:
            try:
                parsed = float(timeout_raw)
                timeout = parsed if parsed > 0 else None
            except ValueError:
                logger.warning("Invalid LECTUREIO_JOB_TIMEOUT=%r; using default", timeout_raw)
        origins = tuple(
            origin.strip()
            for origin in os.environ.get("LECTUREIO_CORS_ORIGINS", "").split(",")
            if origin.strip()
        )
        return cls(
            mock_pipeline=mock_raw in _TRUTHY,
            data_dir=_env_path("LECTUREIO_DATA_DIR", default_data_dir()),
            max_upload_mb=_env_float("LECTUREIO_MAX_UPLOAD_MB", 200.0, minimum=0.1),
            max_audio_minutes=_env_float("LECTUREIO_MAX_AUDIO_MINUTES", 20.0, minimum=0.01),
            max_workers=_env_int("LECTUREIO_MAX_WORKERS", 1),
            retention_hours=_env_float("LECTUREIO_RETENTION_HOURS", 168.0),
            job_timeout_sec=timeout,
            frontend_dist=_env_path("LECTUREIO_FRONTEND_DIST", default_frontend_dist()),
            cors_origins=origins,
            mock_delay=_env_float("LECTUREIO_MOCK_DELAY", 0.15),
        )

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)
