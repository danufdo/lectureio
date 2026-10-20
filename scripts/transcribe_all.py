"""Transcribe every audio file in data/audio once and cache sentences + timestamps in outputs/.

Later stages (chapter tuning, ROUGE, WER) read this cache so Whisper never has to re-run.

    python scripts/transcribe_all.py --audio-dir data/audio --out outputs [--language english]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lectureio.config import Config  # noqa: E402
from lectureio.pipeline import LectureIO  # noqa: E402
from lectureio.utils import save_json  # noqa: E402

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".mp4", ".webm"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio-dir", default="data/audio")
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--language", default=None, help="e.g. english, sinhala, tamil (default: auto)")
    ap.add_argument("--model", default="openai/whisper-small")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    # Offline transcription: no free-tier duration cap here.
    engine = LectureIO(Config(asr_model=args.model, language=args.language, max_audio_minutes=10_000))
    files = sorted(p for p in Path(args.audio_dir).iterdir() if p.suffix.lower() in AUDIO_EXT)
    if not files:
        sys.exit(f"No audio files found in {args.audio_dir}")
    for p in files:
        target = Path(args.out) / f"{p.stem}.json"
        if target.exists() and not args.force:
            print(f"skip {p.name} (cached)")
            continue
        print(f"transcribing {p.name} ...")
        save_json(engine.transcribe(str(p)), target)
        print(f"  -> {target}")


if __name__ == "__main__":
    main()
