"""Shared helpers for API tests (no real models or downloads)."""

from __future__ import annotations

import io
import math
import struct
import time
import wave
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from lectureio.api import create_app
from lectureio.api.config import ServerSettings
from lectureio.api.jobs import JobManager
from lectureio.api.store import JobStore


def wav_bytes(duration_sec: float = 2.0, sample_rate: int = 8000) -> bytes:
    """Generate a valid mono PCM WAV of the requested duration."""
    frames = int(duration_sec * sample_rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        chunk = b"".join(
            struct.pack("<h", int(1200 * math.sin(2 * math.pi * 220 * i / sample_rate)))
            for i in range(min(frames, 4000))
        )
        for _ in range(max(1, math.ceil(frames / max(1, min(frames, 4000))))):
            wav.writeframes(chunk[: 2 * min(frames, 4000)])
    return buf.getvalue()


def make_settings(tmp_path: Path, **overrides: Any) -> ServerSettings:
    defaults: dict[str, Any] = {
        "data_dir": tmp_path / "jobs",
        "frontend_dist": tmp_path / "frontend_dist",
        "mock_pipeline": True,
        "mock_delay": 0.0,
        "retention_hours": 168.0,
        "cors_origins": (),
    }
    defaults.update(overrides)
    return ServerSettings(**defaults)


def make_client(
    tmp_path: Path,
    *,
    engine: Any = None,
    manager: JobManager | None = None,
    **settings_overrides: Any,
) -> tuple[TestClient, ServerSettings, JobManager]:
    settings = make_settings(tmp_path, **settings_overrides)
    if manager is None:
        manager = JobManager(settings=settings, store=JobStore(settings), engine=engine)
    app = create_app(server_settings=settings, job_manager=manager)
    return TestClient(app), settings, manager


def wait_for_terminal(client: TestClient, job_id: str, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        last = resp.json()
        if last["status"] in {"succeeded", "failed", "cancelled", "interrupted"}:
            return last
        time.sleep(0.01)
    raise AssertionError(f"Job {job_id} did not finish in {timeout}s; last={last}")


def upload(client: TestClient, data: bytes | None = None, name: str = "lecture.wav", **fields: Any):
    if data is None:
        data = wav_bytes(1.0)
    return client.post("/api/jobs", files={"file": (name, data, "application/octet-stream")}, data=fields)


@pytest.fixture
def fake_wav() -> bytes:
    return wav_bytes(2.0)
