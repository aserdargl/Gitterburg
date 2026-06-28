from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextEdit, QVBoxLayout, QWidget

from .status_message_dialog_constants import (
    STATUS_MESSAGE_DIALOG_HEIGHT,
    STATUS_MESSAGE_DIALOG_TITLE,
    STATUS_MESSAGE_DIALOG_WIDTH,
)
from .status_message_formatter import format_status_message


class StatusMessageDialog(QDialog):
    """Display the complete current status message in a readable dialog."""

    def __init__(self, message: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(STATUS_MESSAGE_DIALOG_TITLE)
        self.resize(STATUS_MESSAGE_DIALOG_WIDTH, STATUS_MESSAGE_DIALOG_HEIGHT)
        self.message_view = self._create_message_view(message)
        self._build_layout()

    def _create_message_view(self, message: str) -> QTextEdit:
        view = QTextEdit(self)
        view.setReadOnly(True)
        view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        view.setPlainText(format_status_message(message))
        return view

    def _build_layout(self) -> None:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=self)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.message_view)
        layout.addWidget(buttons)


def show_status_message(parent: QWidget, message: str) -> None:
    """Show the complete status message in a modal readable dialog."""
    StatusMessageDialog(message, parent).exec()
