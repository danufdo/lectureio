"""Per-job Config isolation, bounded concurrency, and cooperative cancellation."""

from __future__ import annotations

import copy
import threading
import time

from lectureio.config import Config

from .conftest import make_client, upload, wait_for_terminal


class PipelineCancelledError(Exception):
    """Mirrors lectureio.errors.PipelineCancelledError without importing core errors."""


class RecordingEngine:
    """Fake engine recording effective Configs without ever loading models."""

    def __init__(self, *, block: bool = False, work_sec: float = 0.05):
        self.cfg = Config()
        self.configs: list[Config] = []
        self.regenerations: list[tuple[Config, str]] = []
        self.active = 0
        self.max_active = 0
        self.asr_calls = 0
        self._lock = threading.Lock()
        self._block = block
        self._work_sec = work_sec

    def for_config(self, cfg: Config):
        return _BoundRecording(self, cfg)

    def _enter(self, cfg: Config):
        with self._lock:
            assert self.cfg == Config(), "Shared engine.cfg must never be mutated"
            self.configs.append(copy.deepcopy(cfg))
            self.active += 1
            self.max_active = max(self.max_active, self.active)

    def _exit(self):
        with self._lock:
            self.active -= 1


class _BoundRecording:
    def __init__(self, parent: RecordingEngine, cfg: Config):
        self.parent = parent
        self.cfg = cfg

    def process(self, audio_path, progress=None, *, cfg=None, cancel=None, stage_progress=None):
        effective = cfg or self.cfg
        self.parent._enter(effective)
        try:
            self.parent.asr_calls += 1
            if self.parent._block:
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    if cancel and cancel():
                        raise PipelineCancelledError("cancelled")
                    time.sleep(0.01)
            for stage, frac in (
                ("transcribing", 0.2),
                ("chaptering", 0.4),
                ("summarizing", 0.6),
                ("generating_flashcards", 0.9),
            ):
                if cancel and cancel():
                    raise PipelineCancelledError("cancelled")
                if stage_progress:
                    stage_progress(stage, frac, stage)
                elif progress:
                    progress(frac, stage)
                time.sleep(self.parent._work_sec)
            sentences = [
                {"text": "First recorded sentence about vectors.", "start": 0.0, "end": 2.0},
                {"text": "Second recorded sentence about optimization.", "start": 2.0, "end": 4.0},
            ]
            chapters = [
                {
                    "id": 1, "start": 0.0, "end": 4.0, "first_sentence": 0, "last_sentence": 1,
                    "text": " ".join(s["text"] for s in sentences),
                    "summary": "Recorded chapter summary.",
                    "cards": [
                        {"question": "Q1?", "answer": "A1.", "context": "ctx", "support": 0.9}
                        for _ in range(effective.cards_per_chapter)
                    ],
                    "card_diagnostics": {"candidates": 6, "kept": effective.cards_per_chapter,
                                         "rejected": {}, "filter_profile": "standard", "attempts": 1},
                }
            ]
            return {
                "audio": str(audio_path),
                "duration_sec": 4.0,
                "sentences": sentences,
                "chapters": chapters,
                "models": {
                    "asr": "fake/asr", "embedder": "fake/embed",
                    "summarizer": "fake/sum", "flashcards": "fake/flash",
                },
                "timings": {"asr_s": 0.1},
                "config": effective.__dict__.copy(),
                "total_cards": effective.cards_per_chapter,
            }
        finally:
            self.parent._exit()

    def regenerate_cards(self, result, *, cfg=None, filter_profile="standard", cancel=None, stage_progress=None):
        effective = cfg or self.cfg
        with self.parent._lock:
            self.parent.regenerations.append((copy.deepcopy(effective), filter_profile))
        if cancel and cancel():
            raise PipelineCancelledError("cancelled")
        if stage_progress:
            stage_progress("generating_flashcards", 0.9, "regenerating")
        out = copy.deepcopy(result)
        for ch in out["chapters"]:
            ch["cards"] = [
                {
                    "question": f"Regen Q{i}?", "answer": "Regen answer.", "context": "ctx",
                    "support": 0.88, "filter_profile": filter_profile,
                }
                for i in range(1, effective.cards_per_chapter + 1)
            ]
            ch["card_diagnostics"] = {
                "candidates": effective.cards_per_chapter * 2,
                "kept": effective.cards_per_chapter,
                "rejected": {}, "filter_profile": filter_profile, "attempts": 1,
            }
        out["total_cards"] = sum(len(ch["cards"]) for ch in out["chapters"])
        out["config"] = effective.__dict__.copy()
        return out


def test_config_isolation_and_sequential_workers(tmp_path):
    engine = RecordingEngine(work_sec=0.02)
    client, _, _ = make_client(tmp_path, mock_pipeline=False, engine=engine, max_workers=1)
    with client:
        j1 = upload(
            client, alpha=0.2, cards_per_chapter=2, language="auto",
            window=9, min_chapter_sentences=4, min_depth=0.1,
        ).json()["job_id"]
        j2 = upload(
            client, alpha=1.1, cards_per_chapter=5, language="english",
            window=5, min_chapter_sentences=12, min_depth=0.4,
        ).json()["job_id"]
        done1 = wait_for_terminal(client, j1)
        done2 = wait_for_terminal(client, j2)
        assert done1["status"] == "succeeded", done1.get("error")
        assert done2["status"] == "succeeded", done2.get("error")
        assert done1["result"]["total_cards"] == 2
        assert done2["result"]["total_cards"] == 5
        assert engine.asr_calls == 2
        assert engine.max_active == 1
        assert engine.cfg == Config()
        by_language = {cfg.language: cfg for cfg in engine.configs}
        assert set(by_language) == {None, "english"}
        assert by_language[None].alpha == 0.2
        assert by_language[None].cards_per_chapter == 2
        assert by_language[None].window == 9
        assert by_language[None].min_chapter_sentences == 4
        assert by_language[None].min_depth == 0.1
        assert by_language[None].max_audio_minutes == 20
        assert by_language["english"].alpha == 1.1
        assert by_language["english"].cards_per_chapter == 5
        assert by_language["english"].window == 5
        assert by_language["english"].min_chapter_sentences == 12
        assert by_language["english"].min_depth == 0.4

        # Regeneration must reuse saved chapters without calling ASR again.
        child = client.post(
            f"/api/jobs/{j2}/flashcards/regenerate",
            json={"cards_per_chapter": 6, "filter_profile": "relaxed"},
        ).json()["job_id"]
        child_done = wait_for_terminal(client, child)
        assert child_done["status"] == "succeeded", child_done.get("error")
        assert child_done["result"]["total_cards"] == 6
        assert all(
            c["filter_profile"] == "relaxed"
            for ch in child_done["result"]["chapters"]
            for c in ch["cards"]
        )
        assert engine.asr_calls == 2
        assert len(engine.regenerations) == 1
        cfg, profile = engine.regenerations[0]
        assert cfg.cards_per_chapter == 6
        assert profile == "relaxed"
        assert engine.cfg == Config()


def test_running_cancellation_with_blocking_engine(tmp_path):
    engine = RecordingEngine(block=True)
    client, _, _ = make_client(tmp_path, mock_pipeline=False, engine=engine, max_workers=1)
    with client:
        jid = upload(client).json()["job_id"]
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            cur = client.get(f"/api/jobs/{jid}").json()
            if cur["status"] == "running":
                break
            time.sleep(0.005)
        assert cur["status"] == "running"
        cancelled = client.post(f"/api/jobs/{jid}/cancel").json()
        assert cancelled["status"] == "running"
        assert cancelled["error"] is None
        done = wait_for_terminal(client, jid, timeout=3.0)
        assert done["status"] == "cancelled"
        assert done["stage"] == "complete"
        assert done["finished_at"] is not None
        assert done["error"] is None
