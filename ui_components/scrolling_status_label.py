from __future__ import annotations

from PySide6.QtCore import Signal, QSize, Qt, QTimer
from PySide6.QtGui import QCursor, QResizeEvent
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from ui_components.scrolling_status_constants import (
    SCROLL_INTERVAL_MS,
    SCROLL_STEP_PX,
    SCROLL_WRAP_GAP_PX,
    STATUS_LABEL_DEFAULT_WIDTH,
    STATUS_LABEL_HEIGHT,
)


class ScrollingStatusLabel(QWidget):
    """Display short status text normally and scroll overflowing text continuously."""

    messageChanged = Signal(str)

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = QLabel(self)
        self._offset = 0
        self._timer = QTimer(self)
        self._timer.setInterval(SCROLL_INTERVAL_MS)
        self._timer.timeout.connect(self._advance)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(STATUS_LABEL_HEIGHT)
        self.setText(text)

    def setText(self, text: str) -> None:
        """Set displayed text and restart overflow scrolling."""
        normalized = str(text)
        changed = normalized != self._label.text()
        self._label.setText(normalized)
        self._label.setToolTip(normalized)
        self._label.adjustSize()
        self._offset = 0
        self._sync_scroll_state()
        if changed:
            self.messageChanged.emit(normalized)

    def text(self) -> str:
        """Return the complete unscrolled status text."""
        return self._label.text()

    def setTextStyleSheet(self, style: str) -> None:
        """Apply text styling to the moving label."""
        self._label.setStyleSheet(style)
        self._label.adjustSize()
        self._sync_scroll_state()

    def setTextInteractionFlags(self, flags: Qt.TextInteractionFlag) -> None:
        """Set selection behavior on the moving text label."""
        self._label.setTextInteractionFlags(flags)

    def setFocusPolicy(self, policy: Qt.FocusPolicy) -> None:
        """Apply focus behavior to both viewport and text label."""
        super().setFocusPolicy(policy)
        if hasattr(self, "_label"):
            self._label.setFocusPolicy(policy)

    def setCursor(self, cursor: QCursor | Qt.CursorShape) -> None:
        """Apply the cursor to both viewport and text label."""
        super().setCursor(cursor)
        if hasattr(self, "_label"):
            self._label.setCursor(cursor)

    def sizeHint(self) -> QSize:
        """Return a compact expanding status-bar size hint."""
        return QSize(STATUS_LABEL_DEFAULT_WIDTH, STATUS_LABEL_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        """Allow the status viewport to shrink without moving adjacent controls."""
        return QSize(0, STATUS_LABEL_HEIGHT)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Re-evaluate scrolling when the available status width changes."""
        super().resizeEvent(event)
        self._sync_scroll_state()

    def _sync_scroll_state(self) -> None:
        if self._label.width() > self.width() and self.width() > 0:
            self._timer.start()
            self._place_label()
            return
        self._offset = 0
        self._timer.stop()
        self._place_label()

    def _advance(self) -> None:
        if self._label.width() <= self.width():
            self._sync_scroll_state()
            return
        self._offset -= SCROLL_STEP_PX
        if self._offset + self._label.width() < 0:
            self._offset = self.width() + SCROLL_WRAP_GAP_PX
        self._place_label()

    def _place_label(self) -> None:
        y = max((self.height() - self._label.height()) // 2, 0)
        self._label.move(self._offset, y)
