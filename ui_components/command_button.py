"""Stable sizing and shared presentation for bottom commands."""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QPushButton

from .command_bar_constants import (
    COMMAND_BUTTON_HEIGHT, COMMAND_BUTTON_PROPERTY, COMMAND_BUTTON_WIDTH,
    COMMAND_NEUTRAL, COMMAND_ROLE_PROPERTY, COMMAND_WIDTH_PROPERTY, COMMAND_MENU_PROPERTY,
)
from .workbench_styles import command_button_style
from .command_bar import command_button_width


class _CommandGeometryFilter(QObject):
    """Preserve command dimensions across global control-style refreshes."""

    def eventFilter(self, watched, event):
        """Restore the command footprint when Qt polishes its style."""
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.PolishRequest):
            watched.setFixedSize(command_button_width(watched, bool(watched.property("commandCompact"))), COMMAND_BUTTON_HEIGHT)
        return False


def configure_command_button(button: QPushButton, width=COMMAND_BUTTON_WIDTH, role=COMMAND_NEUTRAL):
    """Apply one common command appearance without changing its existing signals."""
    button.setProperty(COMMAND_BUTTON_PROPERTY, True)
    button.setProperty(COMMAND_ROLE_PROPERTY, role)
    button.setProperty(COMMAND_WIDTH_PROPERTY, width)
    if button.text() in ("Add Feature", "Select Surface", "Auto Mesh", "Output"):
        button.setProperty("commandFullLabel", button.text())
        button.setToolTip(button.toolTip() or button.text())
    button.setProperty("_gitterburg_keep_button_size", True)
    button._command_geometry_filter = _CommandGeometryFilter(button)
    button.installEventFilter(button._command_geometry_filter)
    button.setFixedSize(width, COMMAND_BUTTON_HEIGHT)
    refresh_command_button(button)


def refresh_command_button(button: QPushButton):
    """Reapply the shared style after a language, theme, or state change."""
    button.setProperty(COMMAND_MENU_PROPERTY, button.menu() is not None)
    style = command_button_style(button.property(COMMAND_ROLE_PROPERTY) or COMMAND_NEUTRAL)
    if button.styleSheet() != style:
        button.setStyleSheet(style)

