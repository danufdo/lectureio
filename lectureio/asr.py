import re

from .config import Config
from .utils import pick_device, split_sentences

_TERMINAL = re.compile(r"[.!?][\"')\]]*$")


def load_asr(cfg: Config):
    from transformers import pipeline

    return pipeline(
        "automatic-speech-recognition",
        model=cfg.asr_model,
        device=pick_device(),
    )


def transcribe(asr, audio_path: str, cfg: Config) -> list[dict]:
    """Run Whisper with timestamps. Returns [{text, start, end}, ...] (seconds)."""
    gen_kwargs = {"task": "transcribe"}
    if cfg.language:
        gen_kwargs["language"] = cfg.language
    out = asr(
        audio_path,
        return_timestamps=True,
        chunk_length_s=cfg.chunk_length_s,
        stride_length_s=cfg.stride_length_s,
        generate_kwargs=gen_kwargs,
    )
    chunks: list[dict] = []
    last_end = 0.0
    for c in out.get("chunks", []):
        start, end = c["timestamp"]
        start = last_end if start is None else float(start)
        end = start + 5.0 if end is None else float(end)  # last chunk may lack an end time
        if end < start:
            end = start
        chunks.append({"text": c["text"].strip(), "start": start, "end": end})
        last_end = end
    return chunks


def chunks_to_sentences(chunks: list[dict]) -> list[dict]:
    """Split Whisper chunks into sentences, interpolating timestamps by character count.

    Fragments that do not end a sentence (chunk boundaries often fall mid-sentence)
    are merged with the following piece, capped so unpunctuated text cannot snowball.
    """
    raw: list[dict] = []
    for c in chunks:
        text = c["text"].strip()
        if not text:
            continue
        parts = split_sentences(text) or [text]
        total = sum(len(p) for p in parts) or 1
        span = c["end"] - c["start"]
        t = c["start"]
        for p in parts:
            dur = span * len(p) / total
            raw.append({"text": p, "start": t, "end": t + dur})
            t += dur

    merged: list[dict] = []
    for s in raw:
        if merged:
            prev = merged[-1]
            prev_words = len(prev["text"].split())
            too_short = len(s["text"].split()) < 3
            unfinished = not _TERMINAL.search(prev["text"]) and prev_words < 40
            if too_short or unfinished:
                prev["text"] += " " + s["text"]
                prev["end"] = s["end"]
                continue
        merged.append(dict(s))
    for s in merged:
        s["start"] = round(s["start"], 2)
        s["end"] = round(s["end"], 2)
    return merged
