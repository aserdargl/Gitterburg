from __future__ import annotations

import traceback

from PySide6.QtWidgets import (
    QLabel,
    QMessageBox,
    QTextEdit,
    QWidget,
)

from ui_components.detailed_error_dialog import DetailedErrorDialog
from ui_components.text_selection import enable_text_selection

def _exception_details(error: object, details: str | None) -> str:
    if details:
        return details
    if isinstance(error, BaseException) and error.__traceback__ is not None:
        return "".join(traceback.format_exception(error)).strip()
    return ""


def _show_selectable_error_dialog(
    parent: QWidget | None,
    title: str,
    text: str,
    informative_text: str | None,
    details: str | None,
    source_error: object | None,
) -> QMessageBox.StandardButton:
    reason = informative_text or ""
    dialog = DetailedErrorDialog(parent, title, text, reason, _exception_details(source_error, details))
    dialog.exec()
    return QMessageBox.StandardButton.Ok


def _apply_text_selection(message_box: QMessageBox) -> None:
    enable_text_selection(message_box)
    for widget_type in (QLabel, QTextEdit):
        for widget in message_box.findChildren(widget_type):
            enable_text_selection(widget)


def show_message_box(
    parent: QWidget | None,
    icon: QMessageBox.Icon,
    title: str,
    text: str,
    informative_text: str | None = None,
    details: str | None = None,
    buttons: QMessageBox.StandardButtons = QMessageBox.StandardButton.Ok,
    default_button: QMessageBox.StandardButton = QMessageBox.StandardButton.Ok,
    source_error: object | None = None,
) -> QMessageBox.StandardButton:
    if icon == QMessageBox.Icon.Critical and buttons == QMessageBox.StandardButton.Ok:
        return _show_selectable_error_dialog(parent, title, text, informative_text, details, source_error)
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
    source_error: object | None = None,
) -> QMessageBox.StandardButton:
    return show_message_box(
        parent=parent,
        icon=QMessageBox.Icon.Critical,
        title=title,
        text=text,
        informative_text=informative_text,
        details=details,
        source_error=source_error,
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
