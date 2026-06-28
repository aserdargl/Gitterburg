from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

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


if __name__ == "__main__":
    unittest.main()

