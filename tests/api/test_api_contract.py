"""Health, validation, error classification, and schema defaults."""

from __future__ import annotations

import time

from lectureio.api.config import ServerSettings
from lectureio.api.schemas import (
    CreateJobForm,
    JobKind,
    JobSettings,
    JobStage,
    JobStatus,
    RegenerateFlashcardsRequest,
)

from .conftest import make_client, upload, wait_for_terminal, wav_bytes


class ErrorEngine:
    def __init__(self, exc: Exception):
        self.exc = exc
        self.calls = 0

    def for_config(self, cfg):
        return self

    def process(self, audio_path, progress=None, *, cfg=None, cancel=None, stage_progress=None):
        self.calls += 1
        raise self.exc


def test_health_ready_defaults_and_mock_flag(tmp_path):
    client, settings, _ = make_client(tmp_path, mock_pipeline=False)
    assert settings.mock_pipeline is False
    with client:
        assert client.get("/api/health").json() == {
            "status": "ok", "version": "0.1.0", "mock_mode": False
        }
        ready = client.get("/api/ready").json()
        assert ready["ready"] is True
        assert ready["models_loaded"] is False
        assert ready["mock_mode"] is False
        assert "lazily" in ready["detail"]

    client2, settings2, _ = make_client(tmp_path / "mock", mock_pipeline=True)
    assert settings2.mock_pipeline is True
    with client2:
        assert client2.get("/api/health").json()["mock_mode"] is True
        assert client2.get("/api/ready").json()["mock_mode"] is True
        assert client2.get("/api/ready").json()["models_loaded"] is False


def test_server_settings_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LECTUREIO_MOCK_PIPELINE", "YES")
    monkeypatch.setenv("LECTUREIO_DATA_DIR", str(tmp_path / "custom"))
    monkeypatch.setenv("LECTUREIO_MAX_UPLOAD_MB", "12.5")
    monkeypatch.setenv("LECTUREIO_MAX_AUDIO_MINUTES", "7")
    monkeypatch.setenv("LECTUREIO_MAX_WORKERS", "3")
    monkeypatch.setenv("LECTUREIO_RETENTION_HOURS", "24")
    monkeypatch.setenv("LECTUREIO_JOB_TIMEOUT", "120")
    monkeypatch.setenv("LECTUREIO_FRONTEND_DIST", str(tmp_path / "dist"))
    monkeypatch.setenv("LECTUREIO_CORS_ORIGINS", "http://localhost:5173, https://example.com")
    s = ServerSettings.from_env()
    assert s.mock_pipeline is True
    assert s.data_dir == tmp_path / "custom"
    assert s.max_upload_mb == 12.5
    assert s.max_audio_minutes == 7
    assert s.max_workers == 3
    assert s.retention_hours == 24
    assert s.job_timeout_sec == 120
    assert s.frontend_dist == tmp_path / "dist"
    assert s.cors_origins == ("http://localhost:5173", "https://example.com")


def test_schema_defaults_and_bounds():
    assert JobSettings().model_dump() == {
        "language": "english", "alpha": 0.5, "cards_per_chapter": 3,
        "window": 6, "min_chapter_sentences": 8, "min_depth": 0.05,
    }
    assert CreateJobForm().to_settings() == JobSettings()
    assert RegenerateFlashcardsRequest().cards_per_chapter is None
    assert JobStatus.queued.value == "queued"
    assert JobStage.generating_flashcards.value == "generating_flashcards"
    assert JobKind.flashcards_only.value == "flashcards_only"


def test_invalid_extension_and_form_validation(tmp_path):
    client, _, _ = make_client(tmp_path)
    with client:
        resp = upload(client, name="notes.txt")
        assert resp.status_code == 415
        assert ".txt" in resp.json()["detail"]
        assert "Allowed" in resp.json()["detail"]
        resp = upload(client, alpha=2.0)
        assert resp.status_code == 422
        resp = upload(client, cards_per_chapter=9)
        assert resp.status_code == 422
        resp = upload(client, language="klingon")
        assert resp.status_code == 422
        # Uppercase extension is accepted case-insensitively.
        assert upload(client, name="LECTURE.WAV").status_code == 202


def test_oversized_streamed_upload_returns_413_and_deletes_partial(tmp_path):
    client, settings, _ = make_client(tmp_path, max_upload_mb=0.02)
    with client:
        resp = upload(client, data=b"a" * 40_000, name="big.wav")
        assert resp.status_code == 413
        assert "limit" in resp.json()["detail"]
        assert not list((settings.data_dir).glob("*/upload.*"))


def test_missing_job_404_and_export_before_complete_409(tmp_path):
    client, _, manager = make_client(tmp_path, mock_delay=0.3)
    with client:
        assert client.get("/api/jobs/does-not-exist").status_code == 404
        assert client.post("/api/jobs/does-not-exist/cancel").status_code == 404
        assert client.post("/api/jobs/does-not-exist/flashcards/regenerate").status_code == 404
        resp = upload(client)
        assert resp.status_code == 202
        jid = resp.json()["job_id"]
        manager._events[jid].set()  # block worker so job stays running
        for path in ("audio", "export/anki.csv", "export/result.json", "export/transcript.txt"):
            r = client.get(f"/api/jobs/{jid}/{path}")
            assert r.status_code == 409, path
            assert "detail" in r.json()


def test_no_speech_value_error_is_user_safe(tmp_path):
    client, _, _ = make_client(
        tmp_path,
        mock_pipeline=False,
        engine=ErrorEngine(ValueError("No speech was detected in this recording.")),
    )
    with client:
        resp = upload(client, data=wav_bytes(1.0))
        assert resp.status_code == 202
        job = wait_for_terminal(client, resp.json()["job_id"])
        assert job["status"] == "failed"
        assert job["error"]["code"] == "no_speech"
        assert "No speech" in job["error"]["message"]


def test_unexpected_error_is_sanitized(tmp_path):
    secret = "SUPER_SECRET_API_TOKEN_9941"
    client, _, _ = make_client(
        tmp_path,
        mock_pipeline=False,
        engine=ErrorEngine(RuntimeError(f"boom {secret}\nTraceback: /srv/secret/key.pem")),
    )
    with client:
        resp = upload(client, data=wav_bytes(1.0))
        assert resp.status_code == 202
        job = wait_for_terminal(client, resp.json()["job_id"])
        assert job["status"] == "failed"
        assert job["error"]["code"] == "pipeline_error"
        body = str(job)
        assert secret not in body
        assert "Traceback" not in body
        assert "key.pem" not in body
        assert "unexpected error" in job["error"]["message"].lower()


def test_excessive_duration_rejected_in_real_mode(tmp_path):
    # 3-second WAV against a 1.2-second (0.02 min) cap fails during normalization.
    client, _, _ = make_client(
        tmp_path,
        mock_pipeline=False,
        max_audio_minutes=0.02,
        engine=ErrorEngine(AssertionError("engine must not be called")),
    )
    with client:
        resp = upload(client, data=wav_bytes(3.0))
        assert resp.status_code == 202
        job = wait_for_terminal(client, resp.json()["job_id"])
        assert job["status"] == "failed"
        assert job["error"]["code"] == "invalid_audio"
        assert "limit" in job["error"]["message"]
        assert job["source"]["duration_sec"] is None or job["source"]["duration_sec"] > 1.2


def test_excessive_duration_rejected_in_mock_mode(tmp_path):
    client, _, _ = make_client(tmp_path, mock_pipeline=True, max_audio_minutes=0.02)
    with client:
        resp = upload(client, data=wav_bytes(3.0))
        job = wait_for_terminal(client, resp.json()["job_id"])
        assert job["status"] == "failed"
        assert job["error"]["code"] == "invalid_audio"
        assert "limit" in job["error"]["message"]


def test_undetermined_duration_rejected_in_real_mode(tmp_path):
    class NeverCalled:
        def for_config(self, cfg):
            return self

    client, _, _ = make_client(
        tmp_path, mock_pipeline=False, engine=NeverCalled()
    )
    with client:
        # Valid extension, non-decodable bytes -> ffmpeg fails.
        resp = upload(client, data=b"not real audio" * 20, name="broken.mp3")
        job = wait_for_terminal(client, resp.json()["job_id"])
        assert job["status"] == "failed"
        assert job["error"]["code"] == "invalid_audio"
