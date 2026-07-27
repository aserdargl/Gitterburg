"""Shared placement helpers for top-level utility windows."""

from PySide6.QtGui import QGuiApplication

from .window_screen_placement_constants import WINDOW_SCREEN_RIGHT_MARGIN


def move_window_to_screen_right(
    window,
    anchor,
    right_margin: int = WINDOW_SCREEN_RIGHT_MARGIN,
) -> None:
    """Move a utility window to the far right of its anchor's active screen."""
    screen = _screen_for_anchor(anchor)
    if screen is None:
        return
    available = screen.availableGeometry()
    frame = window.frameGeometry()
    x_position = available.x() + available.width() - frame.width() - right_margin
    maximum_y = available.y() + available.height() - frame.height()
    y_position = max(available.y(), min(anchor.frameGeometry().top(), maximum_y))
    window.move(x_position, y_position)


def _screen_for_anchor(anchor):
    handle = anchor.windowHandle()
    if handle is not None and handle.screen() is not None:
        return handle.screen()
    screen = QGuiApplication.screenAt(anchor.frameGeometry().center())
    return screen or QGuiApplication.primaryScreen()
