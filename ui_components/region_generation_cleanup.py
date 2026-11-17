from __future__ import annotations

import logging

from collections.abc import Callable

from PySide6.QtWidgets import QApplication

from ui_components.region_generation_state_constants import (
    REGION_GENERATION_RESET_VALUES,
    REGION_GENERATION_TEMP_DIR_ATTR,
    REGION_GENERATION_WATCHDOG_ATTR,
)


logger = logging.getLogger(__name__)

QObjectValidator = Callable[[object], bool]
RestoreCursor = Callable[[], None]


class RegionGenerationCleanup:
    """Restores Region Studio UI state after an async generation process."""

    def __init__(self, restore_cursor: RestoreCursor = QApplication.restoreOverrideCursor) -> None:
        self._restore_cursor = restore_cursor

    def cleanup(self, app: object, busy_buttons: list[object], qobject_is_valid: QObjectValidator) -> None:
        """Restore buttons, cursor, watchdog, temp files, and generation state."""
        receiver = getattr(app, "_region_chunk_receiver", None)
        if receiver is not None:
            receiver.finish()
            app._region_chunk_receiver = None
        self._enable_buttons(busy_buttons, qobject_is_valid)
        self._restore_cursor_safely()
        temp_dir = getattr(app, REGION_GENERATION_TEMP_DIR_ATTR, None)
        self._stop_watchdog(getattr(app, REGION_GENERATION_WATCHDOG_ATTR, None), qobject_is_valid)
        self._reset_state(app)
        self._cleanup_temp_dir(temp_dir)

    def _enable_buttons(self, buttons: list[object], qobject_is_valid: QObjectValidator) -> None:
        for button in buttons:
            if button is not None and qobject_is_valid(button):
                button.setEnabled(True)

    def _restore_cursor_safely(self) -> None:
        try:
            self._restore_cursor()
        except Exception:
            logger.debug('Cursor cleanup failed', exc_info=True)

    def _stop_watchdog(self, watchdog: object | None, qobject_is_valid: QObjectValidator) -> None:
        if watchdog is not None and qobject_is_valid(watchdog):
            watchdog.stop()
            watchdog.deleteLater()

    def _reset_state(self, app: object) -> None:
        for name, value in REGION_GENERATION_RESET_VALUES:
            setattr(app, name, value)

    def _cleanup_temp_dir(self, temp_dir: object | None) -> None:
        if temp_dir is not None:
            temp_dir.cleanup()
