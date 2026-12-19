from __future__ import annotations

from typing import Any, Protocol

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLayout, QMenu,
    QPushButton, QSizePolicy, QStyle, QStyleOptionComboBox, QStylePainter,
    QWidget,
)

from constants import (
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    MESH_INPUT_MIN_POINTS,
    MESH_INPUT_UI_MAX_POINTS,
    MESH_UNIT_COMBO_COMPACT_PROPERTY,
    MESH_UNIT_COMBO_WIDTH,
    STICKY_AUTO_MESH_BUTTON_TEXT,
    STICKY_MESH_INPUT_WIDTH,
)
from localization import UI_LABELS
from services.mesh_spacing import mesh_spacing_unit_items
from services.mesh_auto_spacing_constants import AUTO_MESH_DEFAULT_QUALITY, AUTO_MESH_QUALITY_ITEMS, AUTO_MESH_QUALITY_KEY
from ui_components import _NoScrollComboBox
from ui_components.button_styles import menu_popup_style, tight_action_button_style
from ui_components.sticky_actions_bar_constants import (
    STICKY_CAD_MESH_BUTTON_TEXT,
    STICKY_CAD_MESH_BUTTON_TOOLTIP,
    STICKY_DOCK_OBJECT_NAME,
    STICKY_HEADER_CONTROL_HEIGHT,
    STICKY_MESH_AUTO_TOOLTIP,
    STICKY_MESH_DEFAULT_UNIT,
    STICKY_MESH_INPUT_DECIMALS,
    STICKY_MESH_INPUT_STEP,
    STICKY_MESH_LINE_EDIT_STYLE,
    STICKY_MESH_SPINBOX_STYLE,
    STICKY_MESH_UNIT_TEXT_STYLE,
    STICKY_SURFACE_EXPORT_BUTTON_TEXT,
    STICKY_STL_EXPORT_BUTTON_TEXT,
    STICKY_3MF_EXPORT_BUTTON_TEXT,
    STICKY_SURFACE_EXPORT_BUTTON_TOOLTIP,
    STICKY_STEP_SOLID_BUTTON_TEXT,
    STICKY_STEP_SOLID_BUTTON_TOOLTIP,
)
from .command_button import configure_command_button
from .command_bar import retain_command_slot
from .form_controls import FORM_UNIT_SPACING, KEEP_FORM_WIDTH
from .native_workbench import create_mode_stack
from .command_bar_constants import (
    COMMAND_BAR_SPACING, COMMAND_CONTROL_PROPERTY, COMMAND_NEUTRAL,
    COMMAND_BUTTON_PRIMARY_WIDTH, COMMAND_PRIMARY,
)
from .production_model_button import build_production_model_button
from .texture_actions_dock import apply_workspace
from services.production_model_constants import PRODUCTION_BUTTON_WIDTH


class StickyActionOwner(Protocol):
    """Methods and attributes required by the shared sticky action builder."""

    current_mode: str
    generation_format: str
    page_builder: Any

    def _on_sticky_mesh_auto_toggled(self, checked: bool) -> None:
        """Handle Auto Mesh state changes."""

    def _on_auto_mesh_quality_changed(self, index: int) -> None:
        """Refresh automatic spacing after a quality selection."""

    def _on_sticky_mesh_changed(self, value: float) -> None:
        """Handle sticky mesh value changes."""

    def _on_sticky_mesh_unit_changed(self, unit: str) -> None:
        """Handle sticky mesh unit changes."""

    def _style_sticky_cad_mesh_button(self, active: bool) -> None:
        """Style the CAD mesh toggle."""

    def _bind_left_panel_state_save_widget(self, widget: QWidget) -> None:
        """Bind persistent state saving for a shared control."""

    def apply_sticky_mesh_to_cad_regions(self) -> None:
        """Apply sticky mesh spacing to CAD regions."""

    def save_current_surface_mesh(self) -> None:
        """Export the current model as a standard surface mesh."""

    def save_selected_generation_format(self) -> None:
        """Export the current product using the selected generation format."""

    def save_current_stl_mesh(self) -> None:
        """Export the current committed mesh directly as STL."""

    def save_current_3mf_mesh(self) -> None:
        """Export the current committed mesh directly as 3MF."""

    def save_current_step_solid(self) -> None:
        """Export the current model as a validated STEP B-Rep solid."""


def build_command_bar_controls(owner: StickyActionOwner, layout: QHBoxLayout, actions: QHBoxLayout) -> None:
    """Build mesh and generation groups in the shared bottom command bar."""
    _initialize_action_buttons(owner)
    generation_slot = _add_command_slot(layout)
    _add_generation_group(owner, generation_slot)
    configure_command_button(owner.sticky_output_btn, 76, bottom=True)
    retain_command_slot(owner.sticky_output_btn)
    layout.addWidget(owner.sticky_output_btn)
    configure_command_button(owner.production_model_btn, PRODUCTION_BUTTON_WIDTH, COMMAND_NEUTRAL, bottom=True)
    retain_command_slot(owner.production_model_btn)
    layout.addWidget(owner.production_model_btn)
    owner.mesh_command_slot = _add_command_slot(layout)
    dock = _make_dock()
    owner.sticky_actions_group = dock
    _add_secondary_controls(owner, QHBoxLayout(dock))
    retain_command_slot(dock)
    owner.mesh_command_slot.addWidget(dock, 0, 0)
    layout.addWidget(owner.build_workspace_objects_button())
    layout.addLayout(actions)
    cad_mesh = owner.sticky_cad_mesh_btn
    configure_command_button(cad_mesh, 56, bottom=True)
    owner._style_sticky_cad_mesh_button(False)
    retain_command_slot(cad_mesh)
    layout.addWidget(cad_mesh)
    _connect_generation_buttons(owner)


def _add_command_slot(layout: QHBoxLayout) -> QGridLayout:
    """Share one footprint between mutually exclusive workspace controls."""
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    layout.addLayout(grid)
    return grid


def _add_generation_group(owner: StickyActionOwner, layout: QGridLayout) -> None:
    owner.generation_actions_group = QWidget()
    generation = QHBoxLayout(owner.generation_actions_group)
    generation.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
    generation.setContentsMargins(0, 0, 0, 0)
    button = owner.sticky_generate_btn
    configure_command_button(button, COMMAND_BUTTON_PRIMARY_WIDTH, COMMAND_PRIMARY, bottom=True)
    button.setProperty("commandFixedSlot", True)
    retain_command_slot(button)
    generation.addWidget(button)
    retain_command_slot(owner.generation_actions_group)
    layout.addWidget(owner.generation_actions_group, 0, 0, Qt.AlignmentFlag.AlignLeft)


def _initialize_action_buttons(owner: StickyActionOwner) -> None:
    _make_auto_mesh_button(owner)
    _create_generation_buttons(owner)
    _make_cad_mesh_button(owner)


def set_status_action_buttons_visible(owner: StickyActionOwner, visible: bool) -> None:
    """Keep shared generation actions aligned with mode availability."""
    for button in _action_buttons(owner):
        button.setVisible(visible)


def _make_dock() -> QWidget:
    dock = QWidget()
    dock.setObjectName(STICKY_DOCK_OBJECT_NAME)
    dock.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    return dock


def _add_secondary_controls(owner: StickyActionOwner, row: QHBoxLayout) -> None:
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(COMMAND_BAR_SPACING)
    configure_command_button(owner.sticky_mesh_auto_btn, 54, bottom=True)
    retain_command_slot(owner.sticky_mesh_auto_btn)
    row.addWidget(owner.sticky_mesh_auto_btn)
    value_group = QWidget(row.parentWidget())
    value_group.setFixedWidth(STICKY_MESH_INPUT_WIDTH + FORM_UNIT_SPACING + MESH_UNIT_COMBO_WIDTH)
    value_row = QHBoxLayout(value_group)
    value_row.setContentsMargins(0, 0, 0, 0)
    value_row.setSpacing(FORM_UNIT_SPACING)
    owner.sticky_mesh_value_stack = create_mode_stack(value_group, 0)
    owner.sticky_mesh_value_stack.setFixedSize(STICKY_MESH_INPUT_WIDTH, STICKY_HEADER_CONTROL_HEIGHT)
    owner.sticky_mesh_value_stack.addWidget(_make_mesh_input(owner))
    owner.sticky_mesh_value_stack.addWidget(_make_auto_mesh_quality_combo(owner))
    value_row.addWidget(owner.sticky_mesh_value_stack)
    value_row.addWidget(_make_mesh_unit_combo(owner))
    row.addWidget(value_group)


class MeshQualityComboBox(_NoScrollComboBox):
    """Show the spacing in the closed combo while preserving saved quality names."""

    def __init__(self):
        super().__init__()
        self.spacing_text = ""

    def set_spacing(self, value, unit):
        self.spacing_text = f"{value:.4g}" if 0 < value < .01 else f"{value:.2f}"
        self.setAccessibleDescription(f"Calculated mesh spacing: {self.spacing_text} {unit}")
        self.update()

    def init_display_style_option(self, option):
        super().initStyleOption(option)
        if self.spacing_text:
            option.currentText = f"{option.currentText} ({self.spacing_text})"

    def paintEvent(self, event):
        option = QStyleOptionComboBox()
        self.init_display_style_option(option)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)


def _make_auto_mesh_quality_combo(owner: StickyActionOwner) -> QComboBox:
    combo = MeshQualityComboBox()
    combo.setProperty(COMMAND_CONTROL_PROPERTY, True)
    combo.setProperty(KEEP_FORM_WIDTH, True)
    for label, value in AUTO_MESH_QUALITY_ITEMS:
        combo.addItem(label, value)
    combo.setCurrentIndex(combo.findData(AUTO_MESH_DEFAULT_QUALITY))
    combo.setFixedSize(STICKY_MESH_INPUT_WIDTH, STICKY_HEADER_CONTROL_HEIGHT)
    combo.setAccessibleName("Auto Mesh quality")
    combo.setToolTip("Auto Mesh quality: Fine gives more detail; Coarse uses fewer mesh points.")
    owner.sticky_mesh_quality_combo = combo
    owner.inputs[AUTO_MESH_QUALITY_KEY] = combo
    combo.currentIndexChanged.connect(owner._on_auto_mesh_quality_changed)
    owner._bind_left_panel_state_save_widget(combo)
    return combo


def _make_auto_mesh_button(owner: StickyActionOwner):
    owner.sticky_mesh_auto_btn = owner.page_builder._make_action_button(STICKY_AUTO_MESH_BUTTON_TEXT, C_BTN_GREEN)
    owner.sticky_mesh_auto_btn.setCheckable(True)
    owner.sticky_mesh_auto_btn.setStyleSheet(tight_action_button_style(C_BTN_GREEN, owner.page_builder._action_button_font_px()))
    owner.sticky_mesh_auto_btn.setToolTip(STICKY_MESH_AUTO_TOOLTIP)
    owner.sticky_mesh_auto_btn.toggled.connect(owner._on_sticky_mesh_auto_toggled)
    return owner.sticky_mesh_auto_btn


def _make_cad_mesh_button(owner: StickyActionOwner):
    owner.sticky_cad_mesh_btn = owner.page_builder._make_action_button(STICKY_CAD_MESH_BUTTON_TEXT, C_BTN_BLUE)
    owner.sticky_cad_mesh_btn.setCheckable(True)
    owner.sticky_cad_mesh_btn.setToolTip(STICKY_CAD_MESH_BUTTON_TOOLTIP)
    owner.sticky_cad_mesh_btn.setVisible(False)
    return owner.sticky_cad_mesh_btn


def _make_mesh_input(owner: StickyActionOwner) -> QDoubleSpinBox:
    owner.sticky_mesh_input = QDoubleSpinBox()
    _configure_mesh_input(owner.sticky_mesh_input)
    owner.sticky_mesh_input.setAccessibleName("Mesh spacing")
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
    owner.sticky_mesh_unit_combo.setStyleSheet(STICKY_MESH_UNIT_TEXT_STYLE)
    owner.sticky_mesh_unit_combo.currentTextChanged.connect(owner._on_sticky_mesh_unit_changed)
    return owner.sticky_mesh_unit_combo


def _create_generation_buttons(owner: StickyActionOwner) -> None:
    owner.sticky_generate_btn = owner.page_builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
    owner.sticky_save_btn = owner.page_builder._make_action_button(STICKY_SURFACE_EXPORT_BUTTON_TEXT, C_BTN_BLUE)
    owner.sticky_save_btn.setToolTip(STICKY_SURFACE_EXPORT_BUTTON_TOOLTIP)
    owner.sticky_step_solid_btn = owner.page_builder._make_action_button(STICKY_STEP_SOLID_BUTTON_TEXT, C_BTN_BEIGE)
    owner.sticky_step_solid_btn.setToolTip(STICKY_STEP_SOLID_BUTTON_TOOLTIP)
    owner.sticky_output_btn = _make_output_button(owner)
    owner.production_model_btn = build_production_model_button(owner)


def _make_output_button(owner: StickyActionOwner):
    button = QPushButton("Export")
    button.setToolTip("Export")
    button.setAccessibleName("Export")
    button.setObjectName("outputMenuButton")
    button.setMenu(_make_output_menu(owner, button))
    _parent_hidden_output_buttons(owner, button)
    return button


def _make_output_menu(owner: StickyActionOwner, button) -> QMenu:
    menu = QMenu(button)
    menu.setStyleSheet(menu_popup_style())
    selected = menu.addAction("Save selected format...", lambda: owner.save_selected_generation_format())
    menu.addSeparator()
    menu.addAction(STICKY_SURFACE_EXPORT_BUTTON_TEXT, lambda: owner.save_current_surface_mesh())
    menu.addAction(STICKY_STL_EXPORT_BUTTON_TEXT, lambda: owner.save_current_stl_mesh())
    menu.addAction(STICKY_3MF_EXPORT_BUTTON_TEXT, lambda: owner.save_current_3mf_mesh())
    menu.addAction(STICKY_STEP_SOLID_BUTTON_TEXT, lambda: owner.save_current_step_solid())
    menu.addSeparator()
    owner.rustmech_export_action = menu.addAction(
        "RustMech'e gonder" if owner.current_language == "TR" else "Send to RustMech",
        lambda: owner.send_to_rustmech(),
    )

    def sync_exports():
        selected.setText(f"Save {owner.generation_format}...")

    menu.aboutToShow.connect(sync_exports)
    return menu


def _parent_hidden_output_buttons(owner: StickyActionOwner, parent) -> None:
    for button in (owner.sticky_save_btn, owner.sticky_step_solid_btn):
        button.setParent(parent)
        button.hide()


def _connect_generation_buttons(owner: StickyActionOwner) -> None:
    owner.sticky_generate_btn.clicked.connect(lambda: apply_workspace(owner))
    owner.sticky_save_btn.clicked.connect(owner.save_current_surface_mesh)
    owner.sticky_step_solid_btn.clicked.connect(owner.save_current_step_solid)
    owner.sticky_cad_mesh_btn.clicked.connect(owner.apply_sticky_mesh_to_cad_regions)


def _action_buttons(owner: StickyActionOwner) -> tuple[Any, ...]:
    return (owner.sticky_generate_btn, owner.production_model_btn)
