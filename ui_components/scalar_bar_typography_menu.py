"""Shared scalar-ruler typography menu builder."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

from ui_components.render_style_constants import (
    SCALAR_BAR_FONT_OPTIONS,
    SCALAR_BAR_FONT_SIZE_OPTIONS,
    SCALAR_BAR_TEXT_COLORS,
)


def add_scalar_bar_typography_actions(owner, menu: QMenu) -> None:
    """Add font, size, color, bold, and italic actions from one source."""
    menu.addMenu(_font_menu(owner, menu))
    menu.addMenu(_font_size_menu(owner, menu))
    menu.addMenu(_text_color_menu(owner, menu))
    menu.addSeparator()
    menu.addAction(_toggle_action(
        "Bold", menu, getattr(owner, "scalar_bar_text_bold", False), owner._set_scalar_bar_text_bold
    ))
    menu.addAction(_toggle_action(
        "Italic", menu, getattr(owner, "scalar_bar_text_italic", False), owner._set_scalar_bar_text_italic
    ))


def _font_menu(owner, parent: QMenu) -> QMenu:
    menu = QMenu("Font", parent)
    current = str(getattr(owner, "scalar_bar_font_family", "times") or "times").lower()
    for key, label, _files in SCALAR_BAR_FONT_OPTIONS:
        menu.addAction(_choice_action(label, menu, key == current, owner._set_scalar_bar_font_family, key))
    return menu


def _font_size_menu(owner, parent: QMenu) -> QMenu:
    menu = QMenu("Font Size", parent)
    current = int(getattr(owner, "scalar_bar_font_size", 10) or 10)
    for size in SCALAR_BAR_FONT_SIZE_OPTIONS:
        menu.addAction(_choice_action(f"{size} pt", menu, size == current, owner._set_scalar_bar_font_size, size))
    return menu


def _text_color_menu(owner, parent: QMenu) -> QMenu:
    menu = QMenu("Text Color", parent)
    current = str(getattr(owner, "scalar_bar_text_color", "#2A2A2A") or "#2A2A2A")
    for key, label, color in SCALAR_BAR_TEXT_COLORS:
        menu.addAction(_choice_action(label, menu, current in {key, color}, owner._set_scalar_bar_text_color, color))
    return menu


def _choice_action(label: str, parent: QMenu, checked: bool, setter: Callable, value) -> QAction:
    action = QAction(label, parent)
    action.setCheckable(True)
    action.setChecked(checked)
    action.triggered.connect(lambda _checked=False: setter(value))
    return action


def _toggle_action(label: str, parent: QMenu, checked: bool, setter: Callable[[bool], None]) -> QAction:
    action = QAction(label, parent)
    action.setCheckable(True)
    action.setChecked(bool(checked))
    action.triggered.connect(lambda selected: setter(bool(selected)))
    return action
