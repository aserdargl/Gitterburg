from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


Clock = Callable[[], float]
LogWriter = Callable[[str], None]


@dataclass(frozen=True)
class RequestPerformance:
    """Measured browser API request stages."""

    path: str
    status: int
    handler_ms: float
    serialization_ms: float
    write_ms: float
    response_bytes: int

    @property
    def total_ms(self) -> float:
        """Return measured server time before the socket finishes."""
        return self.handler_ms + self.serialization_ms + self.write_ms

    def log_line(self) -> str:
        """Return a compact machine-readable slow-request record."""
        return (
            f"path={self.path} status={self.status} total_ms={self.total_ms:.1f} "
            f"handler_ms={self.handler_ms:.1f} serialize_ms={self.serialization_ms:.1f} "
            f"write_ms={self.write_ms:.1f} bytes={self.response_bytes}"
        )


class ApiPerformanceMonitor:
    """Measure API stages and persist only requests above the injected budget."""

    def __init__(self, clock: Clock, writer: LogWriter, slow_request_ms: float) -> None:
        self._clock = clock
        self._writer = writer
        self._slow_request_ms = slow_request_ms

    def start(self) -> float:
        """Capture a monotonic stage start value."""
        return self._clock()

    def elapsed_ms(self, started: float) -> float:
        """Return elapsed milliseconds from an earlier start value."""
        return (self._clock() - started) * 1000.0

    def record(self, performance: RequestPerformance) -> None:
        """Persist one request only when it exceeds the configured threshold."""
        if performance.total_ms >= self._slow_request_ms:
            self._writer(performance.log_line())


def file_log_writer(path: Path) -> LogWriter:
    """Build an append-only line writer for the injected performance path."""
    def write(line: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with path.open("a", encoding="utf-8") as stream:
            stream.write(f"timestamp={timestamp} {line}\n")

    return write
