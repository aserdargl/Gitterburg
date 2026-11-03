"""A selectable, copyable dialog for application failures."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget

from ui_components.error_dialog_constants import (
    ERROR_DIALOG_MARGIN,
    ERROR_DIALOG_MINIMUM_HEIGHT,
    ERROR_DIALOG_MINIMUM_WIDTH,
    ERROR_DIALOG_SPACING,
    ERROR_DIALOG_STYLE,
)
from ui_components.text_selection_constants import SELECTABLE_TEXT_FLAGS


class DetailedErrorDialog(QDialog):
    """Present a failure summary and its complete copyable diagnostic text."""

    def __init__(self, parent: QWidget | None, title: str, headline: str, reason: str, details: str) -> None:
        super().__init__(parent)
        self.setObjectName("DetailedErrorDialog")
        self.setWindowTitle(title)
        self.setMinimumSize(ERROR_DIALOG_MINIMUM_WIDTH, ERROR_DIALOG_MINIMUM_HEIGHT)
        self.setStyleSheet(ERROR_DIALOG_STYLE)
        self._details = self._create_details(headline, reason, details)
        self._build_layout(headline, reason)

    def _build_layout(self, headline: str, reason: str) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ERROR_DIALOG_MARGIN, ERROR_DIALOG_MARGIN, ERROR_DIALOG_MARGIN, ERROR_DIALOG_MARGIN)
        layout.setSpacing(ERROR_DIALOG_SPACING)
        layout.addWidget(self._create_label("ErrorDialogTitle", headline))
        if reason:
            layout.addWidget(self._create_label("ErrorDialogReason", reason))
        layout.addWidget(self._create_label("ErrorDialogDetailsLabel", "Detailed error information"))
        layout.addWidget(self._details)
        layout.addWidget(self._create_buttons())

    @staticmethod
    def _create_label(object_name: str, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(object_name)
        label.setWordWrap(True)
        label.setTextInteractionFlags(SELECTABLE_TEXT_FLAGS)
        return label

    @staticmethod
    def _create_details(headline: str, reason: str, details: str) -> QTextEdit:
        text_edit = QTextEdit()
        text_edit.setObjectName("ErrorDialogDetails")
        text_edit.setReadOnly(True)
        text_edit.setTextInteractionFlags(SELECTABLE_TEXT_FLAGS)
        text_edit.setPlainText("\n\n".join(part for part in (headline, reason, details) if part))
        return text_edit

    def _create_buttons(self) -> QDialogButtonBox:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        copy_button = buttons.addButton("Copy all", QDialogButtonBox.ButtonRole.ActionRole)
        copy_button.clicked.connect(self._copy_details)
        buttons.rejected.connect(self.reject)
        return buttons

    def _copy_details(self) -> None:
        self._details.selectAll()
        self._details.copy()
