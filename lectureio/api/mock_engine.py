"""Explicit development-only mock pipeline engine.

Never constructed unless ``ServerSettings.mock_pipeline`` is true (or injected in tests).
All model names are prefixed ``mock/`` so preview data is unmistakable.
"""

from __future__ import annotations

import copy
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Callable

from .audio import probe_duration

MOCK_MODELS: dict[str, str] = {
    "asr": "mock/whisper-small",
    "embedder": "mock/all-MiniLM-L6-v2",
    "summarizer": "mock/distilbart-cnn-12-6",
    "flashcards": "mock/flan-t5-base",
}

# Deterministic, plausible English lecture content (three topical chapters).
_SENTENCES: list[str] = [
    "Welcome to this short lecture on linear algebra and why it matters for machine learning.",
    "A vector space is a collection of objects that can be added together and scaled by numbers.",
    "In machine learning, an example such as an image or a sentence is represented as a vector of features.",
    "The dimension of a vector space is the number of independent directions available in it.",
    "Linear independence means that no vector in a set can be written as a combination of the others.",
    "If one vector is redundant, removing it does not reduce the span of the set.",
    "A basis is a linearly independent set that spans the entire vector space.",
    "Every vector in the space has exactly one coordinate representation with respect to a chosen basis.",
    "The dot product measures alignment between two vectors by summing their pairwise products.",
    "A matrix transforms vectors from one coordinate system into another by linear combination.",
    "Matrix multiplication composes two linear transformations in a single operation.",
    "The determinant tells us how much a square matrix scales area or volume.",
    "A zero determinant means the transformation collapses at least one direction and is not invertible.",
    "Next we turn to optimization, which is how a model adjusts its parameters from data.",
    "A loss function assigns a single number measuring how far predictions are from the target values.",
    "Gradient descent iteratively moves parameters in the direction of steepest decrease of the loss.",
    "The learning rate controls how far each step moves and must be chosen carefully.",
    "A step that is too large can overshoot the minimum, while a step that is too small converges slowly.",
    "Mini-batch gradient descent estimates the gradient from a small random subset of examples.",
    "Regularization adds a penalty for overly complex parameters to reduce overfitting.",
    "Generalization describes how well a model performs on examples it has never seen before.",
    "We split data into training, validation, and test sets to measure generalization honestly.",
    "Cross-validation rotates the validation split so that results are less sensitive to one partition.",
    "Bias is the error from overly restrictive assumptions, while variance is sensitivity to training noise.",
    "A model with high bias underfits, and a model with high variance overfits the training data.",
    "Choosing model capacity means balancing bias and variance for the available amount of data.",
    "In summary, vectors and matrices describe data, optimization fits parameters, and regularization protects generalization.",
]

_CHAPTERS: list[dict[str, Any]] = [
    {
        "first": 0,
        "last": 11,
        "summary": (
            "Vectors represent examples as feature lists; linear independence and bases describe "
            "non-redundant directions, while dot products and matrices express linear transformations."
        ),
        "qa": [
            (
                "What is linear independence?",
                "A set is linearly independent when no vector is a combination of the others.",
            ),
            (
                "What is a basis of a vector space?",
                "A linearly independent set that spans every vector in the space.",
            ),
            (
                "What does the dot product measure?",
                "The alignment of two vectors, computed by summing their pairwise products.",
            ),
            (
                "What does a zero determinant indicate?",
                "The matrix collapses at least one direction and cannot be inverted.",
            ),
            (
                "Why is a feature represented as a vector?",
                "So mathematical operations such as dot products and matrix transforms can be applied.",
            ),
            (
                "What does the dimension of a vector space count?",
                "The number of independent directions available in that space.",
            ),
        ],
    },
    {
        "first": 12,
        "last": 19,
        "summary": (
            "Training minimizes a loss function with gradient descent; step size, mini-batches, "
            "and regularization control convergence and prevent overfitting."
        ),
        "qa": [
            (
                "What is the role of a loss function?",
                "It scores how far model predictions are from the target values.",
            ),
            (
                "Which direction does gradient descent move?",
                "The direction of steepest decrease of the loss with respect to parameters.",
            ),
            (
                "What does the learning rate control?",
                "The size of each parameter update step during optimization.",
            ),
            (
                "What is mini-batch gradient descent?",
                "Gradient estimation using a small random subset of training examples per step.",
            ),
            (
                "Why do we add regularization?",
                "To penalize overly complex parameters and reduce overfitting.",
            ),
            (
                "What happens when the learning rate is too large?",
                "Updates can overshoot the minimum and fail to converge.",
            ),
        ],
    },
    {
        "first": 20,
        "last": 26,
        "summary": (
            "Generalization is evaluated with held-out splits and cross-validation, and model "
            "capacity is chosen to balance bias against variance."
        ),
        "qa": [
            (
                "What is generalization?",
                "How well a model performs on examples that were not part of training.",
            ),
            (
                "Why keep a separate test set?",
                "To obtain an honest estimate of performance on unseen data.",
            ),
            (
                "How does high bias differ from high variance?",
                "High bias means underfitting from restrictive assumptions; high variance means sensitivity to noise.",
            ),
            (
                "What does cross-validation accomplish?",
                "It rotates the validation split so results depend less on a single partition.",
            ),
            (
                "What is the trade-off when choosing model capacity?",
                "Balancing bias and variance given the available training data.",
            ),
            (
                "What symptom indicates overfitting?",
                "Strong training performance paired with weak validation or test performance.",
            ),
        ],
    },
]


class MockPipelineCancelledError(Exception):
    """Local sentinel used when the mock engine is asked to stop."""


def _check_cancel(cancel: Callable[[], Any] | None) -> None:
    if cancel is not None and cancel():
        raise MockPipelineCancelledError("Cancelled")


class MockEngine:
    """Simulated pipeline with realistic stages, models prefixed ``mock/``, and cancellation."""

    def __init__(
        self,
        delay: float = 0.15,
        sleep_fn: Callable[[float], Any] = time.sleep,
        fallback_duration: float = 120.0,
    ):
        self.delay = max(0.0, float(delay))
        self.sleep_fn = sleep_fn
        self.fallback_duration = float(fallback_duration)
        self.process_calls = 0
        self.regenerate_calls = 0
        self.for_config_calls: list[Any] = []

    def for_config(self, cfg: Any) -> "_BoundMockEngine":
        self.for_config_calls.append(cfg)
        return _BoundMockEngine(self, cfg)

    def _pause(
        self,
        stage: str,
        fraction: float,
        message: str,
        *,
        cancel: Callable[[], Any] | None,
        stage_progress: Callable[..., Any] | None,
        progress: Callable[..., Any] | None,
    ) -> None:
        _check_cancel(cancel)
        if stage_progress is not None:
            stage_progress(stage, fraction, message)
        elif progress is not None:
            progress(fraction, message)
        if self.delay > 0:
            self.sleep_fn(self.delay)
        _check_cancel(cancel)

    @staticmethod
    def _cfg_value(cfg: Any, name: str, default: Any) -> Any:
        if is_dataclass(cfg) and not isinstance(cfg, type):
            return getattr(cfg, name, default)
        if isinstance(cfg, dict):
            return cfg.get(name, default)
        return getattr(cfg, name, default)

    def _sentences(self, duration: float) -> list[dict[str, Any]]:
        weights = [max(4, len(text.split())) for text in _SENTENCES]
        total = sum(weights)
        out: list[dict[str, Any]] = []
        cursor = 0.0
        for text, weight in zip(_SENTENCES, weights):
            span = duration * weight / total
            end = cursor + span
            out.append({"text": text, "start": round(cursor, 3), "end": round(end, 3)})
            cursor = end
        return out

    def _build_chapters(
        self,
        sentences: list[dict[str, Any]],
        *,
        cfg: Any,
        filter_profile: str = "standard",
        card_offset: int = 0,
    ) -> list[dict[str, Any]]:
        cards_per_chapter = int(self._cfg_value(cfg, "cards_per_chapter", 3) or 3)
        chapters: list[dict[str, Any]] = []
        for chapter_no, spec in enumerate(_CHAPTERS, start=1):
            first, last = spec["first"], spec["last"]
            span_sentences = sentences[first : last + 1]
            context = " ".join(s["text"] for s in span_sentences)
            qa = spec["qa"]
            selected = [
                qa[(card_offset + i) % len(qa)] for i in range(max(1, min(6, cards_per_chapter)))
            ]
            cards = [
                {
                    "question": question,
                    "answer": answer,
                    "context": context,
                    "support": round(0.86 + 0.02 * ((chapter_no + i) % 5), 3),
                    "filter_profile": filter_profile,
                }
                for i, (question, answer) in enumerate(selected)
            ]
            chapters.append(
                {
                    "id": chapter_no,
                    "start": sentences[first]["start"] if sentences else 0.0,
                    "end": sentences[last]["end"] if sentences else 0.0,
                    "first_sentence": first,
                    "last_sentence": last,
                    "text": context,
                    "summary": spec["summary"],
                    "cards": cards,
                    "card_diagnostics": {
                        "candidates": len(selected) * 2,
                        "kept": len(selected),
                        "rejected": {"low_support": 1, "duplicate": 1},
                        "filter_profile": filter_profile,
                        "attempts": 1,
                    },
                }
            )
        return chapters

    @staticmethod
    def _models() -> dict[str, str]:
        return dict(MOCK_MODELS)

    def process(
        self,
        audio_path: str | Path,
        progress: Callable[..., Any] | None = None,
        *,
        cfg: Any = None,
        cancel: Callable[[], Any] | None = None,
        stage_progress: Callable[..., Any] | None = None,
    ) -> dict[str, Any]:
        self.process_calls += 1
        max_minutes = float(self._cfg_value(cfg, "max_audio_minutes", 20.0) or 20.0)
        probed = probe_duration(audio_path)
        if probed is not None and probed > max_minutes * 60.0:
            raise ValueError(
                f"Audio is {probed / 60.0:.1f} min; the limit is {max_minutes:.0f} min."
            )
        duration = max(1.0, probed if probed is not None else self.fallback_duration)
        try:
            self._pause("transcribing", 0.15, "Transcribing audio (mock)", cancel=cancel,
                        stage_progress=stage_progress, progress=progress)
            sentences = self._sentences(duration)
            self._pause("chaptering", 0.40, "Finding chapters (mock)", cancel=cancel,
                        stage_progress=stage_progress, progress=progress)
            self._pause("summarizing", 0.65, "Summarizing chapters (mock)", cancel=cancel,
                        stage_progress=stage_progress, progress=progress)
            chapters = self._build_chapters(sentences, cfg=cfg)
            self._pause("generating_flashcards", 0.90, "Generating flashcards (mock)", cancel=cancel,
                        stage_progress=stage_progress, progress=progress)
        except MockPipelineCancelledError:
            raise

        step = round(max(self.delay, 0.01) * 0.3, 3)
        return {
            "audio": str(audio_path),
            "duration_sec": duration,
            "sentences": sentences,
            "chapters": chapters,
            "models": self._models(),
            "timings": {
                "asr_s": step,
                "chaptering_s": step,
                "summaries_and_cards_s": step * 2,
            },
            "config": asdict(cfg) if is_dataclass(cfg) and not isinstance(cfg, type) else {},
            "total_cards": sum(len(ch["cards"]) for ch in chapters),
            "mock": True,
        }

    def process_cached(
        self,
        transcript: dict[str, Any],
        progress: Callable[..., Any] | None = None,
        *,
        cfg: Any = None,
        cancel: Callable[[], Any] | None = None,
        stage_progress: Callable[..., Any] | None = None,
    ) -> dict[str, Any]:
        sentences = transcript.get("sentences") or []
        try:
            self._pause("chaptering", 0.35, "Finding chapters (mock)", cancel=cancel,
                        stage_progress=stage_progress, progress=progress)
            self._pause("summarizing", 0.65, "Summarizing chapters (mock)", cancel=cancel,
                        stage_progress=stage_progress, progress=progress)
            chapters = self._build_chapters(sentences, cfg=cfg)
            self._pause("generating_flashcards", 0.90, "Generating flashcards (mock)", cancel=cancel,
                        stage_progress=stage_progress, progress=progress)
        except MockPipelineCancelledError:
            raise
        duration = float(transcript.get("duration_sec") or (sentences[-1]["end"] if sentences else 0.0))
        return {
            **copy.deepcopy(transcript),
            "chapters": chapters,
            "models": self._models(),
            "config": asdict(cfg) if is_dataclass(cfg) and not isinstance(cfg, type) else {},
            "total_cards": sum(len(ch["cards"]) for ch in chapters),
            "duration_sec": duration,
            "mock": True,
        }

    def regenerate_cards(
        self,
        result: dict[str, Any],
        *,
        cfg: Any = None,
        filter_profile: str = "standard",
        cancel: Callable[[], Any] | None = None,
        stage_progress: Callable[..., Any] | None = None,
    ) -> dict[str, Any]:
        self.regenerate_calls += 1
        profile = getattr(filter_profile, "value", str(filter_profile))
        try:
            self._pause(
                "generating_flashcards", 0.65,
                f"Regenerating flashcards ({profile}, mock)",
                cancel=cancel, stage_progress=stage_progress, progress=None,
            )
            out = copy.deepcopy(result)
            sentences = out.get("sentences") or []
            offset = 2 if profile == "relaxed" or (cfg is not None and self._cfg_value(cfg, "cards_per_chapter", 3) > 3) else 0
            new_chapters = self._build_chapters(
                sentences, cfg=cfg, filter_profile=profile, card_offset=offset
            )
            for ch, replacement in zip(out.get("chapters") or [], new_chapters):
                # Keep saved chapter timings/text/summary intact; swap only cards and diagnostics.
                ch["cards"] = replacement["cards"]
                ch["card_diagnostics"] = replacement["card_diagnostics"]
            self._pause(
                "generating_flashcards", 0.95,
                "Flashcards ready (mock)",
                cancel=cancel, stage_progress=stage_progress, progress=None,
            )
        except MockPipelineCancelledError:
            raise

        out["total_cards"] = sum(len(ch.get("cards") or []) for ch in out.get("chapters") or [])
        out["models"] = self._models()
        out["config"] = asdict(cfg) if is_dataclass(cfg) and not isinstance(cfg, type) else out.get("config", {})
        timings = dict(out.get("timings") or {})
        timings["regeneration_s"] = round(max(self.delay, 0.01) * 0.3, 3)
        out["timings"] = timings
        return out


class _BoundMockEngine:
    """Config-scoped view over a shared MockEngine (mirrors ``engine.for_config``)."""

    def __init__(self, parent: MockEngine, cfg: Any):
        self._parent = parent
        self.cfg = cfg

    def process(self, audio_path, progress=None, *, cfg=None, cancel=None, stage_progress=None):
        return self._parent.process(
            audio_path, progress, cfg=cfg or self.cfg, cancel=cancel, stage_progress=stage_progress
        )

    def process_cached(self, transcript, progress=None, *, cfg=None, cancel=None, stage_progress=None):
        return self._parent.process_cached(
            transcript, progress, cfg=cfg or self.cfg, cancel=cancel, stage_progress=stage_progress
        )

    def regenerate_cards(self, result, *, cfg=None, filter_profile="standard", cancel=None, stage_progress=None):
        return self._parent.regenerate_cards(
            result, cfg=cfg or self.cfg, filter_profile=filter_profile,
            cancel=cancel, stage_progress=stage_progress,
        )


def is_mock_cancellation(exc: BaseException) -> bool:
    return isinstance(exc, MockPipelineCancelledError)
