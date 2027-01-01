import threading

import pytest

from lectureio.config import Config
from lectureio.models import ModelRegistry
from lectureio.pipeline import LectureIO


def test_registry_loads_each_key_once_under_concurrency():
    calls = []
    lock = threading.Lock()

    def factory(cfg):
        with lock:
            calls.append(cfg.asr_model)
        return object()

    reg = ModelRegistry(factories={"asr": factory})
    cfg = Config(asr_model="fake/asr")
    results = []

    def worker():
        results.append(reg.get("asr", cfg.asr_model, cfg))

    threads = [threading.Thread(target=worker) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert calls == ["fake/asr"]
    assert len({id(r) for r in results}) == 1
    assert len(reg.loaded_keys) == 1
    assert reg.loaded_model_ids["asr"] == "fake/asr"
    assert reg.is_loaded("asr", "fake/asr")


def test_registry_injected_models_override_factories():
    injected = {"asr": object(), "flash": object()}
    reg = ModelRegistry(models=injected, factories={"asr": lambda cfg: pytest.fail("factory called")})
    assert reg.get("asr", "anything", Config()) is injected["asr"]
    assert reg.get("flashcards", "anything", Config()) is injected["flash"]


def test_registry_different_model_ids_are_distinct():
    seen = []

    def factory(cfg):
        obj = object()
        seen.append(obj)
        return obj

    reg = ModelRegistry(factories={"asr": factory}, device=-1)
    a = reg.get("asr", "model-a", Config(asr_model="model-a"))
    b = reg.get("asr", "model-b", Config(asr_model="model-b"))
    assert a is not b
    assert reg.get("asr", "model-a", Config(asr_model="model-a")) is a
    assert len(reg.loaded_keys) == 2


def test_for_config_shares_registry_without_mutating_engine_cfg():
    reg = ModelRegistry(models={"asr": object(), "embedder": object(),
                                "summarizer": object(), "flashcards": object()})
    base_cfg = Config(cards_per_chapter=3)
    engine = LectureIO(base_cfg, registry=reg)
    other_cfg = Config(cards_per_chapter=5, alpha=0.9)
    other = engine.for_config(other_cfg)

    assert other.registry is engine.registry
    assert other.cfg is other_cfg
    assert engine.cfg.cards_per_chapter == 3
    assert engine.cfg.alpha == base_cfg.alpha
    assert other.asr is engine.asr
    assert other.flash is engine.flash
