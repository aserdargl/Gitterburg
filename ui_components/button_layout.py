from __future__ import annotations

"""Shared button layout normalization helpers."""

from PySide6.QtWidgets import QPushButton
from PySide6.QtGui import QFontMetrics

from constants import ACTION_BUTTON_HEIGHT
from .button_layout_constants import (
    BUTTON_COMPACT_TEXTS,
    STANDARD_ACTION_BUTTON_MIN_WIDTH,
    STANDARD_BUTTON_FONT_PT,
    STANDARD_BUTTON_HEIGHT,
    STANDARD_BUTTON_MAX_WIDTH,
    STANDARD_BUTTON_MEDIUM_WIDTH,
    STANDARD_BUTTON_MIN_WIDTH,
    STANDARD_BUTTON_TEXT_PADDING,
    STANDARD_BUTTON_WIDE_WIDTH,
)
from .button_styles import BUTTON_FAMILY_PROPERTY, ButtonFamily


FIXED_TOOL_FAMILIES = {
    ButtonFamily.AXIS.value,
    ButtonFamily.DISPLAY_TOGGLE.value,
    ButtonFamily.MULTIPLE_SAMPLE.value,
    ButtonFamily.MULTIPLE_TOOL.value,
    ButtonFamily.MULTIPLE_VARIANT.value,
    ButtonFamily.TEXTURE_SELECTION.value,
    ButtonFamily.VIEW_TOOL.value,
}

ACTION_FAMILIES = {
    ButtonFamily.PRIMARY_ACTION.value,
    ButtonFamily.SECONDARY_ACTION.value,
    ButtonFamily.NEUTRAL_ACTION.value,
    ButtonFamily.DANGER_ACTION.value,
}


def button_family_value(button: QPushButton) -> str:
    """Return the normalized semantic family value for a button."""
    return str(button.property(BUTTON_FAMILY_PROPERTY) or "")


def should_keep_button_size(button: QPushButton) -> bool:
    """Return whether a button owns a fixed tool-specific footprint."""
    if button.property("_gitterburg_keep_button_size") is True:
        return True
    return button_family_value(button) in FIXED_TOOL_FAMILIES


def standard_button_height(button: QPushButton) -> int:
    """Return the shared height for a non-navigation button."""
    if button_family_value(button) in ACTION_FAMILIES:
        return ACTION_BUTTON_HEIGHT
    return STANDARD_BUTTON_HEIGHT


def standard_button_min_width(button: QPushButton, *, font_point_size: int | None = None) -> int:
    """Return a stable text-safe minimum width for a button."""
    text = button.text().strip()
    if text in BUTTON_COMPACT_TEXTS:
        return 0
    metrics = button.fontMetrics()
    if font_point_size is not None:
        font = button.font()
        font.setPointSize(font_point_size)
        metrics = QFontMetrics(font, button)
    text_width = metrics.horizontalAdvance(text) if text else 0
    padded_width = min(text_width + STANDARD_BUTTON_TEXT_PADDING, STANDARD_BUTTON_MAX_WIDTH)
    return max(_width_bucket(padded_width), _family_min_width(button))


def apply_standard_button_font(button: QPushButton, point_size: int = STANDARD_BUTTON_FONT_PT) -> None:
    """Apply the shared button font point size."""
    font = button.font()
    if font.pointSize() == point_size:
        return
    font.setPointSize(point_size)
    button.setFont(font)


def _family_min_width(button: QPushButton) -> int:
    if button_family_value(button) in ACTION_FAMILIES:
        return STANDARD_ACTION_BUTTON_MIN_WIDTH
    return STANDARD_BUTTON_MIN_WIDTH


def _width_bucket(width: int) -> int:
    if width <= STANDARD_BUTTON_MIN_WIDTH:
        return STANDARD_BUTTON_MIN_WIDTH
    if width <= STANDARD_BUTTON_MEDIUM_WIDTH:
        return STANDARD_BUTTON_MEDIUM_WIDTH
    return min(max(width, STANDARD_BUTTON_WIDE_WIDTH), STANDARD_BUTTON_MAX_WIDTH)
