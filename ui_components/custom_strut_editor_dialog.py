from collections.abc import Callable

from PySide6.QtWidgets import (
    QDialog,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from ui_components.message_dialogs import show_warning_box

from constants import (
    CUSTOM_STRUT_DIALOG_TITLE,
    CUSTOM_STRUT_EDITOR_PLACEHOLDER,
    CUSTOM_STRUT_INVALID_TITLE,
)
from services.custom_strut_graph import (
    CustomStrutSaveResult,
    load_custom_strut_text,
    save_custom_strut_text,
)

_DIALOG_WIDTH = 520
_DIALOG_HEIGHT = 420
_SAVE_BUTTON_TEXT = "Save"


def show_custom_strut_editor(
    parent: QWidget,
    load_text: Callable[[], str] = load_custom_strut_text,
    save_text: Callable[[str], CustomStrutSaveResult] = save_custom_strut_text,
) -> None:
    """Open the Custom Strut editor owned by the Lattice workflow."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(CUSTOM_STRUT_DIALOG_TITLE)
    layout = QVBoxLayout(dialog)
    editor = _create_editor(load_text())
    layout.addWidget(editor)
    layout.addWidget(_create_save_button(dialog, editor, save_text))
    dialog.resize(_DIALOG_WIDTH, _DIALOG_HEIGHT)
    dialog.exec()


def _create_editor(text: str) -> QPlainTextEdit:
    editor = QPlainTextEdit(text)
    editor.setPlaceholderText(CUSTOM_STRUT_EDITOR_PLACEHOLDER)
    return editor


def _create_save_button(dialog, editor, save_text) -> QPushButton:
    button = QPushButton(_SAVE_BUTTON_TEXT)
    button.clicked.connect(lambda: _save(dialog, editor, save_text))
    return button


def _save(dialog, editor, save_text) -> None:
    result = save_text(editor.toPlainText())
    if result.ok:
        dialog.accept()
        return
    show_warning_box(dialog, CUSTOM_STRUT_INVALID_TITLE, result.message)
