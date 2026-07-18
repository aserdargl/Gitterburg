from __future__ import annotations

"""Shared collapsible button group for compact parameter panels."""

from collections.abc import Sequence

from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from constants import (
    C_BTN_BLUE,
    COLLAPSIBLE_GROUP_COLLAPSED_TITLE_PREFIX,
    COLLAPSIBLE_GROUP_EXPANDED_TITLE_PREFIX,
)
from .button_styles import ButtonFamily, set_button_family

PARAMETER_MENU_BUTTON_HEIGHT = 26
PARAMETER_MENU_BUTTON_WIDTH = 86
PARAMETER_MENU_MARGIN = 8
PARAMETER_MENU_SPACING = 5
PARAMETER_MENU_ACTION_SPACING = 4


def create_parameter_menu_group(
    title: str,
    expanded: bool = False,
    actions: Sequence[QWidget] | None = None,
) -> tuple[QWidget, QVBoxLayout, QToolButton]:
    """Create a compact button row that expands a parameter content panel."""
    host = _host_widget()
    content = _content_frame(expanded)
    button = _menu_button(title)
    button.toggled.connect(content.setVisible)
    button.toggled.connect(lambda checked, item=button, value=title: _sync_menu_button_text(item, value, checked))
    button.setChecked(expanded)
    host.layout().addWidget(_button_row(button, actions or ()))
    host.layout().addWidget(content)
    return host, content.layout(), button


def _host_widget() -> QWidget:
    host = QWidget()
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    return host


def _button_row(button: QToolButton, actions: Sequence[QWidget]) -> QWidget:
    row_widget = QWidget()
    row = QHBoxLayout(row_widget)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(PARAMETER_MENU_ACTION_SPACING)
    row.addWidget(button)
    for action in actions:
        row.addWidget(action)
    row.addStretch()
    return row_widget


def _content_frame(expanded: bool) -> QFrame:
    frame = QFrame()
    frame.setObjectName("ParameterMenuContent")
    frame.setVisible(expanded)
    frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    frame.setLayout(QVBoxLayout())
    frame.layout().setContentsMargins(PARAMETER_MENU_MARGIN, PARAMETER_MENU_MARGIN, PARAMETER_MENU_MARGIN, PARAMETER_MENU_MARGIN)
    frame.layout().setSpacing(PARAMETER_MENU_SPACING)
    frame.setStyleSheet(_content_style())
    return frame


def _menu_button(title: str) -> QToolButton:
    button = QToolButton()
    _sync_menu_button_text(button, title, False)
    button.setCheckable(True)
    set_button_family(button, ButtonFamily.COMPACT_TOGGLE)
    button.setFixedSize(PARAMETER_MENU_BUTTON_WIDTH, PARAMETER_MENU_BUTTON_HEIGHT)
    button.setStyleSheet(_button_style())
    return button


def _sync_menu_button_text(button: QToolButton, title: str, expanded: bool) -> None:
    marker = COLLAPSIBLE_GROUP_EXPANDED_TITLE_PREFIX if expanded else COLLAPSIBLE_GROUP_COLLAPSED_TITLE_PREFIX
    button.setText(f"{title} {marker}")


def _button_style() -> str:
    return (
        f"QToolButton {{ background:{C_BTN_BLUE}; color:white; font-weight:700; border-radius:5px; "
        "border:1px solid #1C3555; padding:0px 8px; }}"
        "QToolButton::menu-indicator { image: none; width: 0px; }"
        "QToolButton:hover { background:#365F90; }"
        "QToolButton:checked { background:#274E78; }"
    )


def _content_style() -> str:
    return (
        "QFrame#ParameterMenuContent { background:#FCFBF5; border:1px solid #D5C9AC; "
        "border-radius:6px; }"
    )
