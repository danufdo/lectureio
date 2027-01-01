"""SQLite persistence, restart recovery, and retention cleanup."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from lectureio.api.jobs import JobManager
from lectureio.api.store import JobRecord, JobStore, utc_now_iso

from .conftest import make_client, make_settings, upload, wait_for_terminal


def test_history_survives_restart_and_stale_jobs_become_interrupted(tmp_path):
    settings = make_settings(tmp_path)
    client, _, _ = make_client(tmp_path)
    with client:
        done = wait_for_terminal(client, upload(client).json()["job_id"])
        assert done["status"] == "succeeded"

    # Simulate jobs left behind by a crashed process.
    store = JobStore(settings)
    store.initialize()
    now = utc_now_iso()
    store.create(JobRecord(
        job_id="11111111-1111-4111-8111-111111111111",
        status="running", stage="transcribing", progress=0.35,
        message="Transcribing", created_at=now, updated_at=now,
        started_at=now, source_filename="old.wav",
    ))
    store.create(JobRecord(
        job_id="22222222-2222-4222-8222-222222222222",
        status="queued", stage="queued", progress=0.0,
        message="Queued", created_at=now, updated_at=now,
        source_filename="queued.wav",
    ))

    # New manager on the same data dir runs recovery.
    recovered = JobManager(settings=settings, store=JobStore(settings))
    recovered.start()
    try:
        stale_running = recovered.response_for("11111111-1111-4111-8111-111111111111")
        stale_queued = recovered.response_for("22222222-2222-4222-8222-222222222222")
        for stale in (stale_running, stale_queued):
            assert stale.status == "interrupted"
            assert stale.finished_at is not None
            assert "restarted" in stale.message.lower()
        assert stale_running.progress == 0.35
        history = [rec.to_summary() for rec in recovered.list_jobs(20)]
        assert len(history) == 3
        assert any(j.job_id == done["job_id"] and j.status == "succeeded" for j in history)
    finally:
        recovered.shutdown()


def test_retention_cleanup_removes_only_old_inactive_dirs(tmp_path):
    settings = make_settings(tmp_path, retention_hours=168.0)
    manager = JobManager(settings=settings, store=JobStore(settings))
    manager.start()
    try:
        old = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
        recent = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
        active = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
        old_ts = (datetime.now(timezone.utc) - timedelta(hours=200)).strftime("%Y-%m-%dT%H:%M:%SZ")
        now = utc_now_iso()
        for job_id, status, ts in (
            (old, "failed", old_ts),
            (recent, "succeeded", now),
            (active, "running", old_ts),
        ):
            (settings.data_dir / job_id).mkdir(parents=True, exist_ok=True)
            (settings.data_dir / job_id / "artifact.txt").write_text("keep?", encoding="utf-8")
            manager.store.create(JobRecord(
                job_id=job_id, status=status, stage="complete",
                created_at=ts, updated_at=ts, started_at=ts if status == "running" else None,
                source_filename=f"{job_id}.wav",
            ))
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "sentinel.txt").write_text("do not delete", encoding="utf-8")

        removed = manager.cleanup_expired()
        assert removed >= 1
        assert not (settings.data_dir / old).exists()
        assert manager.store.get(old) is None
        assert (settings.data_dir / recent / "artifact.txt").is_file()
        assert (settings.data_dir / active / "artifact.txt").is_file()
        assert manager.store.get(active) is not None
        assert (outside / "sentinel.txt").is_file()
    finally:
        manager.shutdown()
