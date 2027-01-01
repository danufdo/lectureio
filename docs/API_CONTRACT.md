# LectureIO API Contract (Wave 1)

This document freezes the API/job contract used by parallel backend and frontend work.
All JSON timestamps are ISO-8601 UTC strings. `progress` is always between `0` and `1`.

## Conventions

- API base path: `/api`.
- Development frontend proxies `/api` to `http://127.0.0.1:8000`.
- Production FastAPI serves `frontend/dist` when it exists. Non-API SPA routes fall back to `index.html`, while missing API routes return JSON 404 responses.
- `POST /api/jobs` uses `multipart/form-data` with a required file field named `file` and these optional form fields:
  - `language`: `"english"` (default) or `"auto"`
  - `alpha`: float, `0..1.5`, default `0.5`
  - `cards_per_chapter`: integer, `1..6`, default `3`
  - `window`: integer, `3..20`, default `6`
  - `min_chapter_sentences`: integer, `2..60`, default `8`
  - `min_depth`: float, `0..1`, default `0.05`
- Default limits: 200 MB upload, 20 minutes normalized audio, one heavy inference job at a time. All are configurable through backend environment settings.
- Supported upload extensions: `.wav`, `.mp3`, `.m4a`, `.mp4`, `.webm`, `.ogg`, `.opus`, `.flac`, `.aac`.
- Uploads are normalized with `ffmpeg` to 16 kHz mono PCM WAV. Duration and file type are validated server-side. Job paths use server-generated UUIDs only.
- HTTP errors use FastAPI's `{"detail": ...}` shape (`detail` may be a string or structured object). Job execution errors are stored in `JobResponse.error`.

## Enums and statuses

`JobStatus`: `"queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted"`

`JobStage`: `"queued" | "normalizing" | "transcribing" | "chaptering" | "summarizing" | "generating_flashcards" | "exporting" | "complete"`

`JobKind`: `"pipeline" | "flashcards_only"`

## Settings

`JobSettings` JSON object:

```json
{
  "language": "english",
  "alpha": 0.5,
  "cards_per_chapter": 3,
  "window": 6,
  "min_chapter_sentences": 8,
  "min_depth": 0.05
}
```

`RegenerateFlashcardsRequest` JSON body (`POST .../flashcards/regenerate`):

```json
{
  "cards_per_chapter": 4,
  "filter_profile": "standard"
}
```

- Both fields are optional.
- `cards_per_chapter`: integer `1..6`; defaults to the parent job's setting.
- `filter_profile`: `"standard" | "relaxed"`; `"standard"` uses normal filtering with the core's bounded zero-card retry, `"relaxed"` starts with wider format windows but keeps grounding checks.
- Regeneration creates a new `flashcards_only` child job with `parent_job_id` set and reuses saved chapters/sentences without ASR. The parent result is not mutated.

## Result objects

`Sentence`:

```json
{"text": "Sentence text.", "start": 0.0, "end": 3.2}
```

`Flashcard`:

```json
{
  "id": "1-1",
  "chapter_id": 1,
  "question": "What is linear independence?",
  "answer": "A set is linearly independent when no vector is a combination of the others.",
  "context": "Source passage used for generation...",
  "support": 0.91,
  "filter_profile": "standard"
}
```

`CardDiagnostics` (optional on a chapter):

```json
{
  "candidates": 12,
  "kept": 3,
  "rejected": {"low_support": 4, "duplicate": 5},
  "filter_profile": "standard",
  "attempts": 1
}
```

`ChapterResult`:

```json
{
  "id": 1,
  "start": 0.0,
  "end": 92.4,
  "text": "Full chapter transcript text...",
  "summary": "Chapter summary...",
  "cards": [],
  "card_diagnostics": null
}
```

`JobResult`:

```json
{
  "duration_sec": 600.0,
  "transcript": [],
  "chapters": [],
  "models": {
    "asr": "openai/whisper-small",
    "embedder": "sentence-transformers/all-MiniLM-L6-v2",
    "summarizer": "sshleifer/distilbart-cnn-12-6",
    "flashcards": "google/flan-t5-base"
  },
  "timings": {},
  "settings": {
    "language": "english",
    "alpha": 0.5,
    "cards_per_chapter": 3,
    "window": 6,
    "min_chapter_sentences": 8,
    "min_depth": 0.05
  },
  "total_cards": 0
}
```

- `transcript` contains `Sentence` objects.
- `chapters` contains `ChapterResult` objects; `cards` contains `Flashcard` objects.
- `timings` maps timing names to seconds (`number`).
- `models` values are strings. In mock preview mode they may be prefixed `mock/`.
- `settings` is a `JobSettings` object.

## Job responses

`JobError`:

```json
{"code": "no_speech", "message": "User-safe message", "details": null}
```

`JobSource`:

```json
{"filename": "lecture.mp3", "size_bytes": 123456, "duration_sec": 600.0}
```

`JobResponse`:

```json
{
  "job_id": "uuid",
  "status": "queued",
  "stage": "queued",
  "progress": 0.0,
  "message": "Queued",
  "queue_position": 0,
  "kind": "pipeline",
  "parent_job_id": null,
  "created_at": "2026-12-30T00:00:00Z",
  "updated_at": "2026-12-30T00:00:00Z",
  "started_at": null,
  "finished_at": null,
  "settings": {
    "language": "english",
    "alpha": 0.5,
    "cards_per_chapter": 3,
    "window": 6,
    "min_chapter_sentences": 8,
    "min_depth": 0.05
  },
  "source": {"filename": "lecture.mp3", "size_bytes": 123456, "duration_sec": null},
  "error": null,
  "result": null
}
```

- `queue_position` is `0` for the running/next job where known, otherwise an integer or `null`.
- `JobListResponse` is `{"jobs": [JobSummary...]}` where `JobSummary` has all `JobResponse` fields except `result`.

## Endpoints

- `GET /api/health` → `{"status": "ok", "version": "0.1.0", "mock_mode": false}`
- `GET /api/ready` → `{"ready": true, "models_loaded": false, "mock_mode": false, "detail": "Models load lazily when a job starts."}`
- `POST /api/jobs` → `202` `JobResponse`
- `GET /api/jobs?limit=20` (`1..100`) → `JobListResponse` ordered newest first
- `GET /api/jobs/{job_id}` → `JobResponse`; unknown job returns 404
- `POST /api/jobs/{job_id}/cancel` → `JobResponse`. Queued jobs cancel immediately. Running jobs receive a cooperative cancellation request and become `cancelled` between stages. Completed jobs are returned unchanged.
- `POST /api/jobs/{job_id}/flashcards/regenerate` → `202` `JobResponse`; requires a succeeded parent with cached transcript/chapter artifacts, otherwise 409.
- `GET /api/jobs/{job_id}/audio` → normalized playable audio `FileResponse` (or original safe source for mock preview); available once normalization has completed.
- `GET /api/jobs/{job_id}/export/anki.csv` → UTF-8 Anki CSV download. Available when `result` exists (including jobs with zero cards, producing an empty CSV).
- `GET /api/jobs/{job_id}/export/result.json` → full pipeline result JSON download when `result` exists.
- `GET /api/jobs/{job_id}/export/transcript.txt` → timestamped plain-text transcript download when `result` exists.

## Mock preview mode

Wave 1 supports an explicit development-only setting `LECTUREIO_MOCK_PIPELINE=1` (default is false). In this mode:

- No model weights are loaded and no network access is required for pipeline execution.
- The mock engine simulates short asynchronous stage transitions, honors cancellation, supports regeneration, and returns clearly mock-identified `models` (`mock/whisper-small`, `mock/flan-t5-base`, etc.).
- `/api/health` and `/api/ready` return `mock_mode: true`; the frontend must display a visible “Preview mode — simulated pipeline data” badge whenever health reports `mock_mode: true`.
- The production default never fabricates flashcards or substitutes mock results.

## Core integration interfaces expected from Agent A

- `LectureIO(cfg=None, registry=None)`; `engine.for_config(cfg)` shares a thread-safe model registry without mutating `engine.cfg`.
- `LectureIO.process(audio_path, progress=None, *, cfg=None, cancel=None, stage_progress=None)`:
  - `progress`: legacy `callable(fraction: float, message: str)`.
  - `cancel`: zero-argument callable returning truthy when cancellation is requested; raises `lectureio.errors.PipelineCancelledError`.
  - `stage_progress`: optional `callable(stage: str, overall_fraction: float, message: str)` where `stage` is `"transcribing" | "chaptering" | "summarizing" | "generating_flashcards"`.
  - Result keeps legacy `sentences` and `chapters[].cards`, and adds `models`, `card_diagnostics` per chapter, and `total_cards`.
- `LectureIO.process_cached(transcript, progress=None, *, cfg=None, cancel=None, stage_progress=None)` validates input and supports the same callbacks.
- `LectureIO.regenerate_cards(result, *, cfg=None, filter_profile="standard", cancel=None, stage_progress=None)` returns a deep-copied result with summaries and transcript unchanged and cards regenerated from saved sentences/chapters. `filter_profile="relaxed"` starts with relaxed non-grounding format limits; grounding checks remain active.
- `Config` supports `min_question_words`, `max_question_words`, `min_answer_words`, `max_answer_words` fields (defaults 5, 30, 1, 60) so backend regeneration can use `dataclasses.replace`.
