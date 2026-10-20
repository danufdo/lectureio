"""Run the full pipeline on one recording (or on a cached transcript) and export results.

    python scripts/run_pipeline.py --audio data/audio/lecture01.mp3
    python scripts/run_pipeline.py --cached outputs/lecture01.json   # skips ASR
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lectureio.config import Config  # noqa: E402
from lectureio.export import cards_to_anki_csv  # noqa: E402
from lectureio.pipeline import LectureIO  # noqa: E402
from lectureio.utils import fmt_time, load_json, save_json  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--audio")
    g.add_argument("--cached")
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--language", default=None)
    ap.add_argument("--alpha", type=float, default=0.5)
    ap.add_argument("--window", type=int, default=6)
    ap.add_argument("--min-chapter-sentences", type=int, default=8)
    ap.add_argument("--summarizer", default="sshleifer/distilbart-cnn-12-6")
    args = ap.parse_args()

    cfg = Config(
        language=args.language, alpha=args.alpha, window=args.window,
        min_chapter_sentences=args.min_chapter_sentences, summarizer_model=args.summarizer,
        max_audio_minutes=10_000,
    )
    engine = LectureIO(cfg)
    if args.audio:
        stem = Path(args.audio).stem
        result = engine.process(args.audio)
    else:
        stem = Path(args.cached).stem
        result = engine.process_cached(load_json(args.cached))

    out = Path(args.out)
    save_json(result, out / f"{stem}.full.json")
    n = cards_to_anki_csv(result["chapters"], out / f"{stem}.anki.csv")
    print(f"{len(result['chapters'])} chapters, {n} flashcards -> {out}/")
    for ch in result["chapters"]:
        print(f"[{fmt_time(ch['start'])}] Chapter {ch['id']}: {ch['summary'][:100]}")


if __name__ == "__main__":
    main()
