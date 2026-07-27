"""Thread-safe elapsed-time aggregation for one generation request."""

from __future__ import annotations

from contextlib import contextmanager
from threading import Lock
from time import perf_counter
from typing import Iterator


class GenerationPhaseProfiler:
    """Collect cumulative seconds and numeric counters by profile key."""

    def __init__(self) -> None:
        self._values: dict[str, float] = {}
        self._lock = Lock()

    @contextmanager
    def measure(self, key: str) -> Iterator[None]:
        """Accumulate elapsed wall time under *key*."""
        started = perf_counter()
        try:
            yield
        finally:
            self.add(key, perf_counter() - started)

    def add(self, key: str, value: float) -> None:
        """Add a numeric value to one profile key."""
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + float(value)

    def set(self, key: str, value: float) -> None:
        """Set one numeric profile value."""
        with self._lock:
            self._values[key] = float(value)

    def snapshot(self) -> dict[str, float]:
        """Return an immutable snapshot suitable for model profiling."""
        with self._lock:
            return dict(self._values)

