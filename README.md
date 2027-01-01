# LectureIO

LectureIO turns a lecture, podcast, or meeting recording into a **chaptered timestamped transcript, per-chapter summaries, and model-generated flashcards**, with Anki CSV and JSON exports.

> **Status:** early-stage working prototype, not yet an empirically validated system. No audio, annotations, or measured benchmark results are included in this repository. Quality gates below are targets—not measured claims.

## Architecture and technologies

LectureIO is a local-first web app with a typed Python backend, a React frontend, and a staged ML pipeline.

### Technology stack

| Layer | Technologies | Purpose |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, Lucide React | Upload/recording UI, job progress, transcript/chapter/flashcard views, exports |
| Backend API | FastAPI, Uvicorn, Pydantic v2, python-multipart | Typed REST API, validation, multipart uploads, job endpoints, static frontend serving |
| Job/runtime layer | Python threading (`ThreadPoolExecutor`), SQLite (`sqlite3`), filesystem job artifacts | Bounded background job queue, persisted job/history state, per-job settings isolation, exports |
| Audio/media | ffmpeg / ffprobe, SoundFile, NumPy | Upload normalization/probing, waveform/audio handling, 16 kHz mono processing pipeline |
| ML pipeline | PyTorch, Hugging Face Transformers, Sentence-Transformers | ASR, embeddings, summarization, and flashcard generation (local model inference) |
| Testing | pytest, FastAPI/Starlette TestClient + httpx, Vitest, Testing Library, jsdom | Core/API/frontend automated tests (fast tests use fake/mock engines, no model downloads) |

### System architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Tailwind<br/>Upload • Microphone recording • Flashcards"] --> API["FastAPI<br/>Jobs • Progress • SQLite history • Exports"]
    API --> Q["Bounded worker queue<br/>Per-job settings • Shared model cache"]
    Q --> N["ffmpeg normalize/probe<br/>16 kHz mono WAV"]
    N --> A["Whisper-small<br/>ASR + timestamps"]
    A --> C["Sentence segmentation<br/>Timestamp interpolation"]
    C --> E["MiniLM embeddings<br/>TextTiling-style chaptering"]
    E --> S["DistilBART<br/>Chapter summaries"]
    E --> F["FLAN-T5-base<br/>Question → answer"]
    F --> G["Format • grounding • deduplication<br/>Diagnostics + regeneration"]
    S --> API
    G --> API
    API --> DB[("SQLite job store<br/>+ job artifacts")]
    API --> UI
    G --> CSV["Anki CSV / JSON / TXT exports"]
```

### Processing flow (runtime)

1. **Input:** user uploads an audio/video file (or records audio in the browser).
2. **API validation:** FastAPI validates file/settings and creates a job record in SQLite.
3. **Background execution:** a bounded worker runs the pipeline asynchronously and reports stage/progress.
4. **Audio prep:** ffmpeg probes/normalizes media to a processing-friendly WAV format.
5. **ML stages:** Whisper transcribes -> sentences are segmented -> embeddings/chaptering group content -> DistilBART summarizes chapters -> FLAN-T5 generates Q/A flashcards.
6. **Quality filtering:** flashcards are checked for format/grounding/deduplication; diagnostics are kept.
7. **Results/export:** the UI polls job status and renders chapters/transcript/cards; users can export Anki CSV, JSON, or transcript TXT.
8. **Regeneration:** flashcards can be regenerated from saved transcript/chapters without rerunning ASR.

### Models

| Stage | Default model | Notes |
|---|---|---|
| Transcription | `openai/whisper-small` | 30 s chunks with 5 s stride; sentence timestamps are interpolated and approximate |
| Chaptering | `sentence-transformers/all-MiniLM-L6-v2` | Window cosine similarity, smoothing, depth scores, and minimum chapter length |
| Summarization | `sshleifer/distilbart-cnn-12-6` | Token-budget chunking and context-safe partial-summary merging |
| Flashcards | `google/flan-t5-base` | Model question generation followed by model answer generation from the same passage; grounding and deduplication filters; no hardcoded cards in real mode |

All four default models run locally from Hugging Face weights. `openai/whisper-small` is a model identifier, **not** a call to the paid OpenAI API. First real use requires internet access to download and cache model weights.

## Run the application (step by step)

### 1. Prerequisites

Install these first:

- **Python 3.11+** (3.12 recommended)
- **Node.js LTS** + **npm** (for the React frontend)
- **ffmpeg** and **ffprobe** (required for real audio processing/normalization)

Check your versions:

```bash
python3 --version
node --version
npm --version
ffmpeg -version | head -n 1
```

Install ffmpeg (if needed):

```bash
# Ubuntu/Debian
sudo apt install ffmpeg

# macOS (Homebrew)
brew install ffmpeg
```

### 2. Clone the repository

```bash
git clone <YOUR_GITHUB_REPO_URL>
cd lectureio
```

> If you already have the project locally, just `cd` into the project folder.

### 3. Choose a run mode

| Mode | When to use it | Needs PyTorch/model downloads? |
|---|---|---|
| **Mock preview (recommended first)** | Verify the UI, job flow, and exports quickly | No |
| **Real local model mode** | Generate real transcript/summary/flashcards from your audio | Yes (downloads model weights on first real run) |

### 4. Option A (recommended): run in mock preview mode

Mock mode simulates pipeline jobs and returns plausible data whose model IDs begin with `mock/`. The UI clearly shows **"Preview mode — simulated pipeline data"**. It is for local preview/testing only.

#### 4.1 Create a Python virtual environment and install dev dependencies

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt
```

#### 4.2 Install frontend dependencies

```bash
cd frontend
npm install
cd ..
```

#### 4.3 Start the mock API (Terminal 1)

```bash
make dev-mock
```

This starts FastAPI at `http://127.0.0.1:8000` with `LECTUREIO_MOCK_PIPELINE=1`.

#### 4.4 Start the frontend dev server (Terminal 2)

```bash
make dev-frontend
```

This starts Vite at `http://127.0.0.1:5173` and proxies `/api` to the backend.

#### 4.5 Open the app

Open: <http://127.0.0.1:5173>

Upload a supported audio/video file (or use the microphone panel), run a job, and inspect chapters, transcript, flashcards, and exports.

### 5. Option B: run in real local-model mode (CPU-first)

Use this mode when you want real ASR/summarization/flashcard generation. The first real run downloads Hugging Face model weights and needs internet access.

#### 5.1 Create a Python virtual environment and install dev dependencies

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt
```

#### 5.2 Install PyTorch (CPU wheel) and model dependencies

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

> For GPU/CUDA setup, install the appropriate PyTorch build for your system and set `LECTUREIO_DEVICE` accordingly (see `.env.example`). On machines with limited VRAM, start with CPU.

#### 5.3 Install frontend dependencies and build the frontend

```bash
cd frontend
npm install
npm run build
cd ..
```

#### 5.4 Start the app (single server)

```bash
make run
```

Open: <http://127.0.0.1:8000>

The FastAPI server serves the built frontend and the API on the same origin.

### 6. (Optional) Development mode for real backend + hot-reload frontend

Run backend and frontend in separate terminals:

```bash
# Terminal 1
make dev-backend

# Terminal 2
make dev-frontend
```

Open: <http://127.0.0.1:5173>

### 7. (Optional) Configure environment variables

See `.env.example` for available settings (upload size, max audio minutes, worker count, retention, device, CORS, mock mode).

Example:

```bash
cp .env.example .env
# then export variables in your shell/process manager as needed
```

Important settings:
- `LECTUREIO_MOCK_PIPELINE=1` enables simulated preview mode (do **not** use for real demos).
- `LECTUREIO_DEVICE=cpu` is the safest default for CPU-first testing.
- `LECTUREIO_MAX_UPLOAD_MB` / `LECTUREIO_MAX_AUDIO_MINUTES` control upload limits.

### 8. Run tests (recommended before pushing)

Fast tests (no model downloads):

```bash
# Python core + API tests
.venv/bin/python -m pytest tests/test_*.py tests/api -q

# Frontend tests
npm --prefix frontend test -- --run

# Frontend build check
npm --prefix frontend run build
```

Or run everything via Make:

```bash
make test
```

### 9. Troubleshooting

- **`ffmpeg`/`ffprobe` not found:** install ffmpeg and make sure both commands are on your `PATH`.
- **Frontend can’t reach API in dev mode:** make sure the backend is running on port `8000` (`make dev-mock` or `make dev-backend`).
- **Real mode is slow or fails on GPU:** use `LECTUREIO_DEVICE=cpu` for the baseline run.
- **First real run is slow:** model weights are downloaded once and cached (Hugging Face cache).
- **Large/long uploads rejected:** check `LECTUREIO_MAX_UPLOAD_MB` and `LECTUREIO_MAX_AUDIO_MINUTES`.
- **Do not commit recordings:** `Audio/`, `data/audio/` contents, and common media files are ignored by `.gitignore`.

## What the modern frontend supports

- Drag-and-drop upload of audio and video containers
- Browser microphone recording with pause/resume/stop, timer, and playback preview
- Asynchronous jobs with stage progress, queue position, cancellation, and persisted recent-job history
- Timestamped chapter summaries and full transcript with click-to-seek audio playback
- Flashcard flip/reveal, chapter filters, source-context inspection, support scores, and filter-profile labels
- Flashcard-only regeneration from saved chapters/transcript **without rerunning ASR**
- Anki CSV, JSON, and plain-text transcript downloads
- Responsive accessible layout, actionable errors, and explicit empty-card diagnostics

Real mode never substitutes mock cards when the model produces none. Per-job settings are isolated, and heavy inference is serialized by default so configurations and memory use do not collide.

## Legacy Gradio and CLI workflow

`app.py` remains available while migration is in progress:

```bash
python app.py
```

Command-line scripts still provide transcript caching and evaluation input:

```bash
# Put recordings in data/audio/ (audio is git-ignored)
python scripts/transcribe_all.py --audio-dir data/audio --out outputs
python scripts/run_pipeline.py --cached outputs/lecture01.json
```

## Evaluation plan and unmeasured quality targets

The repository contains an evaluation harness in `eval/`. Real evaluation still requires you to supply recordings and complete annotations based on `data/annotations/*.example.json`.

| Target | Metric | Gate (not yet measured in this repo) |
|---|---|---|
| Transcription | Word accuracy = 1 − WER on clean English corrected excerpts | ≥ 85% |
| Chaptering | Pk, WindowDiff, boundary F1 (±60 s) on held-out lectures | Beats fixed-length baselines |
| Summaries | Human pass rate (faithful + states main point) | ≥ 85% |
| Flashcards | Human pass rate (answerable, correct, worth studying) | ≥ 85% |
| ROUGE | ROUGE-1/2/L against reference summaries | Reported, not gated |

Intended workflow once real data and annotations exist:

```bash
python scripts/transcribe_all.py --audio-dir data/audio --out outputs
python eval/wer_eval.py
python eval/segmentation_eval.py
python eval/rouge_eval.py
python scripts/run_pipeline.py --cached outputs/lecture01.json
python eval/rating_sheet.py make
# Fill the `pass` column (1/0) in results/ratings.csv, then:
python eval/rating_sheet.py score
```

Do not describe quality as validated until real dev/test results are filled in here and in `results/`. Pass rates should include item counts and 95% Wilson confidence intervals.

## Current limitations to investigate

- Whisper-small can make errors on technical vocabulary, names, accents, and noisy audio.
- Sentence timestamps are interpolated from chunk timings and may be off by seconds.
- Chapter boundaries are subjective and require annotated held-out lectures to evaluate.
- Summaries and flashcards are generated by small local models; filtering reduces but does not eliminate factual or usefulness errors.
- Initial modern UI scope is **English-first**. Sinhala and Tamil are not claimed as supported end-to-end study-pack languages in the new UI.
- CPU generation can be slow; runtime and memory must be measured on the deployment machine.

## Data, licensing, and deployment

`DATASETS.md` lists possible external lecture, meeting, speech, and multilingual ASR sources. Listings were researched but downloads and terms were not independently verified; confirm each source's license and format before use.

Audio is intentionally excluded from Git. Some suggested sources are CC BY-NC-SA or CC BY-NC-ND: do not redistribute audio (and be cautious with generated derivatives) where the license disallows it. Record exact source URLs and licenses for any evaluation recordings.

The modern FastAPI/React deployment guide and container packaging will be completed after local real-model verification. `docs/DEPLOY.md` currently describes the legacy Gradio Space workflow.

This repository does not yet include a project-code `LICENSE`; choose and add one before public distribution if desired.
