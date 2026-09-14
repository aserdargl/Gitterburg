"""Enable text selection for current widgets and late-created dialogs."""

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTextEdit

from ui_components.text_selection_constants import (
    SELECTABLE_TEXT_FLAGS,
    TEXT_SELECTION_EVENTS,
    TEXT_SELECTION_FILTER_ATTRIBUTE,
)


def enable_text_selection(widget: QObject) -> None:
    """Add selection without removing hyperlink or editor interactions."""
    if isinstance(widget, (QLabel, QMessageBox, QTextEdit)):
        flags = widget.textInteractionFlags()
        if flags & SELECTABLE_TEXT_FLAGS != SELECTABLE_TEXT_FLAGS:
            widget.setTextInteractionFlags(flags | SELECTABLE_TEXT_FLAGS)


class TextSelectionFilter(QObject):
    """Apply the shared policy before dynamically created text is displayed."""

    def eventFilter(self, watched: QObject, event) -> bool:
        """Keep normal event handling while making visible text copyable."""
        if event.type() in TEXT_SELECTION_EVENTS:
            enable_text_selection(watched)
        return False


def install_text_selection(app: QApplication) -> None:
    """Install the application policy once, including existing widgets."""
    if getattr(app, TEXT_SELECTION_FILTER_ATTRIBUTE, None) is not None:
        return
    selection_filter = TextSelectionFilter(app)
    setattr(app, TEXT_SELECTION_FILTER_ATTRIBUTE, selection_filter)
    app.installEventFilter(selection_filter)
    for widget in app.allWidgets():
        enable_text_selection(widget)

