from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from constants import C_BORDER
from services.window_size_state import bind_window_size_state
from .status_message_dialog_constants import (
    STATUS_MESSAGE_DIALOG_HEIGHT,
    STATUS_MESSAGE_DIALOG_TITLE,
    STATUS_MESSAGE_DIALOG_WIDTH,
    STATUS_MESSAGE_EMPTY_NOTIFICATIONS,
    STATUS_MESSAGE_EMPTY_PRODUCT,
    STATUS_MESSAGE_NOTIFICATIONS_TITLE,
    STATUS_MESSAGE_PRODUCT_TITLE,
    STATUS_MESSAGE_SPLITTER_HANDLE_WIDTH,
    STATUS_MESSAGE_SPLITTER_SIZES,
)
from .status_message_formatter import format_status_message


class StatusMessageDialog(QDialog):
    """Display product properties and status notifications side by side."""

    def __init__(
        self,
        message: str,
        parent: QWidget | None = None,
        product_information: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(STATUS_MESSAGE_DIALOG_TITLE)
        self.resize(STATUS_MESSAGE_DIALOG_WIDTH, STATUS_MESSAGE_DIALOG_HEIGHT)
        self._create_views(message, product_information)
        self._build_layout()

    def _create_views(self, message: str, product_information: str) -> None:
        self.product_view = self._create_text_view(
            product_information or STATUS_MESSAGE_EMPTY_PRODUCT
        )
        self.message_view = self._create_text_view(
            format_status_message(message) or STATUS_MESSAGE_EMPTY_NOTIFICATIONS
        )

    def _create_text_view(self, text: str) -> QTextEdit:
        view = QTextEdit(self)
        view.setReadOnly(True)
        view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        view.setPlainText(text)
        return view

    def _build_layout(self) -> None:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=self)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        splitter = self._create_splitter()
        layout.addWidget(splitter, 1)
        layout.addWidget(buttons)
        bind_window_size_state(self, splitter=splitter)

    def _create_splitter(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(STATUS_MESSAGE_SPLITTER_HANDLE_WIDTH)
        splitter.setStyleSheet(f"QSplitter::handle {{ background: {C_BORDER}; }}")
        splitter.addWidget(self._create_panel(STATUS_MESSAGE_PRODUCT_TITLE, self.product_view))
        splitter.addWidget(self._create_panel(STATUS_MESSAGE_NOTIFICATIONS_TITLE, self.message_view))
        splitter.setSizes(list(STATUS_MESSAGE_SPLITTER_SIZES))
        return splitter

    def _create_panel(self, title: str, view: QTextEdit) -> QGroupBox:
        panel = QGroupBox(title, self)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(view)
        return panel


def show_status_message(
    parent: QWidget,
    message: str,
    product_information: str = "",
) -> None:
    """Show product properties and complete status history in one dialog."""
    StatusMessageDialog(message, parent, product_information).exec()
