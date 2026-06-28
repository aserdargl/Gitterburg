from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTextEdit

from ui_components.status_message_dialog import StatusMessageDialog


class StatusMessageDialogTest(unittest.TestCase):
    """Regression checks for complete status-message display."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the shared offscreen Qt application."""
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_preserves_complete_message(self) -> None:
        """The old scrolling-bar truncation path must not affect dialog text."""
        message = "Detailed generation result " * 40
        dialog = StatusMessageDialog(message)
        view = dialog.findChild(QTextEdit)
        self.assertIsNotNone(view)
        self.assertEqual(message, view.toPlainText())
        self.assertTrue(view.isReadOnly())

    def test_dialog_places_each_status_section_on_its_own_line(self) -> None:
        """The full-message dialog must not retain the yellow bar's inline layout."""
        message = "Model: Gyroid | Density: 30% | Academic record: Operation=Normal"
        dialog = StatusMessageDialog(message)

        self.assertEqual(
            "Model: Gyroid\nDensity: 30%\nAcademic record: Operation=Normal",
            dialog.message_view.toPlainText(),
        )

    def test_dialog_removes_empty_legacy_sections(self) -> None:
        """Repeated separators must not recreate blank legacy rows."""
        dialog = StatusMessageDialog("Model: Gyroid |  | Equation: F=0")

        self.assertEqual("Model: Gyroid\nEquation: F=0", dialog.message_view.toPlainText())


if __name__ == "__main__":
    unittest.main()
