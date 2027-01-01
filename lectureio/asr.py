import math
import re

from .config import Config
from .utils import audio_duration, pick_device, split_sentences

_TERMINAL = re.compile(r"[.!?।。！？][\"')\]]*\s*$")


def load_asr(cfg: Config):
    from transformers import pipeline

    return pipeline(
        "automatic-speech-recognition",
        model=cfg.asr_model,
        device=pick_device(),
    )


def _parse_timestamp(ts) -> tuple[float | None, float | None]:
    if isinstance(ts, dict):
        return ts.get("start"), ts.get("end")
    if isinstance(ts, (list, tuple)) and len(ts) >= 2:
        return ts[0], ts[1]
    return None, None


def transcribe(asr, audio_path: str, cfg: Config) -> list[dict]:
    """Run Whisper with timestamps. Returns monotonic [{text, start, end}, ...] (seconds)."""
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
    duration = audio_duration(audio_path)
    if duration is not None:
        duration = float(duration) if math.isfinite(duration) and duration >= 0 else None

    chunks: list[dict] = []
    last_end = 0.0
    for c in out.get("chunks", []):
        start_raw, end_raw = _parse_timestamp(c.get("timestamp"))
        start = last_end if start_raw is None else float(start_raw)
        if end_raw is None:
            end = start + 5.0
        else:
            end = float(end_raw)
        # Never overlap the previous chunk; missing timestamps continue where it ended.
        start = max(last_end, start, 0.0)
        end = max(start, end)
        if duration is not None:
            end = min(end, max(start, duration))
        chunks.append({"text": str(c.get("text", "")).strip(), "start": start, "end": end})
        last_end = end
    return chunks


def chunks_to_sentences(chunks: list[dict]) -> list[dict]:
    """Split Whisper chunks into sentences, interpolating timestamps by character count.

    An unfinished fragment (no terminal punctuation) is merged with the next piece as
    long as the combined sentence stays within a hard word cap; complete sentences are
    never merged just because they are short.
    """
    raw: list[dict] = []
    for c in chunks:
        text = str(c["text"]).strip()
        if not text:
            continue
        parts = split_sentences(text) or [text]
        total = sum(len(p) for p in parts) or 1
        span = max(0.0, float(c["end"]) - float(c["start"]))
        t = float(c["start"])
        for p in parts:
            dur = span * len(p) / total
            raw.append({"text": p, "start": t, "end": t + dur})
            t += dur

    hard_word_cap = 40
    merged: list[dict] = []
    for s in raw:
        if merged:
            prev = merged[-1]
            prev_words = len(prev["text"].split())
            unfinished = not _TERMINAL.search(prev["text"])
            combined_words = prev_words + len(s["text"].split())
            if unfinished and combined_words <= hard_word_cap:
                prev["text"] += " " + s["text"]
                prev["end"] = s["end"]
                continue
        merged.append(dict(s))

    last_end = 0.0
    for s in merged:
        s["start"] = round(max(s["start"], last_end), 2)
        s["end"] = round(max(s["end"], s["start"]), 2)
        last_end = s["end"]
    return merged
