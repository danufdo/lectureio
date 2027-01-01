# Local development

The application uses Python 3.12 (Python 3.11+ is supported) for the backend and Node.js LTS for the frontend. Model inference is lazy: lightweight API and UI work does not require downloading model weights.

## 1. Lightweight development environment

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cd frontend && npm install
```

`requirements-dev.txt` includes core pure logic, NumPy/SoundFile, FastAPI, HTTP test tooling, and pytest, without PyTorch or Transformers. `ffmpeg` and `ffprobe` are required system tools for real audio processing.

## 2. Gate 1 mock-backed preview

Mock mode is an explicit development setting. It simulates pipeline jobs and returns plausible data whose model IDs begin with `mock/`. It is never enabled by default.

Terminal 1 — mock API on port 8000:

```bash
make dev-mock
```

Terminal 2 — Vite development server on port 5173 (proxies `/api` to port 8000):

```bash
make dev-frontend
```

Open <http://127.0.0.1:5173>. The UI displays a visible **Preview mode — simulated pipeline data** banner while the backend reports `mock_mode: true`.

## 3. Real-model environment

CPU PyTorch is recommended for initial testing on the current machine (older 4 GB 940MX GPU):

```bash
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.txt
```

The four default Hugging Face models download on first real pipeline execution into the standard Hugging Face cache (override with `HF_HOME` if needed). Ensure several gigabytes of free disk space and keep `LECTUREIO_DEVICE=cpu` for the initial CPU baseline.

Build the frontend once so FastAPI can serve it on one origin:

```bash
npm --prefix frontend run build
make run
```

Open <http://127.0.0.1:8000>.

## 4. Tests

```bash
make test-core       # pure core logic, fake models only
make test-api        # FastAPI/job tests, fake or mock engine only
make test-frontend   # Vitest + Testing Library
```

Full model-dependent smoke tests are run separately and are never part of the default fast test commands.

## Environment variables

See `.env.example` for upload, duration, worker-count, retention, CORS, mock-mode, and device controls. Production defaults do not enable mock mode or wildcard CORS.
