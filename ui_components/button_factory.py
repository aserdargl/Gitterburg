from __future__ import annotations

"""Centralized button builders for UI construction."""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QPushButton, QSizePolicy

from constants import (
    ACTION_BUTTON_HEIGHT,
    MULTIPLE_SAMPLE_BUTTON_HEIGHT,
    MULTIPLE_SAMPLE_BUTTON_WIDTH,
    MULTIPLE_TOOL_BUTTON_HEIGHT,
    MULTIPLE_TOOL_BUTTON_WIDTH,
    MULTIPLE_VARIANT_BUTTON_HEIGHT,
    MULTIPLE_VARIANT_BUTTON_WIDTHS,
)
from .button_styles import (
    ButtonFamily,
    action_button_style,
    axis_button_style,
    coordinate_button_style,
    display_toggle_button_style,
    equation_toggle_button_style,
    family_for_action_color,
    header_button_style,
    merge_method_button_style,
    multiple_sample_button_style,
    multiple_tool_button_style,
    multiple_variant_button_style,
    set_button_family,
    view_tool_button_style,
)
from .compact_button_tooltips import set_axis_selection_purpose, set_sample_selection_purpose
from .compact_button_tooltips import set_button_purpose
from .icon_button_constants import HEADER_ICON_BUTTON_SIZE, HEADER_ICON_SIZE, ICON_BUTTON_MARKER, IconName
from .icon_catalog import load_icon


def _set_button_family(button: QPushButton, family: ButtonFamily) -> None:
    """Set semantic button family marker."""
    set_button_family(button, family)


def _apply_stylesheet(button: QPushButton, style: str) -> None:
    """Apply stylesheet text to the button."""
    button.setStyleSheet(style)


def make_header_button(text: str, color: str, width: int, *, height: int = 26, font_size: int = 14, font_weight: int = 400) -> QPushButton:
    """Build a header-level action button with shared sizing and family."""
    button = QPushButton(text)
    button.setFixedSize(width, height)
    button.setProperty("_gitterburg_header_button", True)
    _set_button_family(button, ButtonFamily.HEADER_ACTION)
    _apply_stylesheet(button, header_button_style(color, font_size, font_weight))
    return button


def make_header_icon_button(icon: IconName, purpose: str, color: str) -> QPushButton:
    """Build a compact icon-only header action with accessible purpose text."""
    button = make_header_button("", color, HEADER_ICON_BUTTON_SIZE, height=HEADER_ICON_BUTTON_SIZE)
    button.setIcon(load_icon(icon))
    button.setIconSize(QSize(HEADER_ICON_SIZE, HEADER_ICON_SIZE))
    button.setProperty(ICON_BUTTON_MARKER, True)
    set_button_purpose(button, purpose)
    return button

def make_action_button(text: str, color: str) -> QPushButton:
    """Build a shared action button with semantic family and height."""
    button = QPushButton(text)
    button.setFixedHeight(ACTION_BUTTON_HEIGHT)
    button.setMinimumWidth(86)
    button.setProperty("_gitterburg_keep_fixed_height", True)
    button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    button.setProperty("_gitterburg_button_action", True)
    _set_button_family(button, family_for_action_color(color))
    _apply_stylesheet(button, action_button_style(color, 11))
    return button


def make_axis_toggle_button(text: str, active: bool, font_px: int = 10, checked: bool | None = None) -> QPushButton:
    """Build an axis toggle button shared by multiple toolchains."""
    button = QPushButton(text)
    button.setCheckable(True)
    button.setFixedSize(30, 25)
    set_axis_selection_purpose(button, text)
    _set_button_family(button, ButtonFamily.AXIS)
    _apply_stylesheet(button, axis_button_style(checked=checked, active=active, font_px=font_px))
    return button


def make_display_toggle_button(
    text: str,
    active: bool = False,
    *,
    width: int = 68,
    height: int = 25,
    checked_color: str | None = None,
) -> QPushButton:
    """Build a shared display toggle button."""
    button = QPushButton(text)
    button.setFixedSize(width, height)
    _set_button_family(button, ButtonFamily.DISPLAY_TOGGLE)
    _apply_stylesheet(button, display_toggle_button_style(active, checked_color=checked_color))
    return button


def make_view_tool_button(text: str, *, active: bool = False, checked: bool = False, width: int = 65, height: int = 25) -> QPushButton:
    """Build a shared viewport toggle button."""
    button = QPushButton(text)
    button.setCheckable(True)
    button.setChecked(checked)
    button.setFixedSize(width, height)
    _set_button_family(button, ButtonFamily.VIEW_TOOL)
    _apply_stylesheet(button, view_tool_button_style(active))
    return button


def make_coordinate_button(text: str, active: bool, *, family: ButtonFamily = ButtonFamily.COORDINATE_OPTION, font_px: int = 11) -> QPushButton:
    """Build a shared coordinate selector button."""
    button = QPushButton(text)
    button.setMaximumWidth(76)
    button.setFixedHeight(24)
    button.setCheckable(True)
    button.setChecked(active)
    _set_button_family(button, family)
    _apply_stylesheet(button, coordinate_button_style(active, font_px))
    return button


def make_merge_method_button(text: str, active: bool, font_px: int = 11) -> QPushButton:
    """Build a shared merge method toggle button."""
    button = QPushButton(text)
    button.setCheckable(True)
    button.setFixedSize(56, 24)
    _set_button_family(button, ButtonFamily.MERGE_METHOD)
    _apply_stylesheet(button, merge_method_button_style(active, font_px))
    return button


def make_equation_toggle_button(text: str, active: bool, font_px: int = 11) -> QPushButton:
    """Build a shared equation toggle button."""
    button = QPushButton(text)
    button.setCheckable(True)
    button.setChecked(active)
    button.setFixedSize(74, 28)
    button.setProperty("_gitterburg_equation_toggle", True)
    _set_button_family(button, ButtonFamily.EQUATION_TOGGLE)
    _apply_stylesheet(button, equation_toggle_button_style(active, font_px))
    return button


def make_multiple_sample_button(text: str, active: bool = False) -> QPushButton:
    """Build a Multiple sample selector button."""
    button = QPushButton(text)
    button.setCheckable(True)
    button.setFixedSize(MULTIPLE_SAMPLE_BUTTON_WIDTH, MULTIPLE_SAMPLE_BUTTON_HEIGHT)
    set_sample_selection_purpose(button, text)
    _set_button_family(button, ButtonFamily.MULTIPLE_SAMPLE)
    _apply_stylesheet(button, multiple_sample_button_style(active))
    return button


def make_multiple_tool_button(text: str, color: str) -> QPushButton:
    """Build a Multiple compact command button."""
    button = QPushButton(text)
    button.setFixedSize(MULTIPLE_TOOL_BUTTON_WIDTH, MULTIPLE_TOOL_BUTTON_HEIGHT)
    _set_button_family(button, ButtonFamily.MULTIPLE_TOOL)
    _apply_stylesheet(button, multiple_tool_button_style(color))
    return button


def make_multiple_variant_button(text: str, active: bool = False) -> QPushButton:
    """Build a Multiple embedded variant selector button."""
    button = QPushButton(text)
    button.setCheckable(True)
    button.setFixedSize(MULTIPLE_VARIANT_BUTTON_WIDTHS.get(text, 82), MULTIPLE_VARIANT_BUTTON_HEIGHT)
    _set_button_family(button, ButtonFamily.MULTIPLE_VARIANT)
    _apply_stylesheet(button, multiple_variant_button_style(active, font_px=9))
    return button
