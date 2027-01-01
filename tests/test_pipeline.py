"""Core pipeline contract tests using fakes only (no model downloads)."""

import copy

import numpy as np
import pytest
import soundfile as sf

from lectureio.config import Config
from lectureio.errors import PipelineCancelledError
from lectureio.models import ModelRegistry
from lectureio.pipeline import LectureIO
from test_fakes import FakeASR, FakeEmbedder, FakeSummarizer, GroundedFlash, make_sentences


def make_engine(cfg=None, *, n_sentences=24, chunks=None):
    sentences = make_sentences(n_sentences)
    asr = FakeASR(chunks if chunks is not None else [
        {"text": " ".join(s["text"] for s in sentences[i:i + 4]),
         "timestamp": (float(i * 4), float((i + 4) * 4))}
        for i in range(0, n_sentences, 4)
    ])
    embedder = FakeEmbedder(dim=64)
    summarizer = FakeSummarizer()
    flash = GroundedFlash()
    registry = ModelRegistry(models={
        "asr": asr, "embedder": embedder, "summarizer": summarizer, "flashcards": flash,
    })
    engine = LectureIO(cfg or Config(num_chapters=3, min_chapter_sentences=2,
                                     min_words_to_summarize=10, dedup_threshold=0.95),
                       registry=registry)
    return engine, {"asr": asr, "embedder": embedder,
                    "summarizer": summarizer, "flashcards": flash}


def write_wav(path, duration=2.0):
    sr = 16000
    sf.write(str(path), np.zeros(int(sr * duration), dtype=np.float32), sr)
    return path


def test_process_full_contract_progress_models_and_timings(tmp_path):
    audio = write_wav(tmp_path / "lecture.wav", 2.0)
    engine, fakes = make_engine()
    legacy, stages = [], []

    result = engine.process(
        audio,
        progress=lambda f, m: legacy.append((f, m)),
        stage_progress=lambda s, f, m: stages.append((s, f, m)),
    )

    fractions = [f for f, _ in legacy]
    assert fractions == sorted(fractions)
    assert fractions[0] >= 0.05 and fractions[-1] == 1.0
    assert {s for s, _, _ in stages} == {
        "transcribing", "chaptering", "summarizing", "generating_flashcards",
    }
    stage_fracs = [f for _, f, _ in stages]
    assert stage_fracs == sorted(stage_fracs)
    assert min(f for s, f, _ in stages if s == "transcribing") <= 0.10
    assert min(f for s, f, _ in stages if s == "summarizing") >= 0.55
    assert min(f for s, f, _ in stages if s == "generating_flashcards") >= 0.75

    assert result["audio"] == str(audio)
    assert result["duration_sec"] == pytest.approx(2.0)
    assert result["chunks"] and result["sentences"] and result["chapters"]
    assert len(result["chapters"]) == 3
    assert result["models"] == {
        "asr": engine.cfg.asr_model,
        "embedder": engine.cfg.embed_model,
        "summarizer": engine.cfg.summarizer_model,
        "flashcards": engine.cfg.flashcard_model,
    }
    assert result["config"] == {
        k: v for k, v in engine.cfg.__dict__.items()
    }
    assert {"asr_s", "chaptering_s", "summaries_s", "cards_s",
            "summaries_and_cards_s", "total_s"} <= set(result["timings"])
    assert result["total_cards"] == sum(len(ch["cards"]) for ch in result["chapters"])
    for ch in result["chapters"]:
        assert ch["summary"]
        assert "card_diagnostics" in ch
        assert ch["card_diagnostics"]["filter_profile"] in ("standard", "relaxed")
        for card in ch["cards"]:
            assert card["chapter_id"] == ch["id"]
            assert card["id"].startswith(f"{ch['id']}-")
            assert {"question", "answer", "context", "support", "filter_profile"} <= set(card)
    # Two full passes: summaries for all chapters, then cards for all chapters.
    assert len(fakes["summarizer"].calls) >= 3
    assert len(fakes["flashcards"].calls) >= 6


def test_process_duration_validation_before_asr(tmp_path):
    audio = write_wav(tmp_path / "short.wav", 2.0)
    engine, fakes = make_engine(cfg=Config(max_audio_minutes=0.01))
    with pytest.raises(ValueError, match="limit"):
        engine.process(audio)
    assert fakes["asr"].calls == []


def test_process_missing_duration_is_explicit(tmp_path, monkeypatch):
    audio = write_wav(tmp_path / "short.wav", 1.0)
    engine, fakes = make_engine()
    monkeypatch.setattr("lectureio.pipeline.audio_duration", lambda p: None)
    with pytest.raises(ValueError, match="Unable to determine duration"):
        engine.process(audio)
    assert fakes["asr"].calls == []


def test_process_zero_duration_valid_file_reaches_asr(tmp_path):
    audio = write_wav(tmp_path / "empty.wav", 0.0)
    engine, fakes = make_engine()
    result = engine.process(audio)
    assert result["duration_sec"] == 0.0
    assert len(fakes["asr"].calls) == 1


def test_process_missing_file_and_no_speech(tmp_path):
    engine, fakes = make_engine()
    with pytest.raises(ValueError, match="not found"):
        engine.process(tmp_path / "missing.wav")
    audio = write_wav(tmp_path / "silent.wav", 1.0)
    engine2, _ = make_engine(chunks=[])
    with pytest.raises(ValueError, match="No speech was detected in this recording."):
        engine2.process(audio)
    assert fakes["asr"].calls == []


@pytest.mark.parametrize("trigger_at", [1, 3, 8, 15])
def test_process_cancellation(tmp_path, trigger_at):
    audio = write_wav(tmp_path / "lecture.wav", 2.0)
    engine, _ = make_engine()
    checks = {"n": 0}

    def cancel():
        checks["n"] += 1
        return checks["n"] > trigger_at

    with pytest.raises(PipelineCancelledError):
        engine.process(audio, cancel=cancel)


def test_config_isolation_and_shared_registry_factory_called_once():
    created = {"asr": 0, "embedder": 0, "summarizer": 0, "flashcards": 0}
    instances = {}

    def make_factory(kind, obj):
        def factory(cfg):
            created[kind] += 1
            instances[kind] = obj
            return obj
        return factory

    reg = ModelRegistry(factories={
        kind: make_factory(kind, obj) for kind, obj in {
            "asr": FakeASR([{"text": " ".join(s["text"] for s in make_sentences(12)),
                             "timestamp": (0.0, 12.0)}]),
            "embedder": FakeEmbedder(dim=64),
            "summarizer": FakeSummarizer(),
            "flashcards": GroundedFlash(),
        }.items()
    })
    cfg1 = Config(num_chapters=2, min_chapter_sentences=2, min_words_to_summarize=10,
                  cards_per_chapter=1, dedup_threshold=0.95)
    cfg2 = Config(num_chapters=4, min_chapter_sentences=2, min_words_to_summarize=10,
                  cards_per_chapter=2, dedup_threshold=0.95)
    engine1 = LectureIO(cfg1, registry=reg)
    engine2 = engine1.for_config(cfg2)

    transcript = {
        "audio": "cached.wav", "duration_sec": 12.0,
        "sentences": make_sentences(12), "chunks": [],
    }
    r1 = engine1.process_cached(transcript)
    r2 = engine2.process_cached(transcript)

    assert engine1.cfg is cfg1 and engine1.cfg.num_chapters == 2
    assert engine2.cfg is cfg2 and engine2.cfg.num_chapters == 4
    assert engine2.registry is engine1.registry
    # process_cached does not use ASR; shared models are lazily created once.
    assert created["asr"] == 0
    assert all(created[k] == 1 for k in ("embedder", "summarizer", "flashcards"))
    assert len(r1["chapters"]) == 2 and len(r2["chapters"]) == 4
    assert r1["config"]["cards_per_chapter"] == 1
    assert r2["config"]["cards_per_chapter"] == 2
    assert all(len(ch["cards"]) <= 1 for ch in r1["chapters"])
    assert all(len(ch["cards"]) <= 2 for ch in r2["chapters"])
    assert len(reg.loaded_keys) == 3


def test_process_cached_validation_and_no_input_mutation():
    engine, _ = make_engine()
    sentences = make_sentences(12)
    transcript = {"audio": "cached.wav", "duration_sec": 12.0,
                  "sentences": sentences, "chunks": [{"text": "x"}]}
    original = copy.deepcopy(transcript)

    legacy, stages = [], []
    out = engine.process_cached(
        transcript,
        progress=lambda f, m: legacy.append(f),
        stage_progress=lambda s, f, m: stages.append((s, f)),
    )
    assert transcript == original  # caller input untouched
    assert out["sentences"] == sentences
    assert out["chunks"] == original["chunks"]
    assert out["duration_sec"] == 12.0
    assert out["timings"] and out["models"] and "total_cards" in out
    assert legacy == sorted(legacy)
    assert [f for _, f in stages] == sorted(f for _, f in stages)

    bad_inputs = [
        None,
        {},
        {"sentences": []},
        {"sentences": [{"text": "", "start": 0, "end": 1}]},
        {"sentences": [{"text": "ok", "start": "x", "end": 1}]},
        {"sentences": [{"text": "ok", "start": 2, "end": 1}]},
        {"sentences": [{"text": "ok", "start": 0, "end": 1}], "duration_sec": "long"},
        {"sentences": [{"text": "ok", "start": 0, "end": 1}], "duration_sec": 99999.0},
    ]
    for bad in bad_inputs:
        with pytest.raises(ValueError):
            engine.process_cached(bad)


def test_process_cached_cancellation():
    engine, _ = make_engine()
    transcript = {"sentences": make_sentences(12)}
    with pytest.raises(PipelineCancelledError):
        engine.process_cached(transcript, cancel=lambda: True)


def test_regenerate_cards_preserves_summaries_and_parent():
    engine, fakes = make_engine()
    parent = engine.process_cached({"sentences": make_sentences(12), "duration_sec": 12.0})
    before = copy.deepcopy(parent)
    flash_calls = len(fakes["flashcards"].calls)
    summ_calls = len(fakes["summarizer"].calls)

    stages = []
    cfg = Config(cards_per_chapter=2, min_chapter_sentences=2, dedup_threshold=0.95)
    child = engine.regenerate_cards(
        parent, cfg=cfg, filter_profile="relaxed",
        stage_progress=lambda s, f, m: stages.append((s, f)),
    )
    assert parent == before  # parent never mutated
    assert child is not parent
    assert [ch["summary"] for ch in child["chapters"]] == [ch["summary"] for ch in parent["chapters"]]
    assert [ch["text"] for ch in child["chapters"]] == [ch["text"] for ch in parent["chapters"]]
    assert child["sentences"] == parent["sentences"]
    assert child["duration_sec"] == parent["duration_sec"]
    assert child["total_cards"] == sum(len(ch["cards"]) for ch in child["chapters"])
    assert "cards_s" in child["timings"]
    assert all(ch["card_diagnostics"]["filter_profile"] == "relaxed" for ch in child["chapters"])
    assert all(c["filter_profile"] == "relaxed"
               for ch in child["chapters"] for c in ch["cards"])
    assert len(fakes["flashcards"].calls) > flash_calls
    assert all(s == "generating_flashcards" for s, _ in stages)
    assert [f for _, f in stages] == sorted(f for _, f in stages)
    assert len(fakes["summarizer"].calls) == summ_calls  # no re-summarization


def test_regenerate_cards_resolves_missing_indices_and_validates():
    engine, _ = make_engine()
    sentences = make_sentences(9)
    parent = engine.process_cached({"sentences": sentences, "duration_sec": 9.0})
    stripped = copy.deepcopy(parent)
    for ch in stripped["chapters"]:
        ch.pop("first_sentence", None)
        ch.pop("last_sentence", None)
    out = engine.regenerate_cards(stripped)
    assert out["sentences"] == sentences
    assert [ch["summary"] for ch in out["chapters"]] == [ch["summary"] for ch in stripped["chapters"]]
    assert out["total_cards"] >= 0

    with pytest.raises(ValueError, match="filter_profile"):
        engine.regenerate_cards(parent, filter_profile="invalid")
    with pytest.raises(ValueError, match="sentences"):
        engine.regenerate_cards({"sentences": [], "chapters": [{"id": 1}]})
    with pytest.raises(ValueError, match="chapters"):
        engine.regenerate_cards({"sentences": sentences, "chapters": []})


def test_regenerate_cards_cancellation():
    engine, _ = make_engine()
    parent = engine.process_cached({"sentences": make_sentences(9)})
    with pytest.raises(PipelineCancelledError):
        engine.regenerate_cards(parent, cancel=lambda: True)
