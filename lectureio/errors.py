"""Core exceptions raised by the LectureIO pipeline."""


class PipelineCancelledError(Exception):
    """Raised when cooperative cancellation is requested during a pipeline run."""
