from .config import Config
from .utils import pick_device, split_sentences


def load_summarizer(cfg: Config):
    from transformers import pipeline

    return pipeline("summarization", model=cfg.summarizer_model, device=pick_device())


def _n_tokens(summarizer, text: str) -> int:
    tok = summarizer.tokenizer(text, add_special_tokens=False)
    ids = tok["input_ids"] if isinstance(tok, dict) else tok
    return len(ids)


def _hard_split(summarizer, text: str, max_tokens: int) -> list[str]:
    """Split a single oversized sentence into token-bounded pieces."""
    words = text.split()
    pieces: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join(current + [word])
        if current and _n_tokens(summarizer, candidate) > max_tokens:
            pieces.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
        # A single word (or token) cannot fit on its own: split by characters so that
        # both word-based and character-based tokenizers stay inside the budget.
        if current and _n_tokens(summarizer, " ".join(current)) > max_tokens:
            word = current[0]
            for i in range(0, len(word), max_tokens):
                pieces.append(word[i:i + max_tokens])
            current = []
    if current:
        pieces.append(" ".join(current))
    return [p for p in pieces if p]


def chunk_by_tokens(summarizer, text: str, max_tokens: int) -> list[str]:
    """Group whole sentences into chunks that fit the model's input budget.

    Sentences longer than ``max_tokens`` are hard-split first so no oversized chunk
    is ever passed to the model.
    """
    max_tokens = max(1, int(max_tokens))
    pieces: list[str] = []
    for sent in split_sentences(text) or ([text] if text.strip() else []):
        if _n_tokens(summarizer, sent) > max_tokens:
            pieces.extend(_hard_split(summarizer, sent, max_tokens))
        else:
            pieces.append(sent)

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for piece in pieces:
        t = _n_tokens(summarizer, piece)
        if current and current_tokens + t > max_tokens:
            chunks.append(" ".join(current))
            current, current_tokens = [], 0
        current.append(piece)
        current_tokens += t
    if current:
        chunks.append(" ".join(current))
    return chunks


def _run(summarizer, text: str, max_len: int, min_len: int) -> str:
    n = max(1, _n_tokens(summarizer, text))
    max_length = max(2, min(max_len, int(n * 0.6)))
    min_length = max(1, min(min_len, max_length - 1))
    out = summarizer(text, max_length=max_length, min_length=min_length, do_sample=False, truncation=True)
    return out[0]["summary_text"].strip()


def _group_within_budget(summarizer, texts: list[str], budget: int) -> list[list[str]]:
    """Partition ``texts`` into groups whose token count stays within ``budget``."""
    groups: list[list[str]] = []
    current: list[str] = []
    current_tokens = 0
    for text in texts:
        t = _n_tokens(summarizer, text)
        if t > budget:
            if current:
                groups.append(current)
                current, current_tokens = [], 0
            groups.extend([[p] for p in chunk_by_tokens(summarizer, text, budget)])
            continue
        if current and current_tokens + t > budget:
            groups.append(current)
            current, current_tokens = [], 0
        current.append(text)
        current_tokens += t
    if current:
        groups.append(current)
    return groups


def _merge_partials(summarizer, partials: list[str], cfg: Config) -> str:
    """Recursively merge partial summaries in token-bounded groups.

    Every model call receives at most ``cfg.summary_max_input_tokens`` tokens. If the
    model does not shrink its output, stop rather than looping forever, and return all
    partials (never silently dropping later partial summaries).
    """
    if len(partials) == 1:
        return partials[0]
    budget = max(1, int(cfg.summary_max_input_tokens))
    current = list(partials)
    for _ in range(8):
        groups = _group_within_budget(summarizer, current, budget)
        merged = [
            _run(summarizer, " ".join(g), cfg.summary_max_len, cfg.summary_min_len)
            for g in groups
        ]
        if len(merged) == 1:
            return merged[0]
        before = sum(_n_tokens(summarizer, p) for p in current)
        after = sum(_n_tokens(summarizer, p) for p in merged)
        if len(merged) >= len(current) or after >= before:
            return " ".join(current)
        current = merged
    return " ".join(current)


def summarize_text(summarizer, text: str, cfg: Config) -> str:
    """Summarise a chapter; long chapters are chunked, then the partial summaries are merged."""
    if len(text.split()) < cfg.min_words_to_summarize:
        return text.strip()
    chunks = chunk_by_tokens(summarizer, text, max(1, int(cfg.summary_max_input_tokens)))
    if not chunks:
        return text.strip()
    partials = [_run(summarizer, c, cfg.summary_max_len, cfg.summary_min_len) for c in chunks]
    return _merge_partials(summarizer, partials, cfg)
