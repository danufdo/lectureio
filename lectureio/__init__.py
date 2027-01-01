"""LectureIO: audio -> chaptered transcript, chapter summaries, flashcards."""

from .config import Config
from .errors import PipelineCancelledError
from .models import ModelRegistry
from .pipeline import LectureIO

__version__ = "0.1.0"
__all__ = ["Config", "LectureIO", "ModelRegistry", "PipelineCancelledError", "__version__"]
