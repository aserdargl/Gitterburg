from __future__ import annotations

"""Shared mesh export format picker used by export buttons."""

from pathlib import Path

from PySide6.QtWidgets import QButtonGroup, QDialog, QDialogButtonBox, QLabel, QRadioButton, QVBoxLayout

from services.file_dialog_history import get_save_file_name
from services.mesh_export_constants import (
    MESH_EXPORT_DEFAULT_FILENAME,
    MESH_EXPORT_DIALOG_FORMATS,
    MESH_EXPORT_DIALOG_SUBTITLE,
    MESH_EXPORT_DIALOG_TITLE,
    MESH_EXPORT_EXTENSION_BY_FORMAT,
    MESH_EXPORT_FILTER_BY_FORMAT,
    MESH_EXPORT_FORMAT_STEP,
    MESH_EXPORT_UNSUPPORTED_STEP_MESSAGE,
)
from services.mesh_exporter import export_mesh_path
from ui_components.message_dialogs import show_warning_box


def select_mesh_export_path(parent, default_filename: str = MESH_EXPORT_DEFAULT_FILENAME) -> tuple[str, str]:
    """Return selected mesh format and output path, or empty values when cancelled."""
    mesh_format = _choose_mesh_export_format(parent)
    if not mesh_format:
        return "", ""
    if mesh_format == MESH_EXPORT_FORMAT_STEP:
        show_warning_box(parent, MESH_EXPORT_DIALOG_TITLE, MESH_EXPORT_UNSUPPORTED_STEP_MESSAGE)
        return "", ""
    filename = _choose_mesh_export_file(parent, default_filename, mesh_format)
    return (mesh_format, filename) if filename else ("", "")


def _choose_mesh_export_format(parent) -> str:
    dialog = QDialog(parent)
    dialog.setWindowTitle(MESH_EXPORT_DIALOG_TITLE)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(MESH_EXPORT_DIALOG_SUBTITLE, dialog))
    buttons = _add_mesh_export_options(dialog, layout)
    _add_mesh_export_actions(dialog, layout)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return ""
    return buttons.checkedButton().text()


def _add_mesh_export_options(dialog: QDialog, layout: QVBoxLayout) -> QButtonGroup:
    buttons = QButtonGroup(dialog)
    for index, mesh_format in enumerate(MESH_EXPORT_DIALOG_FORMATS):
        button = QRadioButton(mesh_format, dialog)
        button.setChecked(index == 0)
        buttons.addButton(button)
        layout.addWidget(button)
    return buttons


def _add_mesh_export_actions(dialog: QDialog, layout: QVBoxLayout) -> None:
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    layout.addWidget(box)


def _choose_mesh_export_file(parent, default_filename: str, mesh_format: str) -> str:
    filename = get_save_file_name(
        parent,
        MESH_EXPORT_DIALOG_TITLE,
        _default_mesh_filename(default_filename, mesh_format),
        MESH_EXPORT_FILTER_BY_FORMAT[mesh_format],
    )
    return export_mesh_path(filename, mesh_format) if filename else ""


def _default_mesh_filename(default_filename: str, mesh_format: str) -> str:
    path = Path(default_filename)
    extension = MESH_EXPORT_EXTENSION_BY_FORMAT[mesh_format]
    return str(path.with_suffix(extension)) if path.suffix else f"{default_filename}{extension}"

