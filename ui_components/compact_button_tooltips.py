"""Central tooltip helpers for compact and icon-only buttons."""

from PySide6.QtWidgets import QAbstractButton

from .compact_button_tooltip_constants import (
    AXIS_SELECTION_TOOLTIP,
    AXIS_VIEW_TOOLTIP,
    COLOR_PICKER_TOOLTIP,
    COLOR_SWATCH_TOOLTIP,
    LANGUAGE_BUTTON_TOOLTIPS,
    SAMPLE_SELECTION_TOOLTIP,
    SHORT_OPTION_TOOLTIP,
)


def set_button_purpose(button: QAbstractButton, purpose: str) -> None:
    """Set the visible tooltip and matching accessible name."""
    button.setToolTip(purpose)
    button.setAccessibleName(purpose)


def set_language_button_purpose(button: QAbstractButton, language: str) -> None:
    """Describe a compact language selector button."""
    set_button_purpose(button, LANGUAGE_BUTTON_TOOLTIPS[language])


def set_axis_selection_purpose(button: QAbstractButton, axis: str) -> None:
    """Describe a compact axis selection button."""
    set_button_purpose(button, AXIS_SELECTION_TOOLTIP.format(axis=axis))


def set_axis_view_purpose(button: QAbstractButton, axis: str) -> None:
    """Describe a compact camera-axis button."""
    set_button_purpose(button, AXIS_VIEW_TOOLTIP.format(axis=axis))


def set_color_picker_purpose(button: QAbstractButton, target: str) -> None:
    """Describe an icon-only color picker button."""
    set_button_purpose(button, COLOR_PICKER_TOOLTIP.format(target=target))


def set_color_swatch_purpose(button: QAbstractButton, target: str, color: str) -> None:
    """Describe an icon-only color swatch button."""
    set_button_purpose(button, COLOR_SWATCH_TOOLTIP.format(target=target, color=color))


def set_short_option_purpose(button: QAbstractButton, option: str) -> None:
    """Describe a compact option selector button."""
    set_button_purpose(button, SHORT_OPTION_TOOLTIP.format(option=option))


def set_sample_selection_purpose(button: QAbstractButton, sample: str) -> None:
    """Describe a compact sample selector button."""
    set_button_purpose(button, SAMPLE_SELECTION_TOOLTIP.format(sample=sample))

