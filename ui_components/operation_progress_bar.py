"""Progress feedback that centrally owns active-operation visibility."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QProgressBar


class OperationProgressBar(QProgressBar):
    """Synchronize the global Stop action with progress visibility."""

    def __init__(self, visibility_callback: Callable[[bool], None], parent=None) -> None:
        super().__init__(parent)
        self._visibility_callback = visibility_callback

    def showEvent(self, event) -> None:
        """Expose Stop whenever active-operation feedback becomes visible."""
        super().showEvent(event)
        self._visibility_callback(True)

    def hideEvent(self, event) -> None:
        """Hide Stop whenever active-operation feedback ends."""
        super().hideEvent(event)
        self._visibility_callback(False)

