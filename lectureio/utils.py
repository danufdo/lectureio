import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

_ABBREV_END = re.compile(
    r"\b(?:dr|mr|mrs|ms|prof|vs|etc|fig|eq|e\.g|i\.e|st|jr|sr|approx)\.?$",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"(?<=[.!?।。！？])\s+")


_ABBREV_START = re.compile(r"^(?:e\.g\.|i\.e\.)", re.IGNORECASE)

def split_sentences(text: str) -> list[str]:
    """Light-weight sentence splitter that also works for non-Latin scripts."""
    pieces = _SENTENCE_END.split(text.strip())
    out: list[str] = []
    for p in pieces:
        p = p.strip()
        if not p:
            continue
        if out and (_ABBREV_END.search(out[-1]) or _ABBREV_START.match(p)):
            out[-1] = out[-1] + " " + p
        else:
            out.append(p)
    return out


def fmt_time(seconds: float) -> str:
    seconds = int(round(max(0.0, seconds)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _finite_duration(value) -> float | None:
    try:
        d = float(value)
    except (TypeError, ValueError):
        return None
    return d if math.isfinite(d) and d >= 0 else None


def audio_duration(path: str | Path) -> float | None:
    """Duration in seconds, or None if it cannot be determined."""
    try:
        import soundfile as sf

        d = _finite_duration(sf.info(str(path)).duration)
        if d is not None:
            return d
    except Exception:
        pass
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        if res.returncode != 0:
            return None
        return _finite_duration(res.stdout.strip())
    except Exception:
        return None


def save_json(obj, path: str | Path) -> None:
    """Atomically write JSON via a temporary file in the same directory."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_json(path: str | Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pick_device() -> int:
    """HF pipeline device index: 0 for GPU if available, else -1 (CPU).

    Override with ``LECTUREIO_DEVICE=cpu|cuda|0|-1`` (or another CUDA device index).
    """
    env = os.environ.get("LECTUREIO_DEVICE")
    if env is not None:
        val = env.strip().lower()
        if val in ("cpu", "-1"):
            return -1
        if val in ("cuda", "gpu", "0"):
            return 0
        if val.lstrip("-").isdigit():
            return int(val)
    try:
        import torch

        return 0 if torch.cuda.is_available() else -1
    except Exception:
        return -1
