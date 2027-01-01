"""SQLite persistence and UUID-scoped artifact paths for API jobs."""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from .config import ServerSettings
from .schemas import (
    JobError,
    JobKind,
    JobResponse,
    JobResult,
    JobSettings,
    JobSource,
    JobStage,
    JobStatus,
    JobSummary,
)

logger = logging.getLogger("lectureio.api.store")

_ACTIVE_STATUSES = (JobStatus.queued.value, JobStatus.running.value)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0.0,
    message TEXT NOT NULL DEFAULT '',
    queue_position INTEGER,
    kind TEXT NOT NULL,
    parent_job_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    settings_json TEXT NOT NULL,
    source_filename TEXT NOT NULL DEFAULT '',
    source_size_bytes INTEGER NOT NULL DEFAULT 0,
    source_duration_sec REAL,
    error_json TEXT,
    result_json TEXT,
    audio_path TEXT,
    upload_path TEXT,
    raw_result_path TEXT,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    cancel_requested_at TEXT,
    filter_profile TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
"""

_COLUMNS = (
    "job_id", "status", "stage", "progress", "message", "queue_position",
    "kind", "parent_job_id", "created_at", "updated_at", "started_at",
    "finished_at", "settings_json", "source_filename", "source_size_bytes",
    "source_duration_sec", "error_json", "result_json", "audio_path",
    "upload_path", "raw_result_path", "cancel_requested",
    "cancel_requested_at", "filter_profile",
)
_UPDATABLE = frozenset(_COLUMNS) - {"job_id", "created_at"}


def utc_now_iso() -> str:
    """ISO-8601 UTC timestamp with second precision (lexicographically sortable)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(value: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _json_dumps(value: Any) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False)


def _json_loads(value: str | None) -> Any:
    if value is None or value == "":
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def _enum_value(value: Any) -> str:
    return value.value if isinstance(value, Enum) else str(value)


def is_valid_job_id(job_id: str) -> bool:
    try:
        uuid.UUID(str(job_id))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


@dataclass
class JobRecord:
    job_id: str
    status: str
    stage: str
    created_at: str
    updated_at: str
    progress: float = 0.0
    message: str = ""
    queue_position: int | None = None
    kind: str = JobKind.pipeline.value
    parent_job_id: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    settings: JobSettings = field(default_factory=JobSettings)
    source_filename: str = ""
    source_size_bytes: int = 0
    source_duration_sec: float | None = None
    error: JobError | None = None
    result: JobResult | None = None
    audio_path: str | None = None
    upload_path: str | None = None
    raw_result_path: str | None = None
    cancel_requested: int = 0
    cancel_requested_at: str | None = None
    filter_profile: str | None = None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "JobRecord":
        data = dict(row)
        settings_data = _json_loads(data.pop("settings_json", None)) or {}
        error_data = _json_loads(data.pop("error_json", None))
        result_data = _json_loads(data.pop("result_json", None))
        return cls(
            **data,
            settings=JobSettings.model_validate(settings_data),
            error=JobError.model_validate(error_data) if error_data else None,
            result=JobResult.model_validate(result_data) if result_data else None,
        )

    def to_summary(self) -> JobSummary:
        return JobSummary(
            job_id=self.job_id,
            status=JobStatus(self.status),
            stage=JobStage(self.stage),
            progress=float(self.progress),
            message=self.message,
            queue_position=self.queue_position,
            kind=JobKind(self.kind),
            parent_job_id=self.parent_job_id,
            created_at=self.created_at,
            updated_at=self.updated_at,
            started_at=self.started_at,
            finished_at=self.finished_at,
            settings=self.settings.model_copy(deep=True),
            source=JobSource(
                filename=self.source_filename,
                size_bytes=int(self.source_size_bytes),
                duration_sec=self.source_duration_sec,
            ),
            error=self.error.model_copy(deep=True) if self.error else None,
        )

    def to_response(self) -> JobResponse:
        return JobResponse(
            **self.to_summary().model_dump(),
            result=self.result.model_copy(deep=True) if self.result else None,
        )


class JobStore:
    """Short-lived SQLite connections guarded by an in-process write lock."""

    def __init__(self, settings: ServerSettings):
        self.settings = settings
        self.data_dir = Path(settings.data_dir).expanduser()
        self.db_path = self.data_dir / "jobs.sqlite3"
        self._write_lock = threading.RLock()
        self._initialized = False

    @property
    def initialized(self) -> bool:
        return self._initialized

    def job_dir(self, job_id: str) -> Path:
        if not is_valid_job_id(job_id):
            raise ValueError("Invalid job id")
        path = (self.data_dir / job_id).resolve()
        if path.parent != self.data_dir.resolve():
            raise ValueError("Job path escapes data directory")
        return path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def initialize(self) -> None:
        with self._write_lock:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(_SCHEMA)
            self.recover_interrupted()
            self._initialized = True

    def recover_interrupted(self, now: str | None = None) -> int:
        """Mark queued/running jobs from a prior process as interrupted."""
        timestamp = now or utc_now_iso()
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE jobs
                   SET status = 'interrupted',
                       message = 'Interrupted: the server restarted before this job finished.',
                       finished_at = ?,
                       updated_at = ?,
                       queue_position = NULL
                 WHERE status IN ('queued', 'running')
                """,
                (timestamp, timestamp),
            )
            return cur.rowcount

    def mark_queued_interrupted(self, message: str, now: str | None = None) -> int:
        timestamp = now or utc_now_iso()
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE jobs
                   SET status = 'interrupted',
                       message = ?,
                       finished_at = ?,
                       updated_at = ?,
                       queue_position = NULL
                 WHERE status = 'queued'
                """,
                (message, timestamp, timestamp),
            )
            return cur.rowcount

    def create(self, record: JobRecord) -> JobRecord:
        values = {
            "job_id": record.job_id,
            "status": _enum_value(record.status),
            "stage": _enum_value(record.stage),
            "progress": float(record.progress),
            "message": record.message,
            "queue_position": record.queue_position,
            "kind": _enum_value(record.kind),
            "parent_job_id": record.parent_job_id,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "started_at": record.started_at,
            "finished_at": record.finished_at,
            "settings_json": json.dumps(record.settings.model_dump(), ensure_ascii=False),
            "source_filename": record.source_filename,
            "source_size_bytes": int(record.source_size_bytes),
            "source_duration_sec": record.source_duration_sec,
            "error_json": _json_dumps(record.error.model_dump() if record.error else None),
            "result_json": _json_dumps(record.result.model_dump() if record.result else None),
            "audio_path": record.audio_path,
            "upload_path": record.upload_path,
            "raw_result_path": record.raw_result_path,
            "cancel_requested": int(bool(record.cancel_requested)),
            "cancel_requested_at": record.cancel_requested_at,
            "filter_profile": record.filter_profile,
        }
        cols = ", ".join(values)
        placeholders = ", ".join("?" for _ in values)
        with self._write_lock, self._connect() as conn:
            conn.execute(f"INSERT INTO jobs ({cols}) VALUES ({placeholders})", tuple(values.values()))
        return record

    def get(self, job_id: str) -> JobRecord | None:
        if not is_valid_job_id(job_id):
            return None
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return JobRecord.from_row(row) if row else None

    def list(self, limit: int = 20) -> list[JobRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [JobRecord.from_row(row) for row in rows]

    def update(self, job_id: str, **fields: Any) -> JobRecord | None:
        if not fields:
            return self.get(job_id)
        aliases = {"settings": "settings_json", "error": "error_json", "result": "result_json"}
        normalized = {aliases.get(key, key): value for key, value in fields.items()}
        for key in normalized:
            if key not in _UPDATABLE:
                raise ValueError(f"Unknown job column: {key}")
        values: dict[str, Any] = {}
        for key, value in normalized.items():
            if key in ("settings_json", "error_json", "result_json"):
                values[key] = _json_dumps(value)
            elif key in ("status", "stage", "kind"):
                values[key] = _enum_value(value)
            elif key == "cancel_requested":
                values[key] = int(bool(value))
            else:
                values[key] = value
        values["updated_at"] = utc_now_iso()
        assignments = ", ".join(f"{key} = ?" for key in values)
        with self._write_lock, self._connect() as conn:
            conn.execute(
                f"UPDATE jobs SET {assignments} WHERE job_id = ?",
                (*values.values(), job_id),
            )
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return JobRecord.from_row(row) if row else None

    def update_progress(
        self, job_id: str, stage: JobStage | str, progress: float, message: str
    ) -> JobRecord | None:
        """Persist a monotonic progress value (never decreases)."""
        fraction = min(1.0, max(0.0, float(progress)))
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT progress FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            fraction = max(float(row["progress"]), fraction)
            conn.execute(
                "UPDATE jobs SET stage = ?, progress = ?, message = ?, updated_at = ? WHERE job_id = ?",
                (_enum_value(stage), fraction, message, utc_now_iso(), job_id),
            )
            updated = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return JobRecord.from_row(updated) if updated else None

    def update_queue_positions(self) -> None:
        timestamp = utc_now_iso()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET queue_position = NULL, updated_at = ? WHERE status NOT IN ('queued', 'running')",
                (timestamp,),
            )
            running = conn.execute(
                "SELECT job_id FROM jobs WHERE status = 'running' ORDER BY started_at ASC, rowid ASC"
            ).fetchall()
            queued = conn.execute(
                "SELECT job_id FROM jobs WHERE status = 'queued' ORDER BY created_at ASC, rowid ASC"
            ).fetchall()
            for row in running:
                conn.execute(
                    "UPDATE jobs SET queue_position = 0, updated_at = ? WHERE job_id = ?",
                    (timestamp, row["job_id"]),
                )
            for index, row in enumerate(queued):
                conn.execute(
                    "UPDATE jobs SET queue_position = ?, updated_at = ? WHERE job_id = ?",
                    (index, timestamp, row["job_id"]),
                )

    def cleanup_old_jobs(
        self, retention_hours: float, active_ids: set[str] | None = None
    ) -> int:
        """Delete expired inactive job rows and their directories inside data_dir."""
        if retention_hours < 0:
            return 0
        active = set(active_ids or ())
        cutoff = datetime.now(timezone.utc) - timedelta(hours=retention_hours)
        root = self.data_dir.resolve()
        removed = 0
        with self._write_lock:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT job_id, created_at FROM jobs WHERE status NOT IN ('queued', 'running')"
                ).fetchall()
            expired: list[str] = []
            for row in rows:
                job_id = row["job_id"]
                if job_id in active or not is_valid_job_id(job_id):
                    continue
                created = parse_iso_utc(row["created_at"])
                if created is None or created >= cutoff:
                    continue
                expired.append(job_id)
            if expired:
                with self._connect() as conn:
                    conn.executemany(
                        "DELETE FROM jobs WHERE job_id = ? AND status NOT IN ('queued', 'running')",
                        [(job_id,) for job_id in expired],
                    )
                for job_id in expired:
                    self._remove_job_dir(job_id, root)
                    removed += 1
            # Also sweep orphaned UUID directories that are no longer referenced.
            with self._connect() as conn:
                known = {r["job_id"] for r in conn.execute("SELECT job_id FROM jobs").fetchall()}
            if root.is_dir():
                for entry in root.iterdir():
                    if (
                        not entry.is_dir()
                        or not is_valid_job_id(entry.name)
                        or entry.name in known
                        or entry.name in active
                    ):
                        continue
                    mtime = datetime.fromtimestamp(entry.stat().st_mtime, tz=timezone.utc)
                    if mtime < cutoff:
                        self._remove_dir_safe(entry, root)
                        removed += 1
        return removed

    @staticmethod
    def _remove_job_dir(job_id: str, root: Path) -> None:
        path = (root / job_id).resolve()
        if path.parent == root:
            JobStore._remove_dir_safe(path, root)

    @staticmethod
    def _remove_dir_safe(path: Path, root: Path) -> None:
        try:
            resolved = path.resolve()
            resolved.relative_to(root.resolve())
            if resolved != root.resolve() and resolved.is_dir():
                shutil.rmtree(resolved, ignore_errors=True)
        except (ValueError, OSError):
            logger.warning("Refusing to remove unsafe path %s", path)
