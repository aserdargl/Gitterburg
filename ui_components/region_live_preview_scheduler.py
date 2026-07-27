from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QTimer

from ui_components.region_live_preview_constants import (
    REGION_LIVE_PREVIEW_INTERVAL_MS,
    REGION_LIVE_PREVIEW_MODE,
    REGION_LOCAL_LIVE_KEY,
)

TimerFactory = Callable[[object], QTimer]
RegionPreviewCallback = Callable[[], None]


class RegionLivePreviewScheduler:
    """Schedules per-region live preview generation timers."""

    def __init__(self, timer_factory: TimerFactory = QTimer) -> None:
        self._timer_factory = timer_factory
        self._timers: dict[int, QTimer] = {}

    def schedule(
        self,
        parent: object,
        control: dict[str, Any],
        current_mode: str,
        callback: RegionPreviewCallback,
    ) -> None:
        """Schedule a region preview callback when local live preview is active."""
        if not self._should_schedule(control, current_mode):
            return
        timer = self._timer_for(parent, control, callback)
        timer.start()

    def cancel_all(self) -> bool:
        """Cancel every queued local Region Studio preview."""
        timers = tuple(self._timers.values())
        for timer in timers:
            timer.stop()
        self._timers.clear()
        return bool(timers)

    def _should_schedule(self, control: dict[str, Any], current_mode: str) -> bool:
        live_button = control.get(REGION_LOCAL_LIVE_KEY)
        return bool(live_button is not None and live_button.isChecked() and current_mode == REGION_LIVE_PREVIEW_MODE)

    def _timer_for(
        self, parent: object, control: dict[str, Any], callback: RegionPreviewCallback
    ) -> QTimer:
        key = id(control)
        if key not in self._timers:
            self._timers[key] = self._build_timer(parent, callback)
        return self._timers[key]

    def _build_timer(self, parent: object, callback: RegionPreviewCallback) -> QTimer:
        timer = self._timer_factory(parent)
        timer.setSingleShot(True)
        timer.setInterval(REGION_LIVE_PREVIEW_INTERVAL_MS)
        timer.timeout.connect(callback)
        return timer
