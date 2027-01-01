"""Thread-safe lazy model registry shared across LectureIO instances.

Models are keyed by ``(kind, model_id, device)`` and created at most once per key.
Tests can inject pre-built model objects or custom factories so no weights are
downloaded.
"""

import inspect
import threading

from . import asr as asr_mod
from . import chaptering, flashcards, summarize
from .utils import pick_device

KINDS = ("asr", "embedder", "summarizer", "flashcards")
_ALIASES = {"flash": "flashcards"}


def _canonical_kind(kind: str) -> str:
    return _ALIASES.get(kind, kind)


def _default_factories() -> dict:
    return {
        "asr": lambda cfg: asr_mod.load_asr(cfg),
        "embedder": lambda cfg: chaptering.load_embedder(cfg.embed_model),
        "summarizer": lambda cfg: summarize.load_summarizer(cfg),
        "flashcards": lambda cfg: flashcards.load_flashcard_model(cfg),
    }


def _call_factory(factory, cfg):
    """Call a factory with ``cfg`` when it accepts arguments, else with no args."""
    try:
        params = list(inspect.signature(factory).parameters.values())
    except (TypeError, ValueError):
        params = []
    positional = sum(
        1 for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    )
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    if has_varargs or positional >= 1:
        return factory(cfg)
    return factory()


class ModelRegistry:
    """Cache of lazily constructed models, safe for concurrent use.

    Parameters
    ----------
    factories:
        Optional mapping ``kind -> callable`` overriding default model loading.
        A factory may accept a ``Config`` argument or no arguments.
    models:
        Optional mapping of pre-built models. Keys may be a canonical kind string
        (``"asr"``, ``"embedder"``, ``"summarizer"``, ``"flashcards"``/``"flash"``),
        a ``(kind, model_id)`` pair, or a full ``(kind, model_id, device)`` key.
        Kind-level entries act as wildcard overrides for any model id/device.
    device:
        Optional pinned HF device index; defaults to ``utils.pick_device()``.
    """

    def __init__(self, factories=None, models=None, device=None):
        self._lock = threading.RLock()
        self._device = device
        self._factories = _default_factories()
        if factories:
            for kind, factory in factories.items():
                self._factories[_canonical_kind(kind)] = factory
        self._models: dict[tuple[str, str, int | str], object] = {}
        if models:
            for key, obj in models.items():
                self.set_model(key, obj)

    @property
    def device(self) -> int | str:
        return pick_device() if self._device is None else self._device

    @property
    def loaded_keys(self) -> frozenset:
        """Snapshot of loaded ``(kind, model_id, device)`` keys."""
        with self._lock:
            return frozenset(self._models)

    @property
    def loaded_model_ids(self) -> dict[str, str]:
        """Snapshot mapping loaded canonical kinds to their model ids."""
        with self._lock:
            return {
                kind: model_id for kind, model_id, _ in self._models
                if kind in KINDS and model_id != "*"
            }

    def set_model(self, key, obj) -> None:
        """Inject a pre-built model under a kind, ``(kind, model_id)``, or full key."""
        if isinstance(key, str):
            norm = (_canonical_kind(key), "*", "*")
        elif isinstance(key, (tuple, list)) and len(key) == 2:
            norm = (_canonical_kind(key[0]), str(key[1]), "*")
        elif isinstance(key, (tuple, list)) and len(key) == 3:
            norm = (_canonical_kind(key[0]), str(key[1]), key[2])
        else:
            raise ValueError(f"Unsupported model key: {key!r}")
        with self._lock:
            self._models[norm] = obj

    def is_loaded(self, kind: str, model_id: str, device=None) -> bool:
        kind = _canonical_kind(kind)
        dev = self.device if device is None else device
        with self._lock:
            return (
                (kind, model_id, dev) in self._models
                or (kind, "*", "*") in self._models
                or (kind, "*", dev) in self._models
                or (kind, model_id, "*") in self._models
            )

    def get(self, kind: str, model_id: str, cfg=None):
        """Return the cached model for ``(kind, model_id, device)``, loading it once if needed."""
        kind = _canonical_kind(kind)
        dev = self.device
        key = (kind, str(model_id), dev)
        # Fast path (double-checked locking).
        hit = self._lookup(key)
        if hit is not _MISSING:
            return hit
        with self._lock:
            hit = self._lookup(key)
            if hit is not _MISSING:
                return hit
            factory = self._factories.get(kind)
            if factory is None:
                raise KeyError(f"No factory or injected model for model kind {kind!r}")
            obj = _call_factory(factory, cfg)
            self._models[key] = obj
            return obj

    def _lookup(self, key) -> object:
        with self._lock:
            if key in self._models:
                return self._models[key]
            kind, model_id, dev = key
            for wildcard in (
                (kind, "*", "*"),
                (kind, "*", dev),
                (kind, model_id, "*"),
            ):
                if wildcard in self._models:
                    obj = self._models[wildcard]
                    self._models[key] = obj
                    return obj
            return _MISSING


_MISSING = object()
