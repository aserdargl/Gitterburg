from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


SELECTABLE_DIALOG_TEXT_FLAGS = (
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )
ERROR_DIALOG_WIDTH = 680
ERROR_DIALOG_HEIGHT = 360


def _combined_message_text(
    text: str,
    informative_text: str | None,
    details: str | None,
) -> str:
    return "\n\n".join(part for part in (text, informative_text, details) if part)


def _create_selectable_error_dialog(
    parent: QWidget | None,
    title: str,
    message: str,
) -> tuple[QDialog, QTextEdit]:
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    layout = QVBoxLayout(dialog)
    message_text = QTextEdit(dialog)
    message_text.setPlainText(message)
    message_text.setReadOnly(True)
    message_text.setTextInteractionFlags(SELECTABLE_DIALOG_TEXT_FLAGS)
    layout.addWidget(message_text)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, dialog)
    buttons.accepted.connect(dialog.accept)
    layout.addWidget(buttons)
    dialog.resize(ERROR_DIALOG_WIDTH, ERROR_DIALOG_HEIGHT)
    return dialog, message_text


def _show_selectable_error_dialog(
    parent: QWidget | None,
    title: str,
    text: str,
    informative_text: str | None,
    details: str | None,
) -> QMessageBox.StandardButton:
    message = _combined_message_text(text, informative_text, details)
    dialog, message_text = _create_selectable_error_dialog(parent, title, message)
    message_text.selectAll()
    dialog.exec()
    return QMessageBox.StandardButton.Ok


def _apply_text_selection(message_box: QMessageBox) -> None:
    message_box.setTextInteractionFlags(SELECTABLE_DIALOG_TEXT_FLAGS)
    for label in message_box.findChildren(QLabel):
        label.setTextInteractionFlags(SELECTABLE_DIALOG_TEXT_FLAGS)
    for text_edit in message_box.findChildren(QTextEdit):
        text_edit.setTextInteractionFlags(SELECTABLE_DIALOG_TEXT_FLAGS)


def show_message_box(
    parent: QWidget | None,
    icon: QMessageBox.Icon,
    title: str,
    text: str,
    informative_text: str | None = None,
    details: str | None = None,
    buttons: QMessageBox.StandardButtons = QMessageBox.StandardButton.Ok,
    default_button: QMessageBox.StandardButton = QMessageBox.StandardButton.Ok,
) -> QMessageBox.StandardButton:
    if icon == QMessageBox.Icon.Critical and buttons == QMessageBox.StandardButton.Ok:
        return _show_selectable_error_dialog(parent, title, text, informative_text, details)
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    if informative_text is not None:
        box.setInformativeText(informative_text)
    if details is not None:
        box.setDetailedText(str(details))
    box.setStandardButtons(buttons)
    box.setDefaultButton(default_button)
    _apply_text_selection(box)
    return QMessageBox.StandardButton(box.exec())


def show_question_box(
    parent: QWidget | None,
    title: str,
    text: str,
    buttons: QMessageBox.StandardButtons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    default_button: QMessageBox.StandardButton = QMessageBox.StandardButton.Yes,
    informative_text: str | None = None,
) -> QMessageBox.StandardButton:
    return show_message_box(
        parent=parent,
        icon=QMessageBox.Icon.Question,
        title=title,
        text=text,
        informative_text=informative_text,
        buttons=buttons,
        default_button=default_button,
    )


def show_warning_box(
    parent: QWidget | None,
    title: str,
    text: str,
    informative_text: str | None = None,
    details: str | None = None,
) -> QMessageBox.StandardButton:
    return show_message_box(
        parent=parent,
        icon=QMessageBox.Icon.Warning,
        title=title,
        text=text,
        informative_text=informative_text,
        details=details,
    )


def show_error_box(
    parent: QWidget | None,
    title: str,
    text: str,
    informative_text: str | None = None,
    details: str | None = None,
) -> QMessageBox.StandardButton:
    return show_message_box(
        parent=parent,
        icon=QMessageBox.Icon.Critical,
        title=title,
        text=text,
        informative_text=informative_text,
        details=details,
    )


def show_info_box(
    parent: QWidget | None,
    title: str,
    text: str,
    informative_text: str | None = None,
    details: str | None = None,
) -> QMessageBox.StandardButton:
    return show_message_box(
        parent=parent,
        icon=QMessageBox.Icon.Information,
        title=title,
        text=text,
        informative_text=informative_text,
        details=details,
    )
