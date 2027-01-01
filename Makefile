PYTHON ?= .venv/bin/python
PIP ?= .venv/bin/pip
UVICORN ?= .venv/bin/uvicorn

.PHONY: setup-dev setup-models test test-core test-api test-frontend build-frontend dev-mock dev-backend dev-frontend run

setup-dev:
	python3.12 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements-dev.txt
	cd frontend && npm ci

setup-models:
	$(PIP) install torch --index-url https://download.pytorch.org/whl/cpu
	$(PIP) install -r requirements.txt

test-core:
	$(PYTHON) -m pytest tests/test_*.py

test-api:
	$(PYTHON) -m pytest tests/api

test-frontend:
	npm --prefix frontend test

test: test-core test-api test-frontend

build-frontend:
	npm --prefix frontend run build

dev-mock:
	LECTUREIO_MOCK_PIPELINE=1 LECTUREIO_DEVICE=cpu $(UVICORN) lectureio.api.app:app --reload --host 127.0.0.1 --port 8000

dev-backend:
	LECTUREIO_DEVICE=cpu $(UVICORN) lectureio.api.app:app --reload --host 127.0.0.1 --port 8000

dev-frontend:
	npm --prefix frontend run dev

# Production-style single process after `make build-frontend` and `make setup-models`.
run:
	LECTUREIO_DEVICE=cpu $(UVICORN) lectureio.api.app:app --host 127.0.0.1 --port 8000
