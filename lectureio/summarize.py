from .config import Config
from .utils import pick_device, split_sentences


def load_summarizer(cfg: Config):
    from transformers import pipeline

    return pipeline("summarization", model=cfg.summarizer_model, device=pick_device())


def _n_tokens(summarizer, text: str) -> int:
    return len(summarizer.tokenizer(text, add_special_tokens=False)["input_ids"])


def chunk_by_tokens(summarizer, text: str, max_tokens: int) -> list[str]:
    """Group whole sentences into chunks that fit the model's input budget."""
    chunks, current, current_tokens = [], [], 0
    for sent in split_sentences(text) or [text]:
        t = _n_tokens(summarizer, sent)
        if current and current_tokens + t > max_tokens:
            chunks.append(" ".join(current))
            current, current_tokens = [], 0
        current.append(sent)
        current_tokens += t
    if current:
        chunks.append(" ".join(current))
    return chunks


def _run(summarizer, text: str, max_len: int, min_len: int) -> str:
    n = _n_tokens(summarizer, text)
    max_length = max(20, min(max_len, int(n * 0.6)))
    min_length = max(10, min(min_len, max_length - 5))
    out = summarizer(text, max_length=max_length, min_length=min_length, do_sample=False, truncation=True)
    return out[0]["summary_text"].strip()


def summarize_text(summarizer, text: str, cfg: Config) -> str:
    """Summarise a chapter; long chapters are chunked, then the partial summaries are merged."""
    if len(text.split()) < cfg.min_words_to_summarize:
        return text.strip()
    chunks = chunk_by_tokens(summarizer, text, cfg.summary_max_input_tokens)
    partials = [_run(summarizer, c, cfg.summary_max_len, cfg.summary_min_len) for c in chunks]
    if len(partials) == 1:
        return partials[0]
    merged = " ".join(partials)
    if _n_tokens(summarizer, merged) > int(cfg.summary_max_len * 1.5):
        return _run(summarizer, merged, cfg.summary_max_len, cfg.summary_min_len)
    return merged
