"""Flashcard generation with flan-t5 plus quality filters.

Two-step generation (question first, then an answer grounded in the same passage) is
more reliable than asking a small model for a Q/A pair in one go. The filters below are
what turn raw model output into something that can plausibly clear an 85% human pass rate.
"""

import re
import unicodedata
from collections.abc import Mapping

import numpy as np

from .config import Config
from .errors import PipelineCancelledError
from .utils import pick_device

Q_PROMPT = (
    "Write one clear study question that can be answered from the passage below. "
    "The question must not contain its own answer.\n\nPassage: {ctx}\n\nQuestion:"
)
A_PROMPT = (
    "Answer the question using only the passage. Reply in one short sentence.\n\n"
    "Passage: {ctx}\n\nQuestion: {q}\n\nAnswer:"
)

STOPWORDS = set(
    "a an the and or but of in on at to for from by with as is are was were be been being it its this that "
    "these those i you he she we they them his her our their not no so if then than there here do does did "
    "can could will would should may might have has had".split()
)

_EMBED_BATCH = 128


def load_flashcard_model(cfg: Config):
    from transformers import pipeline

    return pipeline("text2text-generation", model=cfg.flashcard_model, device=pick_device())


def content_tokens(text: str) -> list[str]:
    """Unicode-aware content words, excluding English stopwords."""
    return [t for t in _words(text) if t not in STOPWORDS]


def _words(text: str) -> list[str]:
    """Unicode-aware words: keep letters, digits and combining marks together."""
    out: list[str] = []
    current: list[str] = []
    for ch in text.casefold():
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "N", "M"):  # letter, digit, combining mark
            current.append(ch)
        elif current:
            out.append("".join(current))
            current = []
    if current:
        out.append("".join(current))
    return out


def answer_support(answer: str, context: str) -> float:
    """Fraction of the answer's content words that appear in the source passage.

    For stopword-only answers (e.g. "No.") fall back to lexical overlap over the raw
    answer tokens so a grounded negation is not unconditionally scored zero.
    """
    a = content_tokens(answer)
    if a:
        ctx = set(content_tokens(context))
        return sum(t in ctx for t in a) / len(a)
    raw = _words(answer)
    if not raw:
        return 0.0
    ctx_raw = set(_words(context))
    overlap = sum(t in ctx_raw for t in raw) / len(raw)
    if overlap > 0:
        return overlap
    # Final fallback for very short answers whose tokens are stopwords but appear as text.
    ans = " ".join(raw)
    ctx_text = " ".join(_words(context))
    return 1.0 if ans and ans in ctx_text else 0.0


def pick_context_windows(
    sent_texts: list[str], sent_emb, n: int, span: int = 3, *, allow_overlap: bool = False,
) -> list[str]:
    """Choose up to n passages, favouring sentences closest to the chapter centroid.

    By default passages do not overlap (preserving legacy behaviour). With
    ``allow_overlap=True`` more candidate windows are produced for bounded retries.
    Duplicate context strings are always removed.
    """
    if not sent_texts or n <= 0:
        return []
    count = len(sent_texts)
    span = max(1, int(span))
    picks: list[int] = []
    if sent_emb is None:
        picks = sorted(set(np.linspace(0, count - 1, min(n, count), dtype=int).tolist()))
    else:
        emb = np.asarray(sent_emb)
        scores = emb @ emb.mean(axis=0)
        if allow_overlap:
            picks = [int(i) for i in np.argsort(-scores, kind="stable")]
        else:
            for i in np.argsort(-scores, kind="stable"):
                if any(abs(int(i) - j) < span for j in picks):
                    continue
                picks.append(int(i))
                if len(picks) >= n:
                    break
            picks.sort()

    windows: list[str] = []
    seen: set[str] = set()
    if not allow_overlap:
        for i in picks:
            a, b = max(0, i - 1), min(count, i + span - 1)
            w = " ".join(sent_texts[a:b])
            if w and w not in seen:
                seen.add(w)
                windows.append(w)
        return windows

    # Overlapping retry: try the primary window around each ranked centre first, then
    # shifted variants until we have n distinct passages.
    offsets = (0, -1, 1, -2, 2)
    for delta in offsets:
        for i in picks:
            a = max(0, min(count - 1, i - 1 + delta))
            b = min(count, a + span)
            a = max(0, b - span)
            if b <= a:
                continue
            w = " ".join(sent_texts[a:b])
            if not w or w in seen:
                continue
            seen.add(w)
            windows.append(w)
            if len(windows) >= n:
                return windows
    return windows


def _jaccard(a: str, b: str) -> float:
    sa, sb = set(content_tokens(a)), set(content_tokens(b))
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def _format_limits(cfg: Config, filter_profile: str) -> tuple[int, int, int, int]:
    if filter_profile == "relaxed":
        # Non-grounding format limits only: min_answer_support and dedup are unchanged.
        return (
            3,
            max(int(cfg.max_question_words), 40),
            max(1, min(int(cfg.min_answer_words), 1)),
            max(int(cfg.max_answer_words), 80),
        )
    return (
        max(1, int(cfg.min_question_words)),
        max(1, int(cfg.max_question_words)),
        max(1, int(cfg.min_answer_words)),
        max(1, int(cfg.max_answer_words)),
    )


def _embed_batch(embed_fn, texts: list[str], batch_size: int = _EMBED_BATCH) -> list[np.ndarray] | None:
    """Embed all candidate questions in batches (one vector per input string)."""
    if embed_fn is None or not texts:
        return None
    out: list[np.ndarray] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        try:
            vecs = embed_fn(batch)
        except TypeError:
            # Legacy callables accepting a single string only.
            return [np.asarray(embed_fn(t), dtype=float) for t in texts]
        arr = np.asarray(vecs, dtype=float)
        if arr.ndim == 1 and len(batch) == 1:
            arr = arr.reshape(1, -1)
        if arr.shape[0] != len(batch):
            raise ValueError("embed_fn returned a different number of vectors than prompts")
        out.extend(arr)
    return out


def filter_cards_with_stats(
    cards: list[dict], cfg: Config, embed_fn=None, limit: int | None = None, *,
    filter_profile: str = "standard",
) -> tuple[list[dict], dict]:
    """Filter candidate cards and return ``(kept, stats)``.

    ``stats`` contains ``{candidates, kept, rejected, filter_profile, attempts}``.
    """
    min_q, max_q, min_a, max_a = _format_limits(cfg, filter_profile)
    rejected: dict[str, int] = {}
    valid: list[dict] = []

    def reject(reason: str) -> None:
        rejected[reason] = rejected.get(reason, 0) + 1

    for c in cards:
        if not isinstance(c, Mapping):
            reject("malformed")
            continue
        q_raw, a_raw, ctx_raw = c.get("question"), c.get("answer"), c.get("context")
        if not isinstance(q_raw, str) or not isinstance(a_raw, str) or not isinstance(ctx_raw, str):
            reject("malformed")
            continue
        q, a, ctx = q_raw.strip(), a_raw.strip(), ctx_raw.strip()
        if not q.endswith("?"):
            reject("format")
            continue
        q_words, a_words = len(_words(q)), len(_words(a))
        if not (min_q <= q_words <= max_q) or not (min_a <= a_words <= max_a):
            reject("format")
            continue
        if _jaccard(q, a) > 0.8:  # answer just repeats the question
            reject("question_repeat")
            continue
        support = answer_support(a, ctx)
        if support < cfg.min_answer_support:
            reject("low_support")
            continue
        valid.append({
            **c,
            "question": q,
            "answer": a,
            "context": ctx,
            "support": round(support, 3),
            "filter_profile": filter_profile,
        })

    valid.sort(key=lambda c: -c["support"])
    vectors = _embed_batch(embed_fn, [c["question"] for c in valid])
    kept: list[dict] = []
    kept_vecs: list[np.ndarray] = []
    for i, c in enumerate(valid):
        if vectors is not None:
            vec = vectors[i]
            if any(float(vec @ v) > cfg.dedup_threshold for v in kept_vecs):
                reject("duplicate")
                continue
            kept_vecs.append(vec)
        elif any(_jaccard(c["question"], k["question"]) > 0.7 for k in kept):
            reject("duplicate")
            continue
        kept.append(c)
        if limit is not None and len(kept) >= limit:
            break

    stats = {
        "candidates": len(cards),
        "kept": len(kept),
        "rejected": rejected,
        "filter_profile": filter_profile,
        "attempts": 1,
    }
    return kept, stats


def filter_cards(cards: list[dict], cfg: Config, embed_fn=None, limit: int | None = None) -> list[dict]:
    """Drop malformed, ungrounded and near-duplicate cards, then keep the best `limit`."""
    return filter_cards_with_stats(cards, cfg, embed_fn, limit, filter_profile="standard")[0]


def _extract_texts(out, expected: int | None = None) -> list[str]:
    """Normalise HF text2text pipeline output for a batch of prompts."""
    if isinstance(out, Mapping):
        out = [out]
    if not isinstance(out, (list, tuple)):
        raise ValueError(f"Unexpected model output type: {type(out).__name__}")
    texts: list[str] = []
    for item in out:
        if isinstance(item, Mapping):
            text = item.get("generated_text", "")
            if isinstance(text, list):  # conversational / multi-turn shape
                text = text[-1].get("content", "") if text and isinstance(text[-1], Mapping) else ""
        elif isinstance(item, str):
            text = item
        else:
            raise ValueError(f"Unexpected model output item: {type(item).__name__}")
        texts.append(str(text).strip() if text is not None else "")
    if expected is not None and len(texts) != expected:
        raise ValueError(f"Model returned {len(texts)} outputs for {expected} prompts")
    return texts


def _run_batch(gen, prompts: list[str], **kwargs) -> list[str]:
    """Run a text2text model on a list of prompts, falling back only for interface mismatch."""
    try:
        out = gen(prompts, **kwargs)
    except (TypeError, AttributeError):
        # Custom test callables that only accept a single string prompt. The failed
        # batch call produced no outputs, so per-prompt calls have no duplicate effects.
        return [_extract_texts(gen(p, **kwargs), None)[0] for p in prompts]
    return _extract_texts(out, len(prompts))


def _check_cancel(cancel) -> None:
    if cancel is not None and cancel():
        raise PipelineCancelledError("Pipeline cancelled.")


def _generate_candidates(gen, windows: list[str], cancel=None) -> list[dict]:
    """Generate question batch first, then grounded answer batch from those questions."""
    if not windows:
        return []
    _check_cancel(cancel)
    q_prompts = [Q_PROMPT.format(ctx=w) for w in windows]
    questions = _run_batch(gen, q_prompts, max_new_tokens=48, num_beams=4)
    _check_cancel(cancel)
    a_prompts = [A_PROMPT.format(ctx=w, q=q) for w, q in zip(windows, questions)]
    answers = _run_batch(gen, a_prompts, max_new_tokens=64, num_beams=4)
    _check_cancel(cancel)
    return [
        {"question": q, "answer": a, "context": w}
        for w, q, a in zip(windows, questions, answers)
    ]


def _merge_stats(first: dict, second: dict, *, attempts: int, profile: str) -> dict:
    rejected = dict(first.get("rejected", {}))
    for reason, count in second.get("rejected", {}).items():
        rejected[reason] = rejected.get(reason, 0) + count
    return {
        "candidates": first.get("candidates", 0) + second.get("candidates", 0),
        "kept": second.get("kept", 0),
        "rejected": rejected,
        "filter_profile": profile,
        "attempts": attempts,
    }


def generate_cards_with_stats(
    gen, sent_texts: list[str], sent_emb, cfg: Config, embed_fn=None, *,
    filter_profile: str = "standard", cancel=None,
) -> tuple[list[dict], dict]:
    """Generate and filter flashcards; retries once with wider format windows if none survive.

    The retry keeps ``cfg.min_answer_support`` and dedup intact; only format limits and
    context-window selection are relaxed. Never fabricates cards.
    """
    if filter_profile not in ("standard", "relaxed"):
        raise ValueError(f"Unknown filter_profile: {filter_profile!r}")
    n_candidates = max(1, int(cfg.cards_per_chapter) * int(cfg.candidate_multiplier))
    windows = pick_context_windows(sent_texts, sent_emb, n_candidates)
    candidates = _generate_candidates(gen, windows, cancel)
    kept, stats = filter_cards_with_stats(
        candidates, cfg, embed_fn, limit=cfg.cards_per_chapter, filter_profile=filter_profile
    )
    if kept or filter_profile != "standard":
        return kept, stats

    # Bounded zero-card retry: more (overlapping) windows, relaxed non-grounding limits.
    retry_n = min(max(4 * n_candidates, min(len(sent_texts), 12)), 32)
    retry_windows = pick_context_windows(sent_texts, sent_emb, retry_n, allow_overlap=True)
    retry_candidates = _generate_candidates(gen, retry_windows, cancel)
    retry_kept, retry_stats = filter_cards_with_stats(
        retry_candidates, cfg, embed_fn, limit=cfg.cards_per_chapter, filter_profile="relaxed"
    )
    return retry_kept, _merge_stats(stats, retry_stats, attempts=2, profile="relaxed")


def generate_cards(gen, sent_texts: list[str], sent_emb, cfg: Config, embed_fn=None, **kwargs) -> list[dict]:
    """Legacy list-returning API for flashcard generation."""
    return generate_cards_with_stats(gen, sent_texts, sent_emb, cfg, embed_fn, **kwargs)[0]
