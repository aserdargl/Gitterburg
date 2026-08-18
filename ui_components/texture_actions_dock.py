"""Fixed Texture Studio actions dock."""

from __future__ import annotations

from typing import Any, Protocol

from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from constants import (
    ACTION_BUTTON_HEIGHT,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    STICKY_ACTION_BUTTON_WIDTH,
    STICKY_ACTIONS_BACKGROUND,
    STICKY_ACTIONS_BORDER,
    STICKY_ACTIONS_BOTTOM_GAP,
    STICKY_ACTIONS_SIDE_GAP,
    STICKY_ACTIONS_TOP_GAP,
)
from services.texture.surface_style_catalog import TEXTURE_STUDIO_MODE
from ui_components.sticky_actions_bar_constants import STICKY_ACTION_ROW_SPACING
from ui_components.texture_studio_constants import (
    TEXTURE_APPLY_BUTTON_TEXT,
    TEXTURE_PREVIEW_BUTTON_TEXT,
    TEXTURE_STL_EXPORT_BUTTON_TEXT,
    TEXTURE_STL_EXPORT_BUTTON_TOOLTIP,
    TEXTURE_VISUAL_PREVIEW_BUTTON_WIDTH,
)

TEXTURE_ACTION_DOCK_OBJECT_NAME = "TextureActionsDock"


class TextureActionOwner(Protocol):
    """Methods and attributes required by the Texture action dock."""

    inputs: dict[str, Any]
    page_builder: Any

    def preview_texture_operation(self) -> None:
        """Preview the active Texture operation."""

    def apply_texture_operation(self) -> None:
        """Commit the active Texture operation."""

    def save_current_surface_mesh(self) -> None:
        """Export the current Texture surface."""

def build_texture_actions_dock(owner: TextureActionOwner, layout: QVBoxLayout) -> None:
    """Build the fixed Texture Studio command row."""
    dock = _make_dock()
    owner.texture_actions_group = dock
    row = _make_row(dock)
    buttons = _make_buttons(owner)
    _append_buttons(row, buttons)
    _register_buttons(owner, buttons)
    layout.addWidget(dock, 0)
    dock.hide()


def _make_dock() -> QWidget:
    dock = QWidget()
    dock.setObjectName(TEXTURE_ACTION_DOCK_OBJECT_NAME)
    dock.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    dock.setStyleSheet(_dock_style())
    return dock


def _dock_style() -> str:
    return (
        f"QWidget#{TEXTURE_ACTION_DOCK_OBJECT_NAME} {{ "
        f"background: {STICKY_ACTIONS_BACKGROUND}; "
        f"border-top: 1px solid {STICKY_ACTIONS_BORDER}; }}"
    )


def _make_row(dock: QWidget) -> QHBoxLayout:
    outer = QVBoxLayout(dock)
    outer.setContentsMargins(
        STICKY_ACTIONS_SIDE_GAP, STICKY_ACTIONS_TOP_GAP, 0, STICKY_ACTIONS_BOTTOM_GAP
    )
    row = QHBoxLayout()
    row.setSpacing(STICKY_ACTION_ROW_SPACING)
    outer.addLayout(row)
    return row


def _make_buttons(owner: TextureActionOwner) -> dict[str, Any]:
    buttons = {
        "preview": owner.page_builder._make_action_button(TEXTURE_PREVIEW_BUTTON_TEXT, C_BTN_BLUE),
        "apply": owner.page_builder._make_action_button(TEXTURE_APPLY_BUTTON_TEXT, C_BTN_GREEN),
        "export": owner.page_builder._make_action_button(TEXTURE_STL_EXPORT_BUTTON_TEXT, C_BTN_BEIGE),
    }
    _configure_buttons(owner, buttons)
    return buttons


def _configure_buttons(owner: TextureActionOwner, buttons: dict[str, Any]) -> None:
    for button in buttons.values():
        button.setFixedSize(STICKY_ACTION_BUTTON_WIDTH, ACTION_BUTTON_HEIGHT)
        button.setProperty("_gitterburg_keep_button_size", True)
    buttons["preview"].setFixedWidth(TEXTURE_VISUAL_PREVIEW_BUTTON_WIDTH)
    buttons["export"].setToolTip(TEXTURE_STL_EXPORT_BUTTON_TOOLTIP)
    buttons["preview"].clicked.connect(owner.preview_texture_operation)
    buttons["apply"].clicked.connect(owner.apply_texture_operation)
    buttons["export"].clicked.connect(owner.save_current_surface_mesh)


def _append_buttons(row: QHBoxLayout, buttons: dict[str, Any]) -> None:
    for name in ("preview", "apply", "export"):
        row.addWidget(buttons[name])
    row.addStretch(1)


def _register_buttons(owner: TextureActionOwner, buttons: dict[str, Any]) -> None:
    for name, button in buttons.items():
        owner.inputs[f"{TEXTURE_STUDIO_MODE}_{name}_btn"] = button
