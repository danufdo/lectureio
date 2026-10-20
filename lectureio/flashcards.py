"""Flashcard generation with flan-t5 plus quality filters.

Two-step generation (question first, then an answer grounded in the same passage) is
more reliable than asking a small model for a Q/A pair in one go. The filters below are
what turn raw model output into something that can plausibly clear an 85% human pass rate.
"""

import re

import numpy as np

from .config import Config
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


def load_flashcard_model(cfg: Config):
    from transformers import pipeline

    return pipeline("text2text-generation", model=cfg.flashcard_model, device=pick_device())


def content_tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


def answer_support(answer: str, context: str) -> float:
    """Fraction of the answer's content words that appear in the source passage."""
    a = content_tokens(answer)
    if not a:
        return 0.0
    ctx = set(content_tokens(context))
    return sum(t in ctx for t in a) / len(a)


def pick_context_windows(sent_texts: list[str], sent_emb, n: int, span: int = 3) -> list[str]:
    """Choose up to n non-overlapping passages, favouring sentences closest to the chapter centroid."""
    if not sent_texts or n <= 0:
        return []
    count = len(sent_texts)
    if sent_emb is None:
        picks = sorted(set(np.linspace(0, count - 1, min(n, count), dtype=int).tolist()))
    else:
        emb = np.asarray(sent_emb)
        scores = emb @ emb.mean(axis=0)
        picks = []
        for i in np.argsort(-scores):
            if any(abs(int(i) - j) < span for j in picks):
                continue
            picks.append(int(i))
            if len(picks) >= n:
                break
        picks.sort()
    windows = []
    for i in picks:
        a, b = max(0, i - 1), min(count, i + span - 1)
        windows.append(" ".join(sent_texts[a:b]))
    return windows


def _jaccard(a: str, b: str) -> float:
    sa, sb = set(content_tokens(a)), set(content_tokens(b))
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def filter_cards(cards: list[dict], cfg: Config, embed_fn=None, limit: int | None = None) -> list[dict]:
    """Drop malformed, ungrounded and near-duplicate cards, then keep the best `limit`."""
    valid = []
    for c in cards:
        q, a = c["question"].strip(), c["answer"].strip()
        if not q.endswith("?"):
            continue
        if not (5 <= len(q.split()) <= 30) or not (1 <= len(a.split()) <= 60):
            continue
        if _jaccard(q, a) > 0.8:  # answer just repeats the question
            continue
        support = answer_support(a, c["context"])
        if support < cfg.min_answer_support:
            continue
        valid.append({**c, "question": q, "answer": a, "support": round(support, 3)})

    valid.sort(key=lambda c: -c["support"])
    kept: list[dict] = []
    kept_vecs: list[np.ndarray] = []
    for c in valid:
        if embed_fn is not None:
            vec = np.asarray(embed_fn([c["question"]])[0])
            if any(float(vec @ v) > cfg.dedup_threshold for v in kept_vecs):
                continue
            kept_vecs.append(vec)
        elif any(_jaccard(c["question"], k["question"]) > 0.7 for k in kept):
            continue
        kept.append(c)
        if limit is not None and len(kept) >= limit:
            break
    return kept


def generate_cards(gen, sent_texts: list[str], sent_emb, cfg: Config, embed_fn=None) -> list[dict]:
    n_candidates = cfg.cards_per_chapter * cfg.candidate_multiplier
    candidates = []
    for ctx in pick_context_windows(sent_texts, sent_emb, n_candidates):
        q = gen(Q_PROMPT.format(ctx=ctx), max_new_tokens=48, num_beams=4)[0]["generated_text"]
        a = gen(A_PROMPT.format(ctx=ctx, q=q.strip()), max_new_tokens=64, num_beams=4)[0]["generated_text"]
        candidates.append({"question": q, "answer": a, "context": ctx})
    return filter_cards(candidates, cfg, embed_fn, limit=cfg.cards_per_chapter)
