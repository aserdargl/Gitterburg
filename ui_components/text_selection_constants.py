"""Shared interaction flags for copyable application text."""

from PySide6.QtCore import QEvent, Qt


SELECTABLE_TEXT_FLAGS = (
    Qt.TextInteractionFlag.TextSelectableByMouse
    | Qt.TextInteractionFlag.TextSelectableByKeyboard
)
TEXT_SELECTION_EVENTS = (QEvent.Type.Polish, QEvent.Type.Show)
TEXT_SELECTION_FILTER_ATTRIBUTE = "_text_selection_filter"

