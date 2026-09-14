from __future__ import annotations

import os
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTextEdit

from ui_components.message_dialogs import (
    _apply_text_selection,
    _combined_message_text,
    _create_selectable_error_dialog,
)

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
        self.assertEqual(flags, box.textInteractionFlags() & flags)
        for widget in [*box.findChildren(QLabel), *box.findChildren(QTextEdit)]:
            self.assertTrue(widget.textInteractionFlags() & flags)

    def test_custom_strut_validation_uses_shared_warning_box(self) -> None:
        """Validation failures must retain selectable message text."""
        source = Path("ui_components/custom_strut_editor_dialog.py").read_text(encoding="utf-8")
        self.assertIn("show_warning_box(dialog, CUSTOM_STRUT_INVALID_TITLE, result.message)", source)
        self.assertNotIn("QMessageBox.warning", source)

    def test_error_dialog_combines_all_text_into_one_selection(self) -> None:
        """Error content must form one contiguous selectable text block."""
        text = _combined_message_text("Headline", "Reason", "Traceback details")
        self.assertEqual("Headline\n\nReason\n\nTraceback details", text)

    def test_error_dialog_uses_one_selectable_text_widget(self) -> None:
        """Error dialogs must not split text across separate selectable widgets."""
        dialog, text_widget = _create_selectable_error_dialog(None, "Error", "All error text")
        text_widget.selectAll()
        self.assertEqual("All error text", text_widget.toPlainText())
        self.assertEqual(1, len(dialog.findChildren(QTextEdit)))
        self.assertEqual("All error text", text_widget.textCursor().selectedText())


if __name__ == "__main__":
    unittest.main()
