"""Lightweight fakes shared by core unit tests (no model downloads)."""

import hashlib

import numpy as np

from lectureio.flashcards import A_PROMPT, Q_PROMPT


class FakeTokenizer:
    """Word-based tokenizer (or char-based for budget-stress tests)."""

    def __init__(self, mode="word"):
        self.mode = mode

    def __call__(self, text, add_special_tokens=False):
        ids = list(text) if self.mode == "char" else text.split()
        return {"input_ids": ids}


class FakeSummarizer:
    """Summarizer that enforces its token budget and records every model call."""

    def __init__(self, tokenizer=None, shrink=True):
        self.tokenizer = tokenizer or FakeTokenizer()
        self.shrink = shrink
        self.calls: list[str] = []

    def __call__(self, text, **kwargs):
        self.calls.append(text)
        n = len(self.tokenizer(text)["input_ids"])
        assert n <= kwargs.get("max_length", n) + 200  # sanity: kwargs well-formed
        words = text.split()
        if self.shrink:
            summary = " ".join(words[:3]) if len(words) > 3 else text
            if not summary.endswith("."):
                summary += "."
            return [{"summary_text": summary}]
        return [{"summary_text": text}]


class FakeEmbedder:
    """Deterministic hashed bag-of-words embeddings; records every encode batch."""

    def __init__(self, dim=16):
        self.dim = dim
        self.calls: list[list[str]] = []

    def encode(self, texts, **kwargs):
        self.calls.append(list(texts))
        rows = np.zeros((len(texts), self.dim), dtype=float)
        for i, text in enumerate(texts):
            for token in text.casefold().split():
                # Stable across Python processes (hash() is randomized per process).
                h = int(hashlib.blake2b(token.encode(), digest_size=8).hexdigest(), 16) % self.dim
                rows[i, h] += 1.0
            norm = np.linalg.norm(rows[i])
            if norm:
                rows[i] /= norm
        return rows


class FakeFlashModel:
    """HF-shaped text2text fake: list input -> list[{'generated_text': ...}].

    Set ``list_capable=False`` to simulate a legacy single-prompt callable.
    """

    def __init__(self, qa_pairs=None, list_capable=True):
        self.qa_pairs = qa_pairs or []
        self.list_capable = list_capable
        self.calls: list = []

    def _answer_for(self, prompt):
        if prompt.startswith(Q_PROMPT.split("\n")[0]):
            ctx = prompt.split("Passage: ", 1)[-1].split("\n\nQuestion:", 1)[0]
            for q, a, c in self.qa_pairs:
                if c == ctx or c in ctx:
                    return q
            # grounded fallback: ask about a concrete token from context
            words = [w for w in ctx.split() if w.isalpha()]
            topic = words[0] if words else "topic"
            return f"What does this passage explain about {topic}?"
        if prompt.startswith(A_PROMPT.split("\n")[0]):
            ctx = prompt.split("Passage: ", 1)[-1].split("\n\nQuestion: ", 1)[0]
            question = ""
            if "\n\nQuestion: " in prompt:
                question = prompt.split("\n\nQuestion: ", 1)[1].split("\n\nAnswer:", 1)[0]
            for q, a, c in self.qa_pairs:
                if (ctx.endswith(c) or c in ctx) and (question == q or f"Question: {q}" in prompt):
                    return a
            # grounded fallback: return a short answer drawn from context words
            words = [w for w in ctx.replace(".", "").split() if w.lower() not in {"the","a","an","and","or","to","of","in","is","it","this","that"}]
            return " ".join(words[:8]) + "."
        return "Generated text."

    def __call__(self, prompts, **kwargs):
        self.calls.append(prompts)
        if isinstance(prompts, list):
            if not self.list_capable:
                raise AttributeError("'str' object has no attribute 'format'")
            return [{"generated_text": self._answer_for(p)} for p in prompts]
        return [{"generated_text": self._answer_for(prompts)}]


class GroundedFlash:
    """Batch-capable fake flashcard model producing grounded Q/A pairs from any passage."""

    def __init__(self, list_capable=True):
        self.list_capable = list_capable
        self.calls: list = []

    def _one(self, prompt):
        if "Write one clear study question" in prompt:
            ctx = prompt.split("Passage: ", 1)[1].split("\n\nQuestion:", 1)[0]
            import re
            m = re.search(r"\bnumber (\d+)\b", ctx)
            num = m.group(1) if m else "0"
            return f"What does sentence number {num} explain about this lecture topic?"
        ctx = prompt.split("Passage: ", 1)[1].split("\n\nQuestion: ", 1)[0]
        return " ".join(ctx.split()[:8]) + "."

    def __call__(self, prompts, **kwargs):
        self.calls.append(prompts)
        if isinstance(prompts, list):
            if not self.list_capable:
                raise AttributeError("'list' object has no attribute 'format'")
            return [{"generated_text": self._one(p)} for p in prompts]
        return [{"generated_text": self._one(prompts)}]


class FakeASR:
    """Configurable ASR callable returning ``{'chunks': [...]}``."""

    def __init__(self, chunks, duration=None):
        self.chunks = chunks
        self.duration = duration
        self.calls = []

    def __call__(self, audio_path, **kwargs):
        self.calls.append((audio_path, kwargs))
        return {"chunks": self.chunks}


def make_sentences(n, *, start=0.0, step=4.0, topic="Alpha"):
    return [
        {"text": f"{topic} sentence number {i} explains an important concept.",
         "start": start + i * step, "end": start + (i + 1) * step}
        for i in range(n)
    ]


def make_qa_for_sentences(sentences):
    return [
        (f"What does sentence number {i} explain in this lecture?",
         f"It explains an important {sentences[i]['text'].split()[0]} concept.",
         sentences[i]["text"])
        for i in range(len(sentences))
    ]
