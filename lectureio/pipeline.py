import copy
import math
import time
from collections.abc import Mapping
from dataclasses import asdict, fields
from pathlib import Path

from . import asr as asr_mod
from . import chaptering, flashcards, summarize
from .config import Config
from .errors import PipelineCancelledError
from .models import ModelRegistry
from .utils import audio_duration

STAGES = (
    "transcribing",
    "chaptering",
    "summarizing",
    "generating_flashcards",
)
_CONFIG_FIELDS = frozenset(f.name for f in fields(Config))


class _RunContext:
    """Monotonic progress emission and cooperative cancellation for one run."""

    def __init__(self, progress=None, cancel=None, stage_progress=None):
        self.progress = progress
        self.cancel = cancel
        self.stage_progress = stage_progress
        self._last = 0.0

    def emit(self, fraction: float, message: str, stage: str | None = None) -> None:
        f = max(self._last, min(1.0, max(0.0, float(fraction))))
        self._last = f
        if self.progress is not None:
            self.progress(f, message)
        if self.stage_progress is not None and stage is not None:
            self.stage_progress(stage, f, message)

    def check_cancel(self) -> None:
        if self.cancel is not None and self.cancel():
            raise PipelineCancelledError("Pipeline cancelled.")


def _validate_sentences(sentences) -> list[dict]:
    if not isinstance(sentences, (list, tuple)) or not sentences:
        raise ValueError("Transcript must contain a non-empty 'sentences' list.")
    for i, s in enumerate(sentences):
        if not isinstance(s, Mapping):
            raise ValueError(f"Sentence {i} must be a mapping with 'text', 'start' and 'end'.")
        text = s.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Sentence {i} must have non-empty 'text'.")
        start, end = s.get("start"), s.get("end")
        for label, val in (("start", start), ("end", end)):
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
                raise ValueError(f"Sentence {i} has invalid numeric '{label}'.")
        if float(end) < float(start):
            raise ValueError(f"Sentence {i} has 'end' before 'start'.")
    return [dict(s) for s in sentences]


def _config_from_result(result: Mapping, fallback: Config) -> Config:
    saved = result.get("config")
    if not isinstance(saved, Mapping):
        return fallback
    kwargs = {k: v for k, v in saved.items() if k in _CONFIG_FIELDS}
    try:
        return Config(**kwargs)
    except TypeError:
        return fallback


def _resolve_chapter_span(ch: Mapping, sentences: list[dict], i: int, prev_end: int) -> tuple[int, int]:
    """Find the sentence span for a chapter, preferring saved indices."""
    n = len(sentences)
    a, b = ch.get("first_sentence"), ch.get("last_sentence")
    if (
        isinstance(a, int) and not isinstance(a, bool)
        and isinstance(b, int) and not isinstance(b, bool)
        and 0 <= a <= b < n
    ):
        return a, b

    target = " ".join(str(ch.get("text", "")).split())
    if target:
        # Try exact match on sentence text spans first (prefer spans after prev_end).
        matches = [
            (x, y) for x in range(prev_end + 1, n) for y in range(x, n)
            if " ".join(sentences[k]["text"] for k in range(x, y + 1)).split() == target.split()
        ]
        if matches:
            return min(matches, key=lambda span: span[0] - prev_end)
        matches = [
            (x, y) for x in range(n) for y in range(x, n)
            if " ".join(sentences[k]["text"] for k in range(x, y + 1)).split() == target.split()
        ]
        if matches:
            return matches[0]

    # Sequential fallback proportional to chapter text length.
    start = min(max(prev_end + 1, 0), n - 1)
    chapter_words = max(1, len(target.split()))
    total_words = sum(len(s["text"].split()) for s in sentences[start:]) or 1
    est = max(1, round(chapter_words / total_words * (n - start)))
    end = min(n - 1, start + est - 1)
    return start, max(start, end)


class LectureIO:
    """Chains ASR -> chaptering -> summaries -> flashcards. Models load lazily and are reused."""

    def __init__(self, cfg: Config | None = None, registry: ModelRegistry | None = None):
        self.cfg = cfg or Config()
        self.registry = registry if registry is not None else ModelRegistry()

    def for_config(self, cfg: Config | None) -> "LectureIO":
        """Return a new engine sharing this registry, leaving ``self.cfg`` untouched."""
        return LectureIO(cfg if cfg is not None else self.cfg, registry=self.registry)

    def _model_ids(self, cfg: Config) -> dict[str, str]:
        return {
            "asr": cfg.asr_model,
            "embedder": cfg.embed_model,
            "summarizer": cfg.summarizer_model,
            "flashcards": cfg.flashcard_model,
        }

    # -- lazy model getters --------------------------------------------------
    @property
    def asr(self):
        return self.registry.get("asr", self.cfg.asr_model, self.cfg)

    @property
    def embedder(self):
        return self.registry.get("embedder", self.cfg.embed_model, self.cfg)

    @property
    def summarizer(self):
        return self.registry.get("summarizer", self.cfg.summarizer_model, self.cfg)

    @property
    def flash(self):
        return self.registry.get("flashcards", self.cfg.flashcard_model, self.cfg)

    # -- stages ----------------------------------------------------------------
    def transcribe(self, audio_path: str) -> dict:
        chunks = asr_mod.transcribe(self.asr, audio_path, self.cfg)
        return {
            "audio": str(audio_path),
            "duration_sec": audio_duration(audio_path),
            "chunks": chunks,
            "sentences": asr_mod.chunks_to_sentences(chunks),
        }

    def chapter(self, sentences: list[dict]):
        texts = [s["text"] for s in sentences]
        emb = chaptering.embed_texts(self.embedder, texts)
        boundaries = chaptering.segment_embeddings(
            emb,
            window=self.cfg.window,
            alpha=self.cfg.alpha,
            min_chapter_sentences=self.cfg.min_chapter_sentences,
            smooth_k=self.cfg.smooth_k,
            num_chapters=self.cfg.num_chapters,
            min_depth=self.cfg.min_depth,
        )
        return chaptering.build_chapters(sentences, boundaries), emb

    def _enrich(self, chapters: list[dict], sentences: list[dict], emb, ctx: _RunContext,
                *, cfg: Config, summary_range=(0.55, 0.75), cards_range=(0.75, 0.95),
                timings: dict | None = None) -> list[dict]:
        """Two passes: all summaries first, then all flashcards (no stage thrashing)."""
        n = len(chapters)
        t = time.time()
        ctx.emit(summary_range[0], "Summarizing chapters", stage="summarizing")
        for i, ch in enumerate(chapters):
            ctx.check_cancel()
            ch["summary"] = summarize.summarize_text(self.summarizer, ch["text"], cfg)
            ctx.emit(
                summary_range[0] + (summary_range[1] - summary_range[0]) * (i + 1) / max(n, 1),
                f"Summarizing chapter {i + 1}/{n}",
                stage="summarizing",
            )
        if timings is not None:
            timings["summaries_s"] = time.time() - t

        t = time.time()
        ctx.emit(cards_range[0], "Generating flashcards", stage="generating_flashcards")
        for i, ch in enumerate(chapters):
            ctx.check_cancel()
            a, b = int(ch["first_sentence"]), int(ch["last_sentence"]) + 1
            sent_texts = [s["text"] for s in sentences[a:b]]
            sent_emb = emb[a:b] if emb is not None else None
            embed_fn = lambda texts: chaptering.embed_texts(self.embedder, texts)  # noqa: E731
            cards, stats = flashcards.generate_cards_with_stats(
                self.flash, sent_texts, sent_emb, cfg, embed_fn, cancel=ctx.cancel
            )
            for j, card in enumerate(cards, start=1):
                card["id"] = f"{ch['id']}-{j}"
                card["chapter_id"] = ch["id"]
            ch["cards"] = cards
            ch["card_diagnostics"] = stats
            ctx.emit(
                cards_range[0] + (cards_range[1] - cards_range[0]) * (i + 1) / max(n, 1),
                f"Flashcards {i + 1}/{n}",
                stage="generating_flashcards",
            )
        if timings is not None:
            timings["cards_s"] = time.time() - t
            timings["summaries_and_cards_s"] = timings.get("summaries_s", 0.0) + timings["cards_s"]
        return chapters

    def enrich(self, chapters: list[dict], sentences: list[dict], emb, progress=None, *,
               cfg: Config | None = None, cancel=None, stage_progress=None) -> list[dict]:
        """Legacy-compatible chapter enrichment; now performs summary and card passes."""
        def legacy_progress(fraction, message, stage=None):
            if progress is not None:
                progress(fraction, message)
            if stage_progress is not None and stage is not None:
                stage_progress(stage, fraction, message)

        ctx = _RunContext(progress=legacy_progress, cancel=cancel, stage_progress=None)
        return self._enrich(chapters, sentences, emb, ctx, cfg=cfg or self.cfg)

    # -- full run --------------------------------------------------------------
    def process(self, audio_path: str, progress=None, *, cfg=None, cancel=None,
                stage_progress=None) -> dict:
        run = self.for_config(cfg)
        eff_cfg = run.cfg
        ctx = _RunContext(progress, cancel, stage_progress)
        ctx.check_cancel()

        path = Path(audio_path)
        if not path.exists():
            raise ValueError(f"Audio file not found: {path}")
        if not path.is_file():
            raise ValueError(f"Audio path is not a file: {path}")
        try:
            with path.open("rb") as f:
                f.read(1)
        except OSError as exc:
            raise ValueError(f"Cannot read audio file: {path} ({exc})") from exc

        dur = audio_duration(path)
        if dur is None:
            raise ValueError(f"Unable to determine duration of audio file: {path}")
        if not math.isfinite(dur) or dur < 0:
            raise ValueError(f"Invalid audio duration for {path}: {dur!r}")
        if dur > eff_cfg.max_audio_minutes * 60:
            raise ValueError(
                f"Audio is {dur / 60:.1f} min; the limit is {eff_cfg.max_audio_minutes:.0f} min."
            )

        timings: dict[str, float] = {}
        t_total = time.time()
        ctx.emit(0.05, "Transcribing", stage="transcribing")
        t = time.time()
        chunks = asr_mod.transcribe(run.asr, str(path), eff_cfg)
        timings["asr_s"] = time.time() - t
        sentences = asr_mod.chunks_to_sentences(chunks)
        ctx.emit(0.45, "Transcribed audio", stage="transcribing")
        if not sentences:
            raise ValueError("No speech was detected in this recording.")

        ctx.check_cancel()
        ctx.emit(0.45, "Finding chapters", stage="chaptering")
        t = time.time()
        chapters, emb = run.chapter(sentences)
        timings["chaptering_s"] = time.time() - t
        ctx.emit(0.55, "Chapters found", stage="chaptering")

        run._enrich(chapters, sentences, emb, ctx, cfg=eff_cfg, timings=timings)
        ctx.check_cancel()
        ctx.emit(1.0, "Complete")
        timings["total_s"] = time.time() - t_total

        return {
            "audio": str(path),
            "duration_sec": dur,
            "chunks": chunks,
            "sentences": sentences,
            "chapters": chapters,
            "config": asdict(eff_cfg),
            "timings": timings,
            "models": run._model_ids(eff_cfg),
            "total_cards": sum(len(ch["cards"]) for ch in chapters),
        }

    def process_cached(self, transcript: dict, progress=None, *, cfg=None,
                       cancel=None, stage_progress=None) -> dict:
        """Skip ASR: reuse a transcript produced earlier (fast iteration on later stages)."""
        if not isinstance(transcript, Mapping):
            raise ValueError("Transcript must be a mapping containing 'sentences'.")
        run = self.for_config(cfg)
        eff_cfg = run.cfg
        ctx = _RunContext(progress, cancel, stage_progress)
        ctx.check_cancel()

        data = copy.deepcopy(dict(transcript))
        sentences = _validate_sentences(data.get("sentences"))
        dur = data.get("duration_sec")
        if dur is not None:
            if isinstance(dur, bool) or not isinstance(dur, (int, float)) or not math.isfinite(dur) or dur < 0:
                raise ValueError("Transcript 'duration_sec' must be a non-negative finite number.")
            if dur > eff_cfg.max_audio_minutes * 60:
                raise ValueError(
                    f"Audio is {dur / 60:.1f} min; the limit is {eff_cfg.max_audio_minutes:.0f} min."
                )
        data["sentences"] = sentences
        data.setdefault("chunks", [])

        timings: dict[str, float] = {}
        t_total = time.time()
        ctx.emit(0.45, "Finding chapters", stage="chaptering")
        t = time.time()
        chapters, emb = run.chapter(sentences)
        timings["chaptering_s"] = time.time() - t
        ctx.emit(0.55, "Chapters found", stage="chaptering")

        run._enrich(
            chapters, sentences, emb, ctx, cfg=eff_cfg,
            summary_range=(0.55, 0.75), cards_range=(0.75, 0.95), timings=timings,
        )
        ctx.check_cancel()
        ctx.emit(1.0, "Complete")
        timings["total_s"] = time.time() - t_total

        data.update({
            "chapters": chapters,
            "config": asdict(eff_cfg),
            "timings": timings,
            "models": run._model_ids(eff_cfg),
            "total_cards": sum(len(ch["cards"]) for ch in chapters),
        })
        return data

    def regenerate_cards(self, result: dict, *, cfg=None, filter_profile="standard",
                         cancel=None, stage_progress=None) -> dict:
        """Regenerate only cards and card diagnostics, leaving summaries/transcript intact."""
        if filter_profile not in ("standard", "relaxed"):
            raise ValueError(f"Unknown filter_profile: {filter_profile!r}")
        if not isinstance(result, Mapping):
            raise ValueError("Result must be a mapping containing 'sentences' and 'chapters'.")
        out = copy.deepcopy(dict(result))
        sentences = _validate_sentences(out.get("sentences"))
        out["sentences"] = sentences
        chapters = out.get("chapters")
        if not isinstance(chapters, (list, tuple)) or not chapters:
            raise ValueError("Result must contain a non-empty 'chapters' list.")

        eff_cfg = cfg if cfg is not None else _config_from_result(out, self.cfg)
        run = self.for_config(eff_cfg)
        ctx = _RunContext(progress=None, cancel=cancel, stage_progress=stage_progress)
        ctx.check_cancel()

        texts = [s["text"] for s in sentences]
        emb = chaptering.embed_texts(run.embedder, texts)
        embed_fn = lambda ts: chaptering.embed_texts(run.embedder, ts)  # noqa: E731

        t = time.time()
        ctx.emit(0.05, "Generating flashcards", stage="generating_flashcards")
        n = len(chapters)
        prev_end = -1
        for i, ch in enumerate(chapters):
            ctx.check_cancel()
            a, b = _resolve_chapter_span(ch, sentences, i, prev_end)
            prev_end = b
            cards, stats = flashcards.generate_cards_with_stats(
                run.flash, texts[a:b + 1], emb[a:b + 1], eff_cfg, embed_fn,
                filter_profile=filter_profile, cancel=ctx.cancel,
            )
            for j, card in enumerate(cards, start=1):
                card["id"] = f"{ch['id']}-{j}"
                card["chapter_id"] = ch["id"]
            ch["cards"] = cards
            ch["card_diagnostics"] = stats
            ctx.emit(
                0.05 + 0.90 * (i + 1) / max(n, 1),
                f"Flashcards {i + 1}/{n}",
                stage="generating_flashcards",
            )
        out["total_cards"] = sum(len(ch["cards"]) for ch in chapters)
        timings = dict(out.get("timings") or {})
        timings["cards_s"] = time.time() - t
        out["timings"] = timings
        out["config"] = asdict(eff_cfg)
        out.setdefault("models", run._model_ids(eff_cfg))
        ctx.check_cancel()
        ctx.emit(1.0, "Complete")
        return out
