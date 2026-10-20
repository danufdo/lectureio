import json
import re
import subprocess
from pathlib import Path

_ABBREV_END = re.compile(r"\b(dr|mr|mrs|ms|prof|vs|etc|fig|eq|e\.g|i\.e)\.$", re.IGNORECASE)


def split_sentences(text: str) -> list[str]:
    """Light-weight sentence splitter that also works for non-Latin scripts."""
    pieces = re.split(r"(?<=[.!?])\s+(?=[^a-z\s])", text.strip())
    out: list[str] = []
    for p in pieces:
        p = p.strip()
        if not p:
            continue
        if out and _ABBREV_END.search(out[-1]):
            out[-1] = out[-1] + " " + p
        else:
            out.append(p)
    return out


def fmt_time(seconds: float) -> str:
    seconds = int(round(max(0.0, seconds)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def audio_duration(path: str | Path) -> float | None:
    """Duration in seconds, or None if it cannot be determined."""
    try:
        import soundfile as sf

        return float(sf.info(str(path)).duration)
    except Exception:
        pass
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        return float(res.stdout.strip())
    except Exception:
        return None


def save_json(obj, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def load_json(path: str | Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pick_device() -> int:
    """HF pipeline device index: 0 for GPU if available, else -1 (CPU)."""
    try:
        import torch

        return 0 if torch.cuda.is_available() else -1
    except Exception:
        return -1
