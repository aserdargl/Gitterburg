"""Regression coverage for unconditional application text selection."""

import os
import unittest
import pytest
from source_behavior_fixtures import clean_widgets as clean_widgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox, QTextEdit

from ui_components.text_selection import install_text_selection
from ui_components.text_selection_constants import SELECTABLE_TEXT_FLAGS


@pytest.mark.usefixtures("clean_widgets")
class TextSelectionTests(unittest.TestCase):
    """Check existing labels, late dialogs, copying, and removed state."""

    @classmethod
    def setUpClass(cls):
        """Create the shared Qt application."""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from ui_components.text_selection_constants import TEXT_SELECTION_FILTER_ATTRIBUTE
        self._filter_attribute = TEXT_SELECTION_FILTER_ATTRIBUTE
        self._previous_filter = getattr(self.app, self._filter_attribute, None)

    def tearDown(self):
        event_filter = getattr(self.app, self._filter_attribute, None)
        if self._previous_filter is None and event_filter is not None:
            self.app.removeEventFilter(event_filter)
            delattr(self.app, self._filter_attribute)
            event_filter.deleteLater()

    def test_existing_label_keeps_link_behavior(self):
        """Installation must preserve links while enabling selection."""
        label = QLabel("Existing message")
        install_text_selection(self.app)
        label.show()
        self.app.processEvents()
        self.assertTrue(label.textInteractionFlags() & Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.assertEqual(label.textInteractionFlags() & SELECTABLE_TEXT_FLAGS, SELECTABLE_TEXT_FLAGS)
        label.close()

    def test_late_warning_and_details_are_selectable(self):
        """Native message boxes created after startup must inherit selection."""
        install_text_selection(self.app)
        box = QMessageBox(QMessageBox.Icon.Warning, "Warning", "Warning text")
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
        QTest.mousePress(label, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(label, end)
        QTest.mouseRelease(label, Qt.MouseButton.LeftButton, pos=end)
        self.assertEqual(label.selectedText(), label.text())
        label.close()

    def test_removed_setting_cannot_disable_selection(self):
        from ui_components.main_window_state import MainWindowInitialState
        from ui_components.appearance_theme_mixin import AppearanceThemeMixin
        self.assertFalse(hasattr(MainWindowInitialState(), "text_selection_enabled"))
        self.assertFalse(hasattr(AppearanceThemeMixin, "_on_text_selection_toggled"))
        label = QLabel("Always selectable")
        install_text_selection(self.app)
        label.show()
        self.app.processEvents()
        self.assertEqual(label.textInteractionFlags() & SELECTABLE_TEXT_FLAGS, SELECTABLE_TEXT_FLAGS)

