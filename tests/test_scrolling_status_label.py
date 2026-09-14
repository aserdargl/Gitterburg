from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QEnterEvent

from ui_components.scrolling_status_label import ScrollingStatusLabel


class ScrollingStatusLabelTest(unittest.TestCase):
    """Regression checks for the yellow status-bar marquee."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the shared offscreen Qt application."""
        cls.app = QApplication.instance() or QApplication([])

    def test_long_text_moves_and_keeps_complete_text(self) -> None:
        """Overflowing metrics must scroll without truncating the source text."""
        text = "Hybrid metrics " * 20
        label = ScrollingStatusLabel(text)
        label.resize(100, 22)
        label.show()
        self.app.processEvents()
        label.leaveEvent(QEvent(QEvent.Type.Leave))
        before = label._label.x()
        label._advance()
        self.assertLess(label._label.x(), before)
        self.assertEqual(text, label.text())

    def test_short_text_does_not_scroll(self) -> None:
        """Normal short status messages must remain stationary."""
        label = ScrollingStatusLabel("Ready")
        label.resize(300, 22)
        label.show()
        self.app.processEvents()
        label._advance()
        self.assertEqual(0, label._label.x())

    def test_hover_freezes_text_and_leave_resumes(self) -> None:
        """Mouse selection must not chase a moving label."""
        label = ScrollingStatusLabel("Long status message " * 20)
        label.resize(100, 22)
        label._advance()
        before = label._label.x()
        label.enterEvent(QEnterEvent(QPointF(), QPointF(), QPointF()))
        label._advance()
        self.assertEqual(before, label._label.x())
        self.assertFalse(label._timer.isActive())
        label.leaveEvent(QEvent(QEvent.Type.Leave))
        self.assertTrue(label._timer.isActive())

    def test_selection_survives_repeated_message_and_style_updates(self) -> None:
        """Repeated status updates must not clear selection or restart motion."""
        label = ScrollingStatusLabel("Long status message " * 20)
        label.resize(100, 22)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label._label.setSelection(0, 4)
        label.setText(label.text())
        label.setTextStyleSheet("color: green;")
        label.leaveEvent(QEvent(QEvent.Type.Leave))
        before = label._label.x()
        label._advance()
        self.assertEqual("Long", label._label.selectedText())
        self.assertEqual(before, label._label.x())
        self.assertFalse(label._timer.isActive())


if __name__ == "__main__":
    unittest.main()
