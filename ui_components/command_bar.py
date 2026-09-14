"""A one-row command surface that fits compact desktop windows."""

from PySide6.QtCore import QEvent
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QFrame, QPushButton

from .command_bar_constants import (
    COMMAND_BAR_NAME, COMMAND_BUTTON_PROPERTY, COMMAND_COMPACT_BREAKPOINT, COMMAND_FONT_PX, COMMAND_FONT_FAMILY,
    COMMAND_COMPACT_WIDTH_REDUCTION, COMMAND_MENU_PADDING, COMMAND_MINIMUM_WIDTH,
    COMMAND_TEXT_PADDING, COMMAND_WIDTH_PROPERTY,
)


class CommandBar(QFrame):
    """Keep all bottom commands accessible when the desktop window is narrowed."""

    def __init__(self):
        super().__init__()
        self.setObjectName(COMMAND_BAR_NAME)

    def event(self, event):
        """Reflow command footprints after resize or mode-dependent visibility changes."""
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest, QEvent.Type.Show):
            self._fit_commands()
        return super().event(event)

    def _fit_commands(self):
        compact = self.width() < COMMAND_COMPACT_BREAKPOINT
        for button in self.findChildren(QPushButton):
            if button.property(COMMAND_BUTTON_PROPERTY):
                button.setProperty("commandCompact", compact)
                button.setFixedWidth(command_button_width(button, compact))


def command_button_width(button, compact):
    """Measure a stable text-safe footprint at the command surface font size."""
    preferred = button.property(COMMAND_WIDTH_PROPERTY)
    reduction = COMMAND_COMPACT_WIDTH_REDUCTION if compact else 0
    font = QFont(COMMAND_FONT_FAMILY)
    font.setPixelSize(COMMAND_FONT_PX)
    text_width = QFontMetrics(font).horizontalAdvance(button.text()) + COMMAND_TEXT_PADDING
    if button.menu() is not None:
        text_width += COMMAND_MENU_PADDING
    return max(COMMAND_MINIMUM_WIDTH, text_width, preferred - reduction)

