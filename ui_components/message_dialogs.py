from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMessageBox, QTextEdit, QWidget


SELECTABLE_DIALOG_TEXT_FLAGS = (
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )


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
