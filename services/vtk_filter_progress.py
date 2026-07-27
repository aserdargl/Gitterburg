"""Bridge VTK progress events to cancellation and application progress."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class VtkFilterProgressObserver:
    """Observe one VTK filter without coupling it to the application UI."""

    def __init__(
        self,
        cancel_check: Callable[[], bool] | None,
        progress_reporter: Callable[[float], None] | None,
    ) -> None:
        self._cancel_check = cancel_check
        self._progress_reporter = progress_reporter
        self.cancelled = False

    def __call__(self, caller: Any, _event: str) -> None:
        """Forward progress and request a native abort when cancelled."""
        self.cancelled = bool(self._cancel_check and self._cancel_check())
        if self.cancelled:
            caller.AbortExecuteOn()
        if self._progress_reporter is not None:
            self._progress_reporter(float(caller.GetProgress()))

