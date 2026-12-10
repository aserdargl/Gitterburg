"""Stable sizing and shared presentation for bottom commands."""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QPushButton

from .command_bar_constants import (
    COMMAND_BUTTON_HEIGHT, COMMAND_BUTTON_PROPERTY, COMMAND_BUTTON_WIDTH,
    COMMAND_NEUTRAL, COMMAND_ROLE_PROPERTY, COMMAND_WIDTH_PROPERTY, COMMAND_MENU_PROPERTY,
    STANDARD_COMMAND_BUTTON_HEIGHT,
)
from .desktop_button_appearance import configure_button_shadow
from .inspector_typography import minimum_font_stylesheet
from .workbench_styles import command_button_style
from .command_bar import command_button_width


class _CommandGeometryFilter(QObject):
    """Preserve command dimensions across global control-style refreshes."""

    def __init__(self, button: QPushButton, height: int):
        super().__init__(button)
        self.height = height

    def eventFilter(self, watched, event):
        """Restore the command footprint when Qt polishes its style."""
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.PolishRequest):
            watched.setFixedSize(command_button_width(watched, bool(watched.property("commandCompact"))), self.height)
        return False


def configure_command_button(
    button: QPushButton, width=COMMAND_BUTTON_WIDTH, role=COMMAND_NEUTRAL, *, bottom=False, height=None,
):
    """Apply one common command appearance without changing its existing signals."""
    button.setProperty(COMMAND_BUTTON_PROPERTY, True)
    button.setProperty(COMMAND_ROLE_PROPERTY, role)
    button.setProperty(COMMAND_WIDTH_PROPERTY, width)
    button.setProperty("bottomCommandButton", bottom)
    if button.text() in ("Add Feature", "Feature Tree", "Select Surface", "Auto Mesh", "Output"):
        button.setProperty("commandFullLabel", button.text())
        button.setToolTip(button.toolTip() or button.text())
    button.setProperty("_gitterburg_keep_button_size", True)
    if height is None:
        height = COMMAND_BUTTON_HEIGHT if bottom else STANDARD_COMMAND_BUTTON_HEIGHT
    button._command_geometry_filter = _CommandGeometryFilter(button, height)
    button.installEventFilter(button._command_geometry_filter)
    button.setFixedSize(width, height)
    if bottom:
        configure_button_shadow(button)
    refresh_command_button(button)


def refresh_command_button(button: QPushButton):
    """Reapply the shared style after a language, theme, or state change."""
    button.setProperty(COMMAND_MENU_PROPERTY, button.menu() is not None)
    style = command_button_style(
        button.property(COMMAND_ROLE_PROPERTY) or COMMAND_NEUTRAL,
        bottom=bool(button.property("bottomCommandButton")),
    )
    if getattr(button, "_gitterburg_inspector_min_font_pt", None):
        style = minimum_font_stylesheet(button, style)
    if button.styleSheet() != style:
        button.setStyleSheet(style)

