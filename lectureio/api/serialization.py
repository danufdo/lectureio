"""Conversion from raw pipeline results to public schemas and download files."""

from __future__ import annotations

import csv
import json
import logging
import os
from pathlib import Path
from typing import Any

from .schemas import (
    CardDiagnostics,
    ChapterResult,
    Flashcard,
    JobResult,
    JobSettings,
    Sentence,
)

logger = logging.getLogger("lectureio.api.serialization")


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _models_from_raw(raw: dict[str, Any]) -> dict[str, str]:
    models = raw.get("models")
    if isinstance(models, dict) and models:
        return {str(k): str(v) for k, v in models.items()}
    cfg = raw.get("config")
    if isinstance(cfg, dict):
        mapping = {
            "asr": "asr_model",
            "embedder": "embed_model",
            "summarizer": "summarizer_model",
            "flashcards": "flashcard_model",
        }
        found = {key: str(cfg[src]) for key, src in mapping.items() if cfg.get(src)}
        if found:
            return found
    return {}


def _diagnostics_from_raw(diag: Any, default_profile: str) -> CardDiagnostics | None:
    if not isinstance(diag, dict):
        return None
    rejected_raw = diag.get("rejected") or {}
    rejected = (
        {str(k): _to_int(v) for k, v in rejected_raw.items()}
        if isinstance(rejected_raw, dict)
        else {}
    )
    return CardDiagnostics(
        candidates=_to_int(diag.get("candidates")),
        kept=_to_int(diag.get("kept")),
        rejected=rejected,
        filter_profile=str(diag.get("filter_profile") or default_profile),
        attempts=max(1, _to_int(diag.get("attempts"), 1)),
    )


def raw_result_to_public(raw: dict[str, Any], settings: JobSettings) -> JobResult:
    """Build the public JobResult from a saved raw pipeline result."""
    sentences_raw = raw.get("sentences") or []
    sentences = [
        Sentence(
            text=str(item.get("text", "")) if isinstance(item, dict) else str(item),
            start=_to_float(item.get("start")) if isinstance(item, dict) else 0.0,
            end=_to_float(item.get("end")) if isinstance(item, dict) else 0.0,
        )
        for item in sentences_raw
    ]

    chapters: list[ChapterResult] = []
    for idx, ch in enumerate(raw.get("chapters") or []):
        if not isinstance(ch, dict):
            continue
        chapter_id = _to_int(ch.get("id"), idx + 1)
        first = _to_int(ch.get("first_sentence"), -1)
        last = _to_int(ch.get("last_sentence"), -1)
        start = ch.get("start")
        end = ch.get("end")
        if start is None and 0 <= first < len(sentences):
            start = sentences[first].start
        if end is None and 0 <= last < len(sentences):
            end = sentences[last].end
        text = ch.get("text")
        if text is None and 0 <= first <= last < len(sentences):
            text = " ".join(s.text for s in sentences[first : last + 1])
        diag = _diagnostics_from_raw(ch.get("card_diagnostics"), "standard")
        default_profile = diag.filter_profile if diag else "standard"

        cards: list[Flashcard] = []
        for card_idx, card in enumerate(ch.get("cards") or [], start=1):
            if not isinstance(card, dict):
                continue
            cards.append(
                Flashcard(
                    id=f"{chapter_id}-{card_idx}",
                    chapter_id=chapter_id,
                    question=str(card.get("question", "")),
                    answer=str(card.get("answer", "")),
                    context=str(card.get("context") or ""),
                    support=_to_float(card.get("support")),
                    filter_profile=str(card.get("filter_profile") or default_profile),
                )
            )
        chapters.append(
            ChapterResult(
                id=chapter_id,
                start=_to_float(start),
                end=_to_float(end),
                text=str(text or ""),
                summary=str(ch.get("summary") or ""),
                cards=cards,
                card_diagnostics=diag,
            )
        )

    duration = _to_float(raw.get("duration_sec"))
    if duration <= 0 and sentences:
        duration = max(s.end for s in sentences)
    timings_raw = raw.get("timings") or {}
    timings = (
        {str(k): _to_float(v) for k, v in timings_raw.items() if isinstance(v, (int, float))}
        if isinstance(timings_raw, dict)
        else {}
    )
    return JobResult(
        duration_sec=duration,
        transcript=sentences,
        chapters=chapters,
        models=_models_from_raw(raw),
        timings=timings,
        settings=settings.model_copy(deep=True),
        total_cards=sum(len(ch.cards) for ch in chapters),
    )


def _fmt_time(seconds: float) -> str:
    try:
        from lectureio.utils import fmt_time

        return fmt_time(seconds)
    except Exception:
        total = int(round(max(0.0, seconds)))
        hours, rem = divmod(total, 3600)
        minutes, secs = divmod(rem, 60)
        return f"{hours:d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def write_anki_csv(chapters: list[dict[str, Any]] | list[ChapterResult], path: Path) -> int:
    """Write a headerless Anki CSV using the project exporter convention."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        from lectureio.export import cards_to_anki_csv

        dict_chapters = [
            ch.model_dump() if isinstance(ch, ChapterResult) else ch for ch in chapters
        ]
        count = cards_to_anki_csv(dict_chapters, tmp)
    except Exception:
        logger.debug("Falling back to local Anki CSV writer", exc_info=True)
        count = 0
        with tmp.open("w", newline="", encoding="utf-8") as out:
            writer = csv.writer(out)
            for ch in chapters:
                data = ch.model_dump() if isinstance(ch, ChapterResult) else ch
                chapter_id = data.get("id", 1)
                for card in data.get("cards") or []:
                    writer.writerow(
                        [card.get("question", ""), card.get("answer", ""), f"LectureIO chapter_{chapter_id}"]
                    )
                    count += 1
    os.replace(tmp, path)
    return count


def write_transcript_txt(
    sentences: list[dict[str, Any]] | list[Sentence], path: Path
) -> str:
    lines: list[str] = []
    for item in sentences:
        data = item.model_dump() if isinstance(item, Sentence) else item
        start = _to_float(data.get("start"))
        end = _to_float(data.get("end"))
        text = str(data.get("text", ""))
        lines.append(f"[{_fmt_time(start)} - {_fmt_time(end)}] {text}")
    content = "\n".join(lines) + ("\n" if lines else "")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)
    return content


def write_raw_json(raw: dict[str, Any], path: Path) -> None:
    """Atomically persist the full raw pipeline result."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
