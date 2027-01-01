"""Bounded job queue, worker execution, cancellation, and retention cleanup."""

from __future__ import annotations

import copy
import inspect
import json
import logging
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

from fastapi import UploadFile

from .audio import (
    AudioValidationError,
    InvalidAudioError,
    normalize_audio,
    probe_duration,
    save_upload,
    validate_duration,
)
from .config import ServerSettings
from .mock_engine import MockEngine, is_mock_cancellation
from .schemas import (
    FilterProfile,
    JobKind,
    JobResponse,
    JobSettings,
    JobStage,
    JobStatus,
    RegenerateFlashcardsRequest,
)
from .serialization import (
    raw_result_to_public,
    write_anki_csv,
    write_raw_json,
    write_transcript_txt,
)
from .store import JobRecord, JobStore, utc_now_iso

logger = logging.getLogger("lectureio.api.jobs")

_TERMINAL = frozenset(
    {JobStatus.succeeded.value, JobStatus.failed.value, JobStatus.cancelled.value, JobStatus.interrupted.value}
)
_CANCELLATION_CLASS_NAMES = frozenset({"PipelineCancelledError", "MockPipelineCancelledError"})

_STAGE_MAP: dict[str, JobStage] = {
    "transcribing": JobStage.transcribing,
    "chaptering": JobStage.chaptering,
    "summarizing": JobStage.summarizing,
    "generating_flashcards": JobStage.generating_flashcards,
    "normalizing": JobStage.normalizing,
    "exporting": JobStage.exporting,
    "complete": JobStage.complete,
}


class JobTimeoutError(TimeoutError):
    """Raised when a single job exceeds the configured wall-clock timeout."""


def _is_cancellation(exc: BaseException) -> bool:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if type(current).__name__ in _CANCELLATION_CLASS_NAMES or is_mock_cancellation(current):
            return True
        current = current.__cause__ or current.__context__
    return False


def _stage_from_name(name: str | None, fallback: JobStage) -> JobStage:
    if name is None:
        return fallback
    if isinstance(name, JobStage):
        return name
    return _STAGE_MAP.get(str(name).strip().lower(), fallback)


class JobManager:
    """Owns the SQLite store, worker executor, injected/derived engine, and job lifecycle."""

    def __init__(
        self,
        settings: ServerSettings | None = None,
        store: JobStore | None = None,
        engine: Any = None,
    ):
        self.settings = settings or ServerSettings()
        self.store = store or JobStore(self.settings)
        self.engine = engine
        self.mock_mode = bool(self.settings.mock_pipeline)
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, int(self.settings.max_workers)),
            thread_name_prefix="lectureio-job",
        )
        self._events: dict[str, threading.Event] = {}
        self._events_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._started = False
        self._shutdown = False
        self._default_engine: Any = None
        self._default_engine_lock = threading.Lock()
        self._last_cleanup = 0.0

    # -- lifecycle -----------------------------------------------------------
    def start(self) -> None:
        with self._state_lock:
            if self._started:
                return
            self.store.initialize()
            self._shutdown = False
            self._started = True
        self.cleanup_expired()
        self._last_cleanup = time.monotonic()

    def ensure_started(self) -> None:
        if not self._started:
            self.start()

    def shutdown(self, *, grace_sec: float = 0.5) -> None:
        with self._state_lock:
            if self._shutdown:
                return
            self._shutdown = True
        with self._events_lock:
            for event in self._events.values():
                event.set()
            active_ids = set(self._events)
        # Queued jobs will never be picked up after shutdown; mark them interrupted.
        self.store.mark_queued_interrupted(
            "Interrupted: the server shut down before this job finished."
        )
        self._executor.shutdown(wait=False, cancel_futures=True)
        if grace_sec > 0 and active_ids:
            # Wait only briefly; never block indefinitely on model loading/inference.
            time.sleep(min(grace_sec, 0.2))
        with self._events_lock:
            self._events.clear()

    @property
    def models_loaded(self) -> bool:
        if self.mock_mode:
            return False
        engine = self._default_engine
        if engine is None:
            return False
        return any(
            getattr(engine, attr, None) is not None
            for attr in ("_asr", "_embedder", "_summarizer", "_flash")
        )

    # -- engine resolution ---------------------------------------------------
    def _get_default_engine(self) -> Any:
        if self.engine is not None:
            return self.engine
        if self.mock_mode:
            return MockEngine(delay=self.settings.mock_delay)
        with self._default_engine_lock:
            if self._default_engine is None:
                # Lazy import: constructing/importing the API never imports torch or downloads models.
                from lectureio.config import Config
                from lectureio.pipeline import LectureIO

                self._default_engine = LectureIO(
                    Config(max_audio_minutes=self.settings.max_audio_minutes)
                )
            return self._default_engine

    def _config_for(self, settings: JobSettings) -> Any:
        from lectureio.config import Config

        base = Config(max_audio_minutes=self.settings.max_audio_minutes)
        return replace(
            base,
            language=None if settings.language == "auto" else settings.language,
            alpha=settings.alpha,
            cards_per_chapter=settings.cards_per_chapter,
            window=settings.window,
            min_chapter_sentences=settings.min_chapter_sentences,
            min_depth=settings.min_depth,
        )

    def _engine_for_config(self, cfg: Any) -> Any:
        engine = self._get_default_engine()
        if hasattr(engine, "for_config"):
            return engine.for_config(cfg)
        # Fallback for engine implementations without for_config: shallow copy with
        # its own cfg while still sharing lazy model attributes / registry.
        clone = copy.copy(engine)
        clone.cfg = cfg
        return clone

    @staticmethod
    def _call_engine(method: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Pass only the keyword arguments supported by the engine's signature."""
        try:
            params = inspect.signature(method).parameters
        except (TypeError, ValueError):
            return method(*args, **kwargs)
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return method(*args, **kwargs)
        supported = {k: v for k, v in kwargs.items() if k in params}
        return method(*args, **supported)

    # -- submission ----------------------------------------------------------
    async def enqueue_pipeline(self, upload: UploadFile, job_settings: JobSettings) -> JobResponse:
        self.ensure_started()
        self._opportunistic_cleanup()
        job_id = str(uuid.uuid4())
        job_dir = self.store.job_dir(job_id)
        try:
            upload_path, display_name, size = await save_upload(
                upload, job_dir, self.settings.max_upload_bytes
            )
        except AudioValidationError:
            self.store._remove_dir_safe(job_dir, self.store.data_dir.resolve())
            raise

        duration: float | None = None
        if self.mock_mode:
            probed = probe_duration(upload_path)
            if probed is not None:
                duration = probed
        now = utc_now_iso()
        record = JobRecord(
            job_id=job_id,
            status=JobStatus.queued.value,
            stage=JobStage.queued.value,
            progress=0.0,
            message="Queued",
            queue_position=None,
            kind=JobKind.pipeline.value,
            created_at=now,
            updated_at=now,
            settings=job_settings,
            source_filename=display_name,
            source_size_bytes=size,
            source_duration_sec=duration,
            upload_path=str(upload_path),
        )
        self.store.create(record)
        self.store.update_queue_positions()
        self._submit(job_id, "pipeline")
        return self.response_for(job_id)

    def enqueue_regeneration(
        self, parent_id: str, request: RegenerateFlashcardsRequest
    ) -> JobResponse:
        self.ensure_started()
        self._opportunistic_cleanup()
        parent = self.store.get(parent_id)
        if parent is None:
            raise JobNotFoundError(f"Job {parent_id} was not found.")
        if parent.status != JobStatus.succeeded.value or not parent.raw_result_path:
            raise JobConflictError(
                "Regeneration requires a succeeded parent job with a saved result."
            )
        raw_path = Path(parent.raw_result_path)
        if not raw_path.is_file() or not parent.result:
            raise JobConflictError(
                "Regeneration requires cached transcript and chapter artifacts from the parent job."
            )
        source_audio = parent.audio_path or parent.upload_path
        if not source_audio or not Path(source_audio).is_file():
            raise JobConflictError("Cached audio for the parent job is no longer available.")

        updated = parent.settings.model_copy(
            update={
                "cards_per_chapter": (
                    request.cards_per_chapter
                    if request.cards_per_chapter is not None
                    else parent.settings.cards_per_chapter
                )
            }
        )
        profile = (
            request.filter_profile.value if request.filter_profile is not None else FilterProfile.standard.value
        )
        job_id = str(uuid.uuid4())
        job_dir = self.store.job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        now = utc_now_iso()
        record = JobRecord(
            job_id=job_id,
            status=JobStatus.queued.value,
            stage=JobStage.queued.value,
            progress=0.0,
            message="Queued",
            queue_position=None,
            kind=JobKind.flashcards_only.value,
            parent_job_id=parent_id,
            created_at=now,
            updated_at=now,
            settings=updated,
            source_filename=parent.source_filename,
            source_size_bytes=parent.source_size_bytes,
            source_duration_sec=parent.source_duration_sec,
            audio_path=source_audio,
            filter_profile=profile,
        )
        self.store.create(record)
        self.store.update_queue_positions()
        self._submit(job_id, "regenerate")
        return self.response_for(job_id)

    def _submit(self, job_id: str, mode: str) -> None:
        event = threading.Event()
        with self._events_lock:
            self._events[job_id] = event
        future = self._executor.submit(self._run_job, job_id, mode, event)
        future.add_done_callback(lambda _f: self._forget_event(job_id))

    def _forget_event(self, job_id: str) -> None:
        with self._events_lock:
            self._events.pop(job_id, None)

    def cancel(self, job_id: str) -> JobResponse | None:
        self.ensure_started()
        rec = self.store.get(job_id)
        if rec is None:
            return None
        if rec.status in _TERMINAL:
            return rec.to_response()
        now = utc_now_iso()
        with self._events_lock:
            event = self._events.get(job_id)
        if rec.status == JobStatus.queued.value:
            updated = self.store.update(
                job_id,
                status=JobStatus.cancelled.value,
                stage=JobStage.complete.value,
                message="Cancelled before processing started.",
                finished_at=now,
                cancel_requested=1,
                cancel_requested_at=now,
                queue_position=None,
            )
            self.store.update_queue_positions()
            if updated and updated.upload_path:
                Path(updated.upload_path).unlink(missing_ok=True)
            return updated.to_response() if updated else rec.to_response()
        # Running: cooperative cancellation between stages.
        if event is not None:
            event.set()
        updated = self.store.update(
            job_id,
            cancel_requested=1,
            cancel_requested_at=now,
            message="Cancellation requested; stopping between stages.",
        )
        return updated.to_response() if updated else rec.to_response()

    # -- worker --------------------------------------------------------------
    def _run_job(self, job_id: str, mode: str, event: threading.Event) -> None:
        rec = self.store.get(job_id)
        if rec is None or rec.status != JobStatus.queued.value or rec.cancel_requested:
            if rec is not None and rec.status == JobStatus.queued.value and rec.cancel_requested:
                self.store.update(
                    job_id,
                    status=JobStatus.cancelled.value,
                    stage=JobStage.complete.value,
                    message="Cancelled before processing started.",
                    finished_at=utc_now_iso(),
                    queue_position=None,
                )
            return
        started_monotonic = time.monotonic()
        initial_stage = (
            JobStage.normalizing if mode == "pipeline" else JobStage.generating_flashcards
        )
        initial_message = (
            "Preparing and normalizing audio" if mode == "pipeline" else "Regenerating flashcards"
        )
        self.store.update(
            job_id,
            status=JobStatus.running.value,
            stage=initial_stage.value,
            progress=rec.progress,
            message=initial_message,
            started_at=utc_now_iso(),
            queue_position=0,
        )
        self.store.update_queue_positions()

        last_fraction = float(rec.progress)
        last_write = 0.0
        last_stage: JobStage | None = None

        def cancel_cb() -> bool:
            if event.is_set():
                return True
            current = self.store.get(job_id)
            return bool(current and current.cancel_requested)

        def check_timeout() -> None:
            if self.settings.job_timeout_sec is not None:
                if time.monotonic() - started_monotonic > self.settings.job_timeout_sec:
                    raise JobTimeoutError("Job timed out")

        def emit(stage: JobStage | str, fraction: float, message: str, *, force: bool = False) -> None:
            nonlocal last_fraction, last_write, last_stage
            if cancel_cb():
                raise _CancelledByRequest()
            check_timeout()
            stage_enum = _stage_from_name(stage, initial_stage)
            value = min(1.0, max(last_fraction, float(fraction)))
            last_fraction = value
            now = time.monotonic()
            if (
                force
                or stage_enum != last_stage
                or value - last_write >= 0.04
                or now - last_write >= 0.05
            ):
                self.store.update_progress(job_id, stage_enum, value, message)
                last_write = value
                last_stage = stage_enum

        def legacy_progress(fraction: float, message: str = "") -> None:
            f = float(fraction)
            if f < 0.45:
                stage = JobStage.transcribing
            elif f < 0.55:
                stage = JobStage.chaptering
            elif f < 0.75:
                stage = JobStage.summarizing
            else:
                stage = JobStage.generating_flashcards
            emit(stage, f, message or stage.value)

        def stage_progress(stage: str, fraction: float, message: str = "") -> None:
            mapped = _stage_from_name(stage, initial_stage)
            emit(mapped, max(0.0, min(1.0, float(fraction))), message or mapped.value)

        try:
            cfg = self._config_for(rec.settings)
            engine = self._engine_for_config(cfg)
            if mode == "pipeline":
                audio_path, duration = self._prepare_audio(rec, emit, cancel_cb)
                raw = self._call_engine(
                    engine.process,
                    audio_path,
                    progress=legacy_progress,
                    cfg=cfg,
                    cancel=cancel_cb,
                    stage_progress=stage_progress,
                )
            else:
                duration = rec.source_duration_sec
                parent = self.store.get(rec.parent_job_id or "")
                if parent is None or not parent.raw_result_path:
                    raise InvalidAudioError("Parent result is no longer available.")
                raw_parent = json.loads(Path(parent.raw_result_path).read_text(encoding="utf-8"))
                emit(
                    JobStage.generating_flashcards, 0.05,
                    "Regenerating flashcards from saved chapters", force=True,
                )
                raw = self._call_engine(
                    engine.regenerate_cards,
                    raw_parent,
                    cfg=cfg,
                    filter_profile=rec.filter_profile or FilterProfile.standard.value,
                    cancel=cancel_cb,
                    stage_progress=stage_progress,
                )
            if cancel_cb():
                raise _CancelledByRequest()
            check_timeout()
            emit(JobStage.exporting, 0.98, "Saving results", force=True)

            job_dir = self.store.job_dir(job_id)
            raw_path = job_dir / "raw_result.json"
            write_raw_json(raw, raw_path)
            public_result = raw_result_to_public(raw, rec.settings)
            if duration is not None and rec.source_duration_sec is None:
                duration = public_result.duration_sec or duration
            self.store.update(
                job_id,
                status=JobStatus.succeeded.value,
                stage=JobStage.complete.value,
                progress=1.0,
                message="Completed",
                finished_at=utc_now_iso(),
                source_duration_sec=duration,
                raw_result_path=str(raw_path),
                result=public_result.model_dump(),
                queue_position=None,
            )
        except _CancelledByRequest:
            self._finish_cancelled(job_id, "Cancelled.")
        except BaseException as exc:
            if _is_cancellation(exc):
                self._finish_cancelled(job_id, "Cancelled.")
                return
            self._finish_failed(job_id, exc)
        finally:
            self.store.update_queue_positions()

    def _prepare_audio(
        self,
        rec: JobRecord,
        emit: Callable[..., None],
        cancel_cb: Callable[[], bool],
    ) -> tuple[Path, float]:
        job_dir = self.store.job_dir(rec.job_id)
        upload_path = Path(rec.upload_path) if rec.upload_path else None
        if upload_path is None or not upload_path.is_file():
            raise InvalidAudioError("Uploaded audio is no longer available.")
        emit(JobStage.normalizing, 0.02, "Normalizing audio", force=True)
        if self.mock_mode:
            audio_path = upload_path
            probed = probe_duration(audio_path)
            if probed is not None:
                duration = validate_duration(probed, self.settings.max_audio_minutes, strict=False)
            else:
                # Preview mode tolerates synthetic uploads whose duration cannot be probed.
                duration = 120.0
        else:
            audio_path = job_dir / "normalized.wav"
            normalize_audio(
                upload_path,
                audio_path,
                timeout_sec=self.settings.ffmpeg_timeout_sec,
            )
            if cancel_cb():
                raise _CancelledByRequest()
            duration = validate_duration(
                probe_duration(audio_path), self.settings.max_audio_minutes, strict=True
            )
        self.store.update(
            rec.job_id,
            audio_path=str(audio_path),
            source_duration_sec=duration,
        )
        emit(JobStage.normalizing, 0.10, "Audio ready", force=True)
        return audio_path, duration

    def _cleanup_partials(self, job_id: str) -> None:
        try:
            job_dir = self.store.job_dir(job_id)
        except ValueError:
            return
        for pattern in ("*.tmp", "normalized.wav"):
            for path in job_dir.glob(pattern):
                if path.is_file():
                    path.unlink(missing_ok=True)

    def _finish_cancelled(self, job_id: str, message: str) -> None:
        self._cleanup_partials(job_id)
        self.store.update(
            job_id,
            status=JobStatus.cancelled.value,
            stage=JobStage.complete.value,
            message=message,
            finished_at=utc_now_iso(),
            queue_position=None,
        )

    def _finish_failed(self, job_id: str, exc: BaseException) -> None:
        code, message = self._classify_error(exc)
        if code == "pipeline_error":
            logger.exception("Job %s failed unexpectedly", job_id)
        else:
            logger.info("Job %s failed (%s): %s", job_id, code, message)
        self.store.update(
            job_id,
            status=JobStatus.failed.value,
            message=f"Failed: {message}",
            error={"code": code, "message": message, "details": None},
            finished_at=utc_now_iso(),
            queue_position=None,
        )

    def _classify_error(self, exc: BaseException) -> tuple[str, str]:
        if isinstance(exc, AudioValidationError):
            return "invalid_audio", self._scrub(str(exc))
        if isinstance(exc, JobTimeoutError):
            return "pipeline_error", "Processing timed out; please try a shorter recording."
        if isinstance(exc, ValueError):
            message = self._scrub(str(exc)) or "Invalid audio or job settings."
            code = "no_speech" if "no speech" in message.lower() else "invalid_audio"
            return code, message[:400]
        return "pipeline_error", "An unexpected error occurred while processing this job. Please try again."

    def _scrub(self, message: str) -> str:
        text = str(message or "")
        for secret in (str(self.store.data_dir), "Traceback (most recent call last)"):
            if secret:
                text = text.replace(secret, "<job-storage>")
        return text.strip()

    # -- queries and downloads ----------------------------------------------
    def response_for(self, job_id: str) -> JobResponse | None:
        rec = self.store.get(job_id)
        return rec.to_response() if rec else None

    def list_jobs(self, limit: int = 20) -> list[JobRecord]:
        return self.store.list(limit)

    def audio_path_for(self, rec: JobRecord) -> Path | None:
        if not rec.audio_path:
            return None
        path = Path(rec.audio_path)
        try:
            resolved = path.resolve()
            resolved.relative_to(self.store.data_dir.resolve())
        except (ValueError, OSError):
            return None
        return resolved if resolved.is_file() else None

    def raw_result_for(self, rec: JobRecord) -> dict[str, Any] | None:
        if not rec.raw_result_path:
            return None
        path = Path(rec.raw_result_path)
        try:
            resolved = path.resolve()
            resolved.relative_to(self.store.data_dir.resolve())
        except (ValueError, OSError):
            return None
        if not resolved.is_file():
            return None
        try:
            return json.loads(resolved.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None

    def anki_csv_path_for(self, rec: JobRecord) -> Path | None:
        raw = self.raw_result_for(rec)
        if raw is None:
            return None
        path = self.store.job_dir(rec.job_id) / "anki.csv"
        write_anki_csv(raw.get("chapters") or [], path)
        return path

    def transcript_path_for(self, rec: JobRecord) -> Path | None:
        raw = self.raw_result_for(rec)
        if raw is None:
            return None
        path = self.store.job_dir(rec.job_id) / "transcript.txt"
        write_transcript_txt(raw.get("sentences") or [], path)
        return path

    # -- retention -----------------------------------------------------------
    def _active_ids(self) -> set[str]:
        with self._events_lock:
            active = set(self._events)
        with self.store._connect() as conn:
            rows = conn.execute(
                "SELECT job_id FROM jobs WHERE status IN ('queued', 'running')"
            ).fetchall()
        active.update(r["job_id"] for r in rows)
        return active

    def cleanup_expired(self) -> int:
        self.ensure_started()
        return self.store.cleanup_old_jobs(
            self.settings.retention_hours, active_ids=self._active_ids()
        )

    def _opportunistic_cleanup(self) -> None:
        if self.settings.retention_hours < 0:
            return
        if time.monotonic() - self._last_cleanup >= 60.0:
            try:
                self.cleanup_expired()
            finally:
                self._last_cleanup = time.monotonic()

    def wait_for_job(self, job_id: str, timeout: float = 10.0) -> JobRecord | None:
        """Polling helper for tests and startup scripts."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rec = self.store.get(job_id)
            if rec is None or rec.status in _TERMINAL:
                return rec
            time.sleep(0.02)
        return self.store.get(job_id)


class JobNotFoundError(Exception):
    """Raised when a requested job does not exist (HTTP 404)."""


class JobConflictError(Exception):
    """Raised when an operation requires a succeeded job with saved artifacts (HTTP 409)."""


class _CancelledByRequest(Exception):
    """Internal signal emitted by the manager's own cancel checks."""
