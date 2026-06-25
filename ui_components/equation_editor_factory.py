from __future__ import annotations

from constants import EQUATION_TEXT_MIN_HEIGHT, EQUATION_TEXT_USER_MAX_HEIGHT
from services.equation_box_height_state import (
    load_custom_equation_editor_height,
    save_custom_equation_editor_height,
)
from .custom_widgets import _ResizableDragScrollPlainTextEdit


def create_custom_equation_editor(placeholder: str) -> _ResizableDragScrollPlainTextEdit:
    """Create the shared resizable editor used for custom equations."""
    editor = _ResizableDragScrollPlainTextEdit()
    editor.setPlaceholderText(placeholder)
    editor.setMinimumHeight(EQUATION_TEXT_MIN_HEIGHT)
    editor.setMaximumHeight(EQUATION_TEXT_USER_MAX_HEIGHT)
    _restore_editor_height(editor)
    editor.userHeightChanged.connect(save_custom_equation_editor_height)
    return editor


def _restore_editor_height(editor: _ResizableDragScrollPlainTextEdit) -> None:
    height = load_custom_equation_editor_height()
    if height is not None:
        editor.set_user_height(height)

