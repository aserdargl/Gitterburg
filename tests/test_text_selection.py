"""Regression coverage for unconditional application text selection."""

import os
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTextEdit

from ui_components.text_selection import install_text_selection
from ui_components.text_selection_constants import SELECTABLE_TEXT_FLAGS


class TextSelectionTests(unittest.TestCase):
    """Check existing labels, late dialogs, copying, and removed state."""

    @classmethod
    def setUpClass(cls):
        """Create the shared Qt application."""
        cls.app = QApplication.instance() or QApplication([])

    def test_existing_label_keeps_link_behavior(self):
        """Installation must preserve links while enabling selection."""
        label = QLabel("Existing message")
        install_text_selection(self.app)
        label.show()
        self.app.processEvents()
        self.assertTrue(label.textInteractionFlags() & Qt.LinksAccessibleByMouse)
        self.assertEqual(label.textInteractionFlags() & SELECTABLE_TEXT_FLAGS, SELECTABLE_TEXT_FLAGS)
        label.close()

    def test_late_warning_and_details_are_selectable(self):
        """Native message boxes created after startup must inherit selection."""
        install_text_selection(self.app)
        box = QMessageBox(QMessageBox.Warning, "Warning", "Warning text")
        box.setInformativeText("More information")
        box.setDetailedText("Diagnostic details")
        box.show()
        self.app.processEvents()
        widgets = [box, *box.findChildren(QLabel), *box.findChildren(QTextEdit)]
        for widget in widgets:
            self.assertEqual(widget.textInteractionFlags() & SELECTABLE_TEXT_FLAGS, SELECTABLE_TEXT_FLAGS)
        box.close()

    def test_mouse_drag_selects_late_label(self):
        """A label created after installation must support real mouse selection."""
        install_text_selection(self.app)
        label = QLabel("Copy this warning message")
        label.resize(320, 40)
        label.show()
        self.app.processEvents()
        start = label.rect().topLeft()
        start.setY(label.height() // 2)
        end = start + label.rect().topRight()
        QTest.mousePress(label, Qt.LeftButton, pos=start)
        QTest.mouseMove(label, end)
        QTest.mouseRelease(label, Qt.LeftButton, pos=end)
        self.assertEqual(label.selectedText(), label.text())
        label.close()

    def test_removed_setting_cannot_disable_selection(self):
        """The old checkbox, handler, and default state must stay removed."""
        for name in ("appearance_theme_mixin.py", "main_window_state.py"):
            source = Path("ui_components", name).read_text(encoding="utf-8")
            for legacy in ("text_selection_enabled", "text_select_checkbox", "_on_text_selection_toggled", "Allow mouse text selection"):
                self.assertNotIn(legacy, source)

