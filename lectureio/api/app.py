"""FastAPI application factory and HTTP routes (docs/API_CONTRACT.md)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError

from .audio import AudioValidationError, media_type_for
from .config import VERSION, ServerSettings
from .jobs import JobConflictError, JobManager, JobNotFoundError
from .schemas import (
    CreateJobForm,
    HealthResponse,
    JobListResponse,
    JobResponse,
    ReadyResponse,
    RegenerateFlashcardsRequest,
    UploadLanguage,
)
from .store import JobStore

logger = logging.getLogger("lectureio.api.app")


def _resolve_manager(
    engine: object | None,
    server_settings: ServerSettings | None,
    job_manager: JobManager | None,
) -> tuple[ServerSettings, JobManager]:
    if job_manager is not None:
        settings = server_settings or job_manager.settings
        return settings, job_manager
    settings = server_settings or ServerSettings.from_env()
    store = JobStore(settings)
    return settings, JobManager(settings=settings, store=store, engine=engine)


def create_app(
    engine: object | None = None,
    server_settings: ServerSettings | None = None,
    job_manager: JobManager | None = None,
) -> FastAPI:
    """Create a configured app; all dependencies are injectable for tests."""
    settings, manager = _resolve_manager(engine, server_settings, job_manager)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        manager.start()
        try:
            yield
        finally:
            manager.shutdown()

    app = FastAPI(
        title="LectureIO API",
        version=VERSION,
        description="Transcription, chaptering, summaries, and grounded flashcards.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.job_manager = manager

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )

    @app.exception_handler(JobNotFoundError)
    async def _job_not_found(_request, exc: JobNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(JobConflictError)
    async def _job_conflict(_request, exc: JobConflictError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(AudioValidationError)
    async def _audio_validation(_request, exc: AudioValidationError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    # -- health & readiness ---------------------------------------------------
    @app.get("/api/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", version=VERSION, mock_mode=settings.mock_pipeline)

    @app.get("/api/ready", response_model=ReadyResponse)
    async def ready() -> ReadyResponse:
        return ReadyResponse(
            ready=True,
            models_loaded=manager.models_loaded,
            mock_mode=settings.mock_pipeline,
            detail=(
                "Mock pipeline active; no model weights are loaded."
                if settings.mock_pipeline
                else "Models load lazily when a job starts."
            ),
        )

    # -- jobs -----------------------------------------------------------------
    @app.post("/api/jobs", response_model=JobResponse, status_code=202)
    async def create_job(
        file: UploadFile = File(...),
        language: UploadLanguage = Form(UploadLanguage.english),
        alpha: float = Form(0.5, ge=0.0, le=1.5),
        cards_per_chapter: int = Form(3, ge=1, le=6),
        window: int = Form(6, ge=3, le=20),
        min_chapter_sentences: int = Form(8, ge=2, le=60),
        min_depth: float = Form(0.05, ge=0.0, le=1.0),
    ) -> JobResponse:
        try:
            form = CreateJobForm(
                language=language,
                alpha=alpha,
                cards_per_chapter=cards_per_chapter,
                window=window,
                min_chapter_sentences=min_chapter_sentences,
                min_depth=min_depth,
            )
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from None
        return await manager.enqueue_pipeline(file, form.to_settings())

    @app.get("/api/jobs", response_model=JobListResponse)
    async def list_jobs(limit: int = Query(20, ge=1, le=100)) -> JobListResponse:
        manager.ensure_started()
        jobs = [rec.to_summary() for rec in manager.list_jobs(limit)]
        return JobListResponse(jobs=jobs)

    def _require_job(job_id: str):
        manager.ensure_started()
        rec = manager.store.get(job_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Job {job_id} was not found.")
        return rec

    @app.get("/api/jobs/{job_id}", response_model=JobResponse)
    async def get_job(job_id: str) -> JobResponse:
        return _require_job(job_id).to_response()

    @app.post("/api/jobs/{job_id}/cancel", response_model=JobResponse)
    async def cancel_job(job_id: str) -> JobResponse:
        response = manager.cancel(job_id)
        if response is None:
            raise HTTPException(status_code=404, detail=f"Job {job_id} was not found.")
        return response

    @app.post(
        "/api/jobs/{job_id}/flashcards/regenerate",
        response_model=JobResponse,
        status_code=202,
    )
    async def regenerate_flashcards(
        job_id: str, body: RegenerateFlashcardsRequest | None = None
    ) -> JobResponse:
        _require_job(job_id)
        return manager.enqueue_regeneration(job_id, body or RegenerateFlashcardsRequest())

    # -- downloads ------------------------------------------------------------
    def _require_ready(job_id: str):
        rec = _require_job(job_id)
        if rec.result is None or manager.raw_result_for(rec) is None:
            raise HTTPException(status_code=409, detail="Result is not ready yet.")
        return rec

    @app.get("/api/jobs/{job_id}/audio")
    async def get_audio(job_id: str) -> FileResponse:
        rec = _require_job(job_id)
        path = manager.audio_path_for(rec)
        if path is None:
            raise HTTPException(status_code=409, detail="Audio is not available yet.")
        return FileResponse(
            path,
            media_type=media_type_for(path),
            filename=f"lectureio-audio{path.suffix}",
        )

    @app.get("/api/jobs/{job_id}/export/anki.csv")
    async def export_anki(job_id: str) -> FileResponse:
        rec = _require_ready(job_id)
        path = manager.anki_csv_path_for(rec)
        if path is None:
            raise HTTPException(status_code=409, detail="Result is not ready yet.")
        return FileResponse(
            path,
            media_type="text/csv; charset=utf-8",
            filename="lectureio-anki.csv",
        )

    @app.get("/api/jobs/{job_id}/export/result.json")
    async def export_result(job_id: str) -> FileResponse:
        rec = _require_ready(job_id)
        path = Path(rec.raw_result_path)
        return FileResponse(
            path,
            media_type="application/json",
            filename="lectureio-result.json",
        )

    @app.get("/api/jobs/{job_id}/export/transcript.txt")
    async def export_transcript(job_id: str) -> FileResponse:
        rec = _require_ready(job_id)
        path = manager.transcript_path_for(rec)
        if path is None:
            raise HTTPException(status_code=409, detail="Result is not ready yet.")
        return FileResponse(
            path,
            media_type="text/plain; charset=utf-8",
            filename="lectureio-transcript.txt",
        )

    # Unknown /api/* paths must always be JSON 404, never the SPA index.html.
    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        include_in_schema=False,
    )
    async def api_not_found(rest: str):
        return JSONResponse(status_code=404, content={"detail": "Not found"})

    # -- frontend SPA ---------------------------------------------------------
    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        dist = Path(settings.frontend_dist).expanduser().resolve()
        if dist.is_dir():
            if full_path:
                candidate = (dist / full_path).resolve()
                try:
                    candidate.relative_to(dist)
                except ValueError:
                    raise HTTPException(status_code=404, detail="Not found") from None
                if candidate.is_file():
                    return FileResponse(candidate)
            index = dist / "index.html"
            if index.is_file():
                return FileResponse(index)
        return JSONResponse(
            status_code=404,
            content={"detail": "LectureIO API is running; frontend build is not available."},
        )

    return app


app = create_app()
