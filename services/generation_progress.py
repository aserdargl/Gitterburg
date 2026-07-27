"""Thread-safe generation progress reporting contracts."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import Protocol

from services.generation_progress_parser import generation_stage_percent


@dataclass(frozen=True)
class GenerationProgress:
    """Current user-facing generation stage and completion percentage."""

    stage: str
    percent: int


class GenerationProgressReader(Protocol):
    """Reads the current generation stage."""

    def current_stage(self) -> str:
        """Return the current generation stage."""
        ...

    def current_progress(self) -> GenerationProgress:
        """Return the current generation stage and percentage."""
        ...


class GenerationProgressReporter(GenerationProgressReader):
    """Stores generation-stage text for one composed generation service."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._stage = ""
        self._percent = 0
        self._prefix = ""

    def set_stage(self, stage: str) -> None:
        """Record a generation stage using the active optional prefix."""
        with self._lock:
            self._stage = self._stage_text(stage)
            self._percent = generation_stage_percent(stage)

    def current_stage(self) -> str:
        """Return the most recently recorded stage."""
        with self._lock:
            return self._stage

    def current_progress(self) -> GenerationProgress:
        """Return an atomic snapshot of the current stage and percentage."""
        with self._lock:
            return GenerationProgress(self._stage, self._percent)

    def set_progress(self, stage: str, percent: int) -> None:
        """Record an explicit stage and percentage."""
        with self._lock:
            self._stage = self._stage_text(stage)
            self._percent = min(max(int(percent), 0), 100)

    def set_prefix(self, prefix: str) -> None:
        """Apply a prefix to subsequently reported stages."""
        with self._lock:
            self._prefix = str(prefix or "").strip()

    def clear_prefix(self) -> None:
        """Clear the prefix used for subsequently reported stages."""
        with self._lock:
            self._prefix = ""

    def _stage_text(self, stage: str) -> str:
        stage_text = str(stage)
        if not self._prefix or stage_text.startswith(self._prefix):
            return stage_text
        return f"{self._prefix} | {stage_text}"


DEFAULT_GENERATION_PROGRESS = GenerationProgressReporter()
