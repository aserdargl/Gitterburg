from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QVBoxLayout

from services.mesh_export_constants import (
    MESH_EXPORT_DIALOG_PRIMARY_BUTTON_OBJECT_NAME,
    MESH_EXPORT_DIALOG_SECONDARY_BUTTON_OBJECT_NAME,
)
from styles import get_export_dialog_stylesheet
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.dropdown_styles import standard_dropdown_popup_style
from ui_components.mesh_export_dialog import _add_mesh_export_actions


class MeshExportDialogTest(unittest.TestCase):
    """Regression coverage for the mesh export format dialog actions."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the Qt application needed for dialog tests."""
        cls.application = QApplication.instance() or QApplication([])

    def test_actions_keep_dialog_behavior_and_semantic_style_targets(self) -> None:
        """OK and Cancel must remain wired while exposing their dedicated style hooks."""
        dialog = QDialog()
        buttons = _add_mesh_export_actions(dialog, QVBoxLayout(dialog))
        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.assertEqual(ok_button.objectName(), MESH_EXPORT_DIALOG_PRIMARY_BUTTON_OBJECT_NAME)
        self.assertEqual(cancel_button.objectName(), MESH_EXPORT_DIALOG_SECONDARY_BUTTON_OBJECT_NAME)
        buttons.accepted.emit()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        buttons.rejected.emit()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)

    def test_shared_export_style_targets_mesh_dialog_actions(self) -> None:
        """Mesh actions must use the same polished export-dialog button rules."""
        stylesheet = get_export_dialog_stylesheet()
        self.assertIn(MESH_EXPORT_DIALOG_PRIMARY_BUTTON_OBJECT_NAME, stylesheet)
        self.assertIn(MESH_EXPORT_DIALOG_SECONDARY_BUTTON_OBJECT_NAME, stylesheet)

    def test_shared_no_scroll_dropdown_uses_the_light_popup_family(self) -> None:
        """Dialog-owned selectors must not fall back to the native dark popup."""
        combo = _NoScrollComboBox()
        self.assertIn(standard_dropdown_popup_style(), combo.styleSheet())
