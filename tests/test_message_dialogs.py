from __future__ import annotations

import os
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTextEdit

from ui_components.detailed_error_dialog import DetailedErrorDialog
from ui_components.error_dialog_constants import (
    ERROR_DIALOG_MINIMUM_HEIGHT,
    ERROR_DIALOG_MINIMUM_WIDTH,
)
from ui_components.message_dialogs import _apply_text_selection, _exception_details

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


import pytest
from source_behavior_fixtures import clean_widgets  # noqa: F401

pytestmark = pytest.mark.usefixtures("clean_widgets")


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
        flags = (
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.assertEqual(flags, box.textInteractionFlags() & flags)
        for widget in [*box.findChildren(QLabel), *box.findChildren(QTextEdit)]:
            self.assertTrue(widget.textInteractionFlags() & flags)

    def test_custom_strut_validation_uses_shared_warning_box(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from ui_components import custom_strut_editor_dialog as module
        from constants import CUSTOM_STRUT_INVALID_TITLE

        dialog, editor = Mock(), Mock()
        editor.toPlainText.return_value = "invalid strut"
        save = Mock(return_value=SimpleNamespace(ok=False, message="Invalid node"))
        with patch.object(module, "show_warning_box") as warning:
            module._save(dialog, editor, save)
        warning.assert_called_once_with(
            dialog, CUSTOM_STRUT_INVALID_TITLE, "Invalid node"
        )
        dialog.accept.assert_not_called()

    def test_region_attachment_uses_shared_warning_box(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from services.result import Result
        from ui_components import region_attachment_mixin as module

        host = module.RegionAttachmentMixin()
        host.app = SimpleNamespace(region_studio_project=object())
        host._region_studio_attachment_added = Mock()
        with (
            patch.object(module, "attachment_request", return_value="request"),
            patch.object(
                module, "attach_region", return_value=Result.fail("Invalid parent")
            ),
            patch.object(module, "show_warning_box") as warning,
        ):
            host._region_studio_commit_attachment(0, object())
        warning.assert_called_once_with(host.app, "Add Region", "Invalid parent")
        host._region_studio_attachment_added.assert_not_called()

    def test_error_dialog_uses_one_selectable_details_widget(self) -> None:
        """Error dialogs must expose all diagnostic text in one copyable field."""
        dialog = DetailedErrorDialog(
            None, "Error", "Headline", "Reason", "Traceback details"
        )
        text_widget = dialog.findChild(QTextEdit, "ErrorDialogDetails")
        self.assertIsNotNone(text_widget)
        self.assertEqual(
            "Headline\n\nReason\n\nTraceback details", text_widget.toPlainText()
        )
        self.assertEqual(1, len(dialog.findChildren(QTextEdit)))
        self.assertGreaterEqual(dialog.minimumWidth(), ERROR_DIALOG_MINIMUM_WIDTH)
        self.assertGreaterEqual(dialog.minimumHeight(), ERROR_DIALOG_MINIMUM_HEIGHT)

    def test_error_dialog_uses_exception_traceback_when_no_details_are_supplied(
        self,
    ) -> None:
        """Caught exceptions must retain their traceback in the error dialog."""
        try:
            raise ValueError("invalid mesh")
        except ValueError as error:
            details = _exception_details(error, None)
        self.assertIn("ValueError: invalid mesh", details)


if __name__ == "__main__":
    unittest.main()
