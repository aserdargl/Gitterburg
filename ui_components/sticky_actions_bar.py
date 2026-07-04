from __future__ import annotations

from typing import Any, Protocol

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from constants import (
    ACTION_BUTTON_HEIGHT,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    C_BTN_RED,
    MESH_INPUT_MIN_POINTS,
    MESH_INPUT_UI_MAX_POINTS,
    MESH_UNIT_COMBO_COMPACT_PROPERTY,
    MESH_UNIT_COMBO_WIDTH,
    STICKY_ACTION_BUTTON_WIDTH,
    STICKY_ACTIONS_BACKGROUND,
    STICKY_ACTIONS_BORDER,
    STICKY_ACTIONS_BOTTOM_GAP,
    STICKY_ACTIONS_DIVIDER_HEIGHT,
    STICKY_ACTIONS_HEADER_SPACING,
    STICKY_ACTIONS_SIDE_GAP,
    STICKY_ACTIONS_TOP_GAP,
    STICKY_ACTIONS_WIDTH,
    STICKY_AUTO_MESH_BUTTON_TEXT,
    STICKY_AUTO_MESH_BUTTON_WIDTH,
    STICKY_CAD_MESH_BUTTON_WIDTH,
    STICKY_GENERATE_ALL_BUTTON_TEXT,
    STICKY_MESH_INPUT_WIDTH,
)
from localization import UI_LABELS
from services.mesh_spacing import mesh_spacing_unit_items
from ui_components.button_styles import tight_action_button_style
from ui_components.sticky_actions_bar_constants import (
    STICKY_ACTION_ROW_SPACING,
    STICKY_CAD_MESH_BUTTON_TEXT,
    STICKY_CAD_MESH_BUTTON_TOOLTIP,
    STICKY_DIVIDER_OBJECT_NAME,
    STICKY_DOCK_OBJECT_NAME,
    STICKY_HEADER_BOTTOM_SPACING,
    STICKY_HEADER_CONTROL_HEIGHT,
    STICKY_MESH_AUTO_TOOLTIP,
    STICKY_MESH_DEFAULT_UNIT,
    STICKY_MESH_INPUT_DECIMALS,
    STICKY_MESH_INPUT_STEP,
    STICKY_MESH_LABEL_STYLE,
    STICKY_MESH_LABEL_TEXT,
    STICKY_MESH_LINE_EDIT_STYLE,
    STICKY_MESH_SPINBOX_STYLE,
    STICKY_MESH_UNIT_COMBO_STYLE,
)


class StickyActionOwner(Protocol):
    """Methods and attributes required by the shared sticky action builder."""

    current_mode: str
    page_builder: Any

    def _on_sticky_mesh_auto_toggled(self, checked: bool) -> None:
        """Handle Auto Mesh state changes."""

    def _on_sticky_mesh_changed(self, value: float) -> None:
        """Handle sticky mesh value changes."""

    def _on_sticky_mesh_unit_changed(self, unit: str) -> None:
        """Handle sticky mesh unit changes."""

    def _style_sticky_cad_mesh_button(self, active: bool) -> None:
        """Style the CAD mesh toggle."""

    def apply_sticky_mesh_to_cad_regions(self) -> None:
        """Apply sticky mesh spacing to CAD regions."""

    def clear_current_model(self) -> None:
        """Clear the current generated model."""

    def run_generator(self, mode: str, preview: bool = False) -> None:
        """Run generation for the active mode."""

    def generate_all_current_mode(self) -> None:
        """Run the shared Generate All action for the active mode."""

    def save_current_stl(self) -> None:
        """Export the current model."""


def build_sticky_actions_bar(owner: StickyActionOwner, layout: QVBoxLayout) -> None:
    """Build the shared lower action dock for the left panel."""
    dock = _make_dock()
    owner.sticky_actions_group = dock
    outer = QVBoxLayout(dock)
    _configure_outer_layout(outer)
    _add_divider(outer)
    _add_header_row(owner, outer)
    _add_actions_row(owner, outer)
    layout.addWidget(dock, 0)


def _make_dock() -> QWidget:
    dock = QWidget()
    dock.setObjectName(STICKY_DOCK_OBJECT_NAME)
    dock.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    dock.setStyleSheet(_dock_style())
    return dock


def _dock_style() -> str:
    return (
        f"QWidget#{STICKY_DOCK_OBJECT_NAME} {{ "
        f"background: {STICKY_ACTIONS_BACKGROUND}; "
        f"border-top: 1px solid {STICKY_ACTIONS_BORDER}; }}"
    )


def _configure_outer_layout(outer: QVBoxLayout) -> None:
    outer.setContentsMargins(
        STICKY_ACTIONS_SIDE_GAP, 0, 0, STICKY_ACTIONS_BOTTOM_GAP
    )
    outer.setSpacing(0)


def _add_divider(outer: QVBoxLayout) -> None:
    divider = QFrame()
    divider.setObjectName(STICKY_DIVIDER_OBJECT_NAME)
    divider.setFixedHeight(STICKY_ACTIONS_DIVIDER_HEIGHT)
    divider.setStyleSheet(_divider_style())
    divider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    outer.addWidget(divider)
    outer.addSpacing(STICKY_ACTIONS_TOP_GAP)


def _divider_style() -> str:
    return (
        f"QFrame#{STICKY_DIVIDER_OBJECT_NAME} {{ "
        f"background: {STICKY_ACTIONS_BORDER}; border: none; }}"
    )


def _add_header_row(owner: StickyActionOwner, outer: QVBoxLayout) -> None:
    header_widget = _row_widget()
    header_row = QHBoxLayout(header_widget)
    _configure_row_layout(header_row, STICKY_ACTIONS_HEADER_SPACING)
    header_row.addWidget(_make_generate_all_button(owner))
    header_row.addWidget(_make_auto_mesh_button(owner))
    header_row.addWidget(_make_cad_mesh_button(owner))
    header_row.addWidget(_make_mesh_label())
    header_row.addWidget(_make_mesh_input(owner), 0, Qt.AlignmentFlag.AlignRight)
    header_row.addWidget(_make_mesh_unit_combo(owner), 0, Qt.AlignmentFlag.AlignRight)
    header_row.addStretch(1)
    outer.addWidget(header_widget, 0, Qt.AlignmentFlag.AlignLeft)
    outer.addSpacing(STICKY_HEADER_BOTTOM_SPACING)


def _row_widget() -> QWidget:
    widget = QWidget()
    widget.setMinimumWidth(STICKY_ACTIONS_WIDTH)
    widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return widget


def _configure_row_layout(row: QHBoxLayout, spacing: int) -> None:
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(spacing)


def _make_generate_all_button(owner: StickyActionOwner):
    owner.sticky_generate_all_btn = owner.page_builder._make_action_button(STICKY_GENERATE_ALL_BUTTON_TEXT, C_BTN_GREEN)
    _set_sticky_action_button_size(owner.sticky_generate_all_btn, STICKY_ACTION_BUTTON_WIDTH)
    owner.sticky_generate_all_btn.setStyleSheet(tight_action_button_style(C_BTN_GREEN, owner.page_builder._action_button_font_px()))
    owner.sticky_generate_all_btn.clicked.connect(owner.generate_all_current_mode)
    owner.sticky_generate_all_btn.setVisible(False)
    return owner.sticky_generate_all_btn


def _make_auto_mesh_button(owner: StickyActionOwner):
    owner.sticky_mesh_auto_btn = owner.page_builder._make_action_button(STICKY_AUTO_MESH_BUTTON_TEXT, C_BTN_GREEN)
    owner.sticky_mesh_auto_btn.setCheckable(True)
    _set_sticky_action_button_size(owner.sticky_mesh_auto_btn, STICKY_AUTO_MESH_BUTTON_WIDTH)
    owner.sticky_mesh_auto_btn.setStyleSheet(tight_action_button_style(C_BTN_GREEN, owner.page_builder._action_button_font_px()))
    owner.sticky_mesh_auto_btn.setToolTip(STICKY_MESH_AUTO_TOOLTIP)
    owner.sticky_mesh_auto_btn.toggled.connect(owner._on_sticky_mesh_auto_toggled)
    return owner.sticky_mesh_auto_btn


def _make_cad_mesh_button(owner: StickyActionOwner):
    owner.sticky_cad_mesh_btn = owner.page_builder._make_action_button(STICKY_CAD_MESH_BUTTON_TEXT, C_BTN_BLUE)
    owner.sticky_cad_mesh_btn.setCheckable(True)
    owner.sticky_cad_mesh_btn.setFixedSize(STICKY_CAD_MESH_BUTTON_WIDTH, STICKY_HEADER_CONTROL_HEIGHT)
    owner.sticky_cad_mesh_btn.setToolTip(STICKY_CAD_MESH_BUTTON_TOOLTIP)
    owner.sticky_cad_mesh_btn.setVisible(False)
    owner._style_sticky_cad_mesh_button(False)
    return owner.sticky_cad_mesh_btn


def _make_mesh_label() -> QLabel:
    label = QLabel(STICKY_MESH_LABEL_TEXT)
    label.setStyleSheet(STICKY_MESH_LABEL_STYLE)
    return label


def _make_mesh_input(owner: StickyActionOwner) -> QDoubleSpinBox:
    owner.sticky_mesh_input = QDoubleSpinBox()
    _configure_mesh_input(owner.sticky_mesh_input)
    owner.sticky_mesh_input.valueChanged.connect(owner._on_sticky_mesh_changed)
    return owner.sticky_mesh_input


def _configure_mesh_input(spinbox: QDoubleSpinBox) -> None:
    spinbox.setRange(MESH_INPUT_MIN_POINTS, MESH_INPUT_UI_MAX_POINTS)
    spinbox.setDecimals(STICKY_MESH_INPUT_DECIMALS)
    spinbox.setSingleStep(STICKY_MESH_INPUT_STEP)
    spinbox.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
    spinbox.setAlignment(Qt.AlignmentFlag.AlignCenter)
    spinbox.setFixedWidth(STICKY_MESH_INPUT_WIDTH)
    spinbox.setFixedHeight(STICKY_HEADER_CONTROL_HEIGHT)
    spinbox.setStyleSheet(STICKY_MESH_SPINBOX_STYLE)
    spinbox.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
    spinbox.lineEdit().setStyleSheet(STICKY_MESH_LINE_EDIT_STYLE)


def _make_mesh_unit_combo(owner: StickyActionOwner) -> QComboBox:
    owner.sticky_mesh_unit_combo = QComboBox()
    owner.sticky_mesh_unit_combo.setProperty(MESH_UNIT_COMBO_COMPACT_PROPERTY, True)
    owner.sticky_mesh_unit_combo.addItems(list(mesh_spacing_unit_items()))
    owner.sticky_mesh_unit_combo.setCurrentText(STICKY_MESH_DEFAULT_UNIT)
    owner.sticky_mesh_unit_combo.setFixedSize(MESH_UNIT_COMBO_WIDTH, STICKY_HEADER_CONTROL_HEIGHT)
    owner.sticky_mesh_unit_combo.setStyleSheet(STICKY_MESH_UNIT_COMBO_STYLE)
    owner.sticky_mesh_unit_combo.currentTextChanged.connect(owner._on_sticky_mesh_unit_changed)
    return owner.sticky_mesh_unit_combo


def _add_actions_row(owner: StickyActionOwner, outer: QVBoxLayout) -> None:
    actions_row = _row_widget()
    actions_layout = QHBoxLayout(actions_row)
    _configure_row_layout(actions_layout, STICKY_ACTION_ROW_SPACING)
    _create_action_buttons(owner)
    _size_action_buttons(owner)
    _connect_action_buttons(owner)
    _append_action_buttons(owner, actions_layout)
    outer.addWidget(actions_row, 0, Qt.AlignmentFlag.AlignLeft)


def _create_action_buttons(owner: StickyActionOwner) -> None:
    owner.sticky_generate_btn = owner.page_builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
    owner.sticky_preview_btn = owner.page_builder._make_action_button(UI_LABELS["EN"]["preview"], C_BTN_BLUE)
    owner.sticky_save_btn = owner.page_builder._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
    owner.sticky_stop_btn = owner.page_builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)


def _size_action_buttons(owner: StickyActionOwner) -> None:
    for button in _action_buttons(owner):
        _set_sticky_action_button_size(button, STICKY_ACTION_BUTTON_WIDTH)


def _set_sticky_action_button_size(button: Any, width: int) -> None:
    button.setProperty("_gitterburg_keep_button_size", True)
    button.setFixedSize(width, ACTION_BUTTON_HEIGHT)


def _connect_action_buttons(owner: StickyActionOwner) -> None:
    owner.sticky_generate_btn.clicked.connect(lambda: owner.run_generator(owner.current_mode))
    owner.sticky_preview_btn.clicked.connect(lambda: owner.run_generator(owner.current_mode, preview=True))
    owner.sticky_save_btn.clicked.connect(owner.save_current_stl)
    owner.sticky_cad_mesh_btn.clicked.connect(owner.apply_sticky_mesh_to_cad_regions)
    owner.sticky_stop_btn.clicked.connect(owner.clear_current_model)


def _append_action_buttons(owner: StickyActionOwner, layout: QHBoxLayout) -> None:
    for button in _action_buttons(owner):
        layout.addWidget(button)


def _action_buttons(owner: StickyActionOwner) -> tuple[Any, ...]:
    return (
        owner.sticky_generate_btn,
        owner.sticky_preview_btn,
        owner.sticky_save_btn,
        owner.sticky_stop_btn,
    )
