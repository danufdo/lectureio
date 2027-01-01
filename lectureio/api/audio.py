"""Safe upload streaming, extension/size validation, and ffmpeg normalization."""

from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path

from fastapi import UploadFile

logger = logging.getLogger("lectureio.api.audio")

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {".wav", ".mp3", ".m4a", ".mp4", ".webm", ".ogg", ".opus", ".flac", ".aac"}
)
_MAX_FILENAME_LEN = 160
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_CHUNK_SIZE = 1024 * 1024

MEDIA_TYPES: dict[str, str] = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}


class AudioValidationError(ValueError):
    """User-safe validation failure with the HTTP status to report."""

    status_code = 400


class UnsupportedExtensionError(AudioValidationError):
    status_code = 415


class UploadTooLargeError(AudioValidationError):
    status_code = 413


class InvalidAudioError(AudioValidationError):
    status_code = 400


def safe_display_filename(filename: str | None) -> str:
    """Basename only, bounded length, no control characters or path separators."""
    name = _CONTROL_CHARS.sub("", str(filename or "")).replace("\\", "/")
    name = name.rsplit("/", 1)[-1].strip()
    if not name or name in {".", ".."}:
        return "upload"
    if len(name) > _MAX_FILENAME_LEN:
        suffix = Path(name).suffix[:16]
        stem = name[: max(1, _MAX_FILENAME_LEN - len(suffix))]
        name = stem + suffix
    return name


def media_type_for(path: Path) -> str:
    return MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


async def save_upload(
    upload: UploadFile,
    job_dir: Path,
    max_bytes: int,
) -> tuple[Path, str, int]:
    """Stream upload to ``job_dir/upload<ext>`` with a hard byte cap.

    Raises ``UnsupportedExtensionError`` (415), ``UploadTooLargeError`` (413),
    or ``InvalidAudioError`` (400). Partial files are removed on any failure.
    """
    display_name = safe_display_filename(upload.filename)
    ext = Path(display_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedExtensionError(
            "Unsupported file extension "
            f"'{ext or '(none)'}' for '{display_name}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    job_dir.mkdir(parents=True, exist_ok=True)
    destination = job_dir / f"upload{ext}"
    written = 0
    try:
        with destination.open("wb") as out:
            while True:
                chunk = await upload.read(_CHUNK_SIZE)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise UploadTooLargeError(
                        f"Upload exceeds the {max_bytes / (1024 * 1024):.0f} MB limit."
                    )
                out.write(chunk)
        if written == 0:
            raise InvalidAudioError("Uploaded file is empty.")
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()
    return destination, display_name, written


def probe_duration(path: str | Path) -> float | None:
    """Best-effort duration probe via soundfile, then ffprobe."""
    try:
        import soundfile as sf

        duration = float(sf.info(str(path)).duration)
        if duration > 0:
            return duration
    except Exception:
        pass
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=nw=1:nk=1", str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode == 0:
            duration = float(result.stdout.strip())
            if duration > 0:
                return duration
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def validate_duration(duration: float | None, max_audio_minutes: float, *, strict: bool = True) -> float:
    """Enforce duration cap; in strict mode undetermined duration is rejected."""
    if duration is None or duration <= 0:
        if strict:
            raise InvalidAudioError("Could not determine audio duration; please upload a valid audio file.")
        return 0.0
    limit_sec = max_audio_minutes * 60.0
    if duration > limit_sec:
        raise InvalidAudioError(
            f"Audio is {duration / 60.0:.1f} min; the limit is {max_audio_minutes:.0f} min."
        )
    return float(duration)


def normalize_audio(
    src: Path,
    dst: Path,
    *,
    timeout_sec: float = 900.0,
) -> None:
    """Convert uploaded media to 16 kHz mono PCM WAV using ffmpeg (no shell)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-i", str(src),
        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
        str(dst),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired:
        dst.unlink(missing_ok=True)
        raise InvalidAudioError("Audio conversion timed out; please try a shorter file.") from None
    except OSError:
        dst.unlink(missing_ok=True)
        raise InvalidAudioError("Audio conversion is unavailable on this server.") from None
    if result.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
        dst.unlink(missing_ok=True)
        logger.warning("ffmpeg failed for %s: %s", src.name, result.stderr.strip()[:500])
        raise InvalidAudioError("Could not decode this audio file; please try a valid WAV, MP3, or M4A.")
