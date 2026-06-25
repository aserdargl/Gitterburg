from __future__ import annotations

import os
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTextEdit

from ui_components.message_dialogs import _apply_text_selection

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class MessageDialogTests(unittest.TestCase):
    """Regression tests for copyable app message dialogs."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create a Qt application for dialog widget checks."""
        cls.app = QApplication.instance() or QApplication([])

    def test_message_box_children_are_selectable(self) -> None:
        """Message dialog text widgets must be selectable for copy/paste."""
        box = QMessageBox()
        box.setText("Headline")
        box.setInformativeText("Informative error")
        box.setDetailedText("Traceback details")
        _apply_text_selection(box)
        flags = Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        self.assertEqual(flags, box.textInteractionFlags())
        for widget in [*box.findChildren(QLabel), *box.findChildren(QTextEdit)]:
            self.assertTrue(widget.textInteractionFlags() & flags)


if __name__ == "__main__":
    unittest.main()
