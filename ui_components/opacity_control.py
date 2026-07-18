from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QWidget

from .opacity_control_constants import (
    OPACITY_BORDER_GUTTER,
    OPACITY_BUTTON_HEIGHT,
    OPACITY_BUTTON_TEXT,
    OPACITY_BUTTON_WIDTH,
    OPACITY_COLLAPSED_WIDTH,
    OPACITY_PANEL_WIDTH,
)


def make_opacity_button(style: str) -> QPushButton:
    """Build the shared collapsed opacity button."""
    button = QPushButton(OPACITY_BUTTON_TEXT)
    button.setCheckable(True)
    button.setProperty("_gitterburg_keep_button_size", True)
    button.setFixedSize(OPACITY_BUTTON_WIDTH, OPACITY_BUTTON_HEIGHT)
    button.setStyleSheet(style)
    return button


def make_opacity_panel(slider: QSlider, value_label: QLabel) -> QWidget:
    """Build the shared opacity slider panel."""
    panel = QWidget()
    panel.setFixedSize(OPACITY_PANEL_WIDTH, OPACITY_BUTTON_HEIGHT)
    layout = QHBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    layout.addWidget(slider)
    layout.addWidget(value_label)
    panel.hide()
    return panel


def make_opacity_wrap(button: QPushButton, panel: QWidget) -> QWidget:
    """Build the shared opacity wrapper with border paint room."""
    wrapper = QWidget()
    wrapper.setFixedSize(OPACITY_COLLAPSED_WIDTH, OPACITY_BUTTON_HEIGHT)
    layout = QHBoxLayout(wrapper)
    layout.setContentsMargins(0, 0, OPACITY_BORDER_GUTTER, 0)
    layout.setSpacing(0)
    layout.addWidget(button, 0, Qt.AlignmentFlag.AlignRight)
    layout.addWidget(panel, 0, Qt.AlignmentFlag.AlignRight)
    return wrapper
