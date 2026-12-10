"""Two-line RAM/elapsed readout that shares the command bar with the Chunked Mode toggle."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy

from styles import chunked_generation_stylesheet
from ui_components.command_bar_constants import (
    CHUNKED_READOUT_COMPACT_SAMPLE_LINES, CHUNKED_READOUT_FONT_PX, CHUNKED_READOUT_PADDING_X,
    CHUNKED_READOUT_SAMPLE_LINES, CHUNKED_READOUT_TINY_SAMPLE_LINES, CHUNKED_READOUT_HEIGHT,
    CHUNKED_READOUT_TINY_PADDING_X,
    COMMAND_FONT_FAMILY,
)

READOUT_COLLAPSED_PROPERTY = "collapsed"


def _text_box_width(lines, padding=CHUNKED_READOUT_PADDING_X) -> int:
    """Return the frame width that fits the widest sample line."""
    font = QFont(COMMAND_FONT_FAMILY)
    font.setPixelSize(CHUNKED_READOUT_FONT_PX)
    metrics = QFontMetrics(font)
    return max(metrics.horizontalAdvance(line) for line in lines) + 2 * padding + 2


class ChunkedReadout(QFrame):
    """Show full, compact, tiny or no text depending on the width the command bar can spare.

    The bar's commands come first: the readout asks for its full width but accepts
    any width down to zero, so narrow windows never push buttons on top of each other.
    The full text always stays available as the tooltip.
    """

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ChunkedGeneration")
        self.setStyleSheet(chunked_generation_stylesheet())
        self.setFixedHeight(CHUNKED_READOUT_HEIGHT)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.full_width = _text_box_width(CHUNKED_READOUT_SAMPLE_LINES)
        self.compact_width = _text_box_width(CHUNKED_READOUT_COMPACT_SAMPLE_LINES)
        self.tiny_width = _text_box_width(CHUNKED_READOUT_TINY_SAMPLE_LINES, CHUNKED_READOUT_TINY_PADDING_X)
        self.setMaximumWidth(self.full_width)
        self.label = QLabel(self)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Open generation resource analysis")
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._full_text = ""
        self._compact_text = ""
        self._tiny_text = ""

    def sizeHint(self) -> QSize:
        return QSize(self.full_width, CHUNKED_READOUT_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, CHUNKED_READOUT_HEIGHT)

    def set_measurements(self, full_text: str, compact_text: str, tiny_text: str) -> None:
        """Store all renderings and show the widest one that fits the current width."""
        self._full_text = full_text
        self._compact_text = compact_text
        self._tiny_text = tiny_text
        self.setToolTip(full_text + "\nClick to analyze RAM and CPU history")
        self._refresh()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def displayed_text(self) -> str:
        return self.label.text()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self) -> None:
        width = self.width()
        collapsed = width < self.tiny_width
        if width >= self.full_width:
            text = self._full_text
        elif width >= self.compact_width:
            text = self._compact_text
        else:
            text = "" if collapsed else self._tiny_text
        if self.label.text() != text:
            self.label.setText(text)
        padding = CHUNKED_READOUT_TINY_PADDING_X if width < self.compact_width else CHUNKED_READOUT_PADDING_X
        rect = self.contentsRect().adjusted(padding, 0, -padding, 0)
        self.label.setGeometry(rect)
        self.label.setVisible(not collapsed)
        if bool(self.property(READOUT_COLLAPSED_PROPERTY)) != collapsed:
            self.setProperty(READOUT_COLLAPSED_PROPERTY, collapsed)
            self.style().unpolish(self)
            self.style().polish(self)
