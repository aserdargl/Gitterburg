from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QVBoxLayout

from services.mesh_export_constants import (
    MESH_EXPORT_DIALOG_PRIMARY_BUTTON_OBJECT_NAME,
    MESH_EXPORT_DIALOG_SECONDARY_BUTTON_OBJECT_NAME,
    MESH_EXPORT_FORMAT_3MF,
    MESH_EXPORT_FILTER_BY_FORMAT,
)
from styles import get_export_dialog_stylesheet
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.dropdown_styles import standard_dropdown_popup_style
from ui_components.mesh_export_dialog import _add_mesh_export_actions
from ui_components import mesh_export_dialog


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
        # The shared popup style lives on the popup view; the closed combo
        # keeps its own form style.
        combo = _NoScrollComboBox()
        view = combo.view()
        self.assertIn(standard_dropdown_popup_style("QAbstractItemView"), view.styleSheet())
        self.assertIn(standard_dropdown_popup_style("QListView"), view.styleSheet())
        self.assertEqual("#ffffff", view.palette().color(view.palette().ColorRole.Base).name())
        self.assertEqual("#e5f1ff", view.palette().color(view.palette().ColorRole.Highlight).name())


def test_direct_3mf_skips_format_dialog_and_replaces_stl_suffix(tmp_path, monkeypatch):
    """The direct action must use the 3MF filter and never reopen the format picker."""
    requests = []
    def save_path(*args):
        requests.append(args)
        return str(tmp_path / "part.stl")
    def unexpected_picker(_parent):
        raise AssertionError("Direct 3MF must skip the format dialog")
    monkeypatch.setattr(mesh_export_dialog, "get_save_file_name", save_path)
    monkeypatch.setattr(mesh_export_dialog, "_choose_mesh_export_format", unexpected_picker)
    selected, path = mesh_export_dialog.select_mesh_export_path(None, mesh_format=MESH_EXPORT_FORMAT_3MF)
    assert selected == MESH_EXPORT_FORMAT_3MF and path.endswith(".3mf")
    assert requests[0][-1] == MESH_EXPORT_FILTER_BY_FORMAT[MESH_EXPORT_FORMAT_3MF]


def test_direct_3mf_cancel_returns_no_export_path(monkeypatch):
    """Cancelling the save dialog must not start a 3MF export."""
    monkeypatch.setattr(mesh_export_dialog, "get_save_file_name", lambda *args: "")
    assert mesh_export_dialog.select_mesh_export_path(None, mesh_format=MESH_EXPORT_FORMAT_3MF) == ("", "")
