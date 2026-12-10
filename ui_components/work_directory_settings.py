"""Compact temporary-folder preference on the existing Settings surface."""

from PySide6.QtWidgets import QFileDialog, QGridLayout, QGroupBox, QLineEdit, QMessageBox, QPushButton

from ui_components.form_controls import KEEP_FORM_WIDTH

from services.work_directory import saved_work_directory, save_work_directory


def build_work_directory_settings(parent):
    """Build an editable persisted path and an adjacent folder picker."""
    group = QGroupBox("Temporary work folder", parent)
    layout = QGridLayout(group)
    layout.setContentsMargins(6, 10, 6, 6)
    layout.setHorizontalSpacing(5)
    editor = QLineEdit(saved_work_directory(), group)
    editor.setProperty(KEEP_FORM_WIDTH, True)
    editor.setObjectName("temporaryWorkFolder")
    editor.setPlaceholderText("System temporary folder")
    editor.setMinimumWidth(0)
    browse = QPushButton("Browse...", group)
    browse.setFixedSize(80, 26)
    editor.setFixedHeight(26)

    def persist():
        result = save_work_directory(editor.text())
        if not result.is_success:
            QMessageBox.warning(group, "Temporary work folder", result.error)

    def pick_folder():
        folder = QFileDialog.getExistingDirectory(group, "Temporary work folder", editor.text())
        if folder:
            editor.setText(folder)
            persist()

    editor.editingFinished.connect(persist)
    browse.clicked.connect(pick_folder)
    layout.addWidget(editor, 0, 0)
    layout.addWidget(browse, 0, 1)
    layout.setColumnStretch(0, 1)
    return group
