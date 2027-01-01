"""Pydantic v2 models mirroring docs/API_CONTRACT.md."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .config import VERSION


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"
    interrupted = "interrupted"


class JobStage(str, Enum):
    queued = "queued"
    normalizing = "normalizing"
    transcribing = "transcribing"
    chaptering = "chaptering"
    summarizing = "summarizing"
    generating_flashcards = "generating_flashcards"
    exporting = "exporting"
    complete = "complete"


class JobKind(str, Enum):
    pipeline = "pipeline"
    flashcards_only = "flashcards_only"


class FilterProfile(str, Enum):
    standard = "standard"
    relaxed = "relaxed"


class UploadLanguage(str, Enum):
    english = "english"
    auto = "auto"


class JobSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    language: str = "english"
    alpha: float = Field(default=0.5, ge=0.0, le=1.5)
    cards_per_chapter: int = Field(default=3, ge=1, le=6)
    window: int = Field(default=6, ge=3, le=20)
    min_chapter_sentences: int = Field(default=8, ge=2, le=60)
    min_depth: float = Field(default=0.05, ge=0.0, le=1.0)


class RegenerateFlashcardsRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    cards_per_chapter: int | None = Field(default=None, ge=1, le=6)
    filter_profile: FilterProfile | None = None


class Sentence(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str
    start: float = 0.0
    end: float = 0.0


class Flashcard(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    chapter_id: int
    question: str
    answer: str
    context: str = ""
    support: float = 0.0
    filter_profile: str = "standard"


class CardDiagnostics(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidates: int = 0
    kept: int = 0
    rejected: dict[str, int] = Field(default_factory=dict)
    filter_profile: str = "standard"
    attempts: int = 1


class ChapterResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    start: float = 0.0
    end: float = 0.0
    text: str = ""
    summary: str = ""
    cards: list[Flashcard] = Field(default_factory=list)
    card_diagnostics: CardDiagnostics | None = None


class JobResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    duration_sec: float = 0.0
    transcript: list[Sentence] = Field(default_factory=list)
    chapters: list[ChapterResult] = Field(default_factory=list)
    models: dict[str, str] = Field(default_factory=dict)
    timings: dict[str, float] = Field(default_factory=dict)
    settings: JobSettings = Field(default_factory=JobSettings)
    total_cards: int = 0


class JobError(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str
    message: str
    details: Any | None = None


class JobSource(BaseModel):
    model_config = ConfigDict(extra="ignore")

    filename: str = ""
    size_bytes: int = 0
    duration_sec: float | None = None


class JobSummary(BaseModel):
    """All public JobResponse fields except ``result``."""

    model_config = ConfigDict(extra="ignore")

    job_id: str
    status: JobStatus
    stage: JobStage
    progress: float = 0.0
    message: str = ""
    queue_position: int | None = None
    kind: JobKind = JobKind.pipeline
    parent_job_id: str | None = None
    created_at: str
    updated_at: str
    started_at: str | None = None
    finished_at: str | None = None
    settings: JobSettings = Field(default_factory=JobSettings)
    source: JobSource = Field(default_factory=JobSource)
    error: JobError | None = None


class JobResponse(JobSummary):
    result: JobResult | None = None


class JobListResponse(BaseModel):
    jobs: list[JobSummary] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = VERSION
    mock_mode: bool = False


class ReadyResponse(BaseModel):
    ready: bool = True
    models_loaded: bool = False
    mock_mode: bool = False
    detail: str = "Models load lazily when a job starts."


class CreateJobForm(BaseModel):
    """Validated multipart form values for ``POST /api/jobs``."""

    language: UploadLanguage = UploadLanguage.english
    alpha: float = Field(default=0.5, ge=0.0, le=1.5)
    cards_per_chapter: int = Field(default=3, ge=1, le=6)
    window: int = Field(default=6, ge=3, le=20)
    min_chapter_sentences: int = Field(default=8, ge=2, le=60)
    min_depth: float = Field(default=0.05, ge=0.0, le=1.0)

    def to_settings(self) -> JobSettings:
        return JobSettings(
            language=self.language.value,
            alpha=self.alpha,
            cards_per_chapter=self.cards_per_chapter,
            window=self.window,
            min_chapter_sentences=self.min_chapter_sentences,
            min_depth=self.min_depth,
        )
