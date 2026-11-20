from __future__ import annotations

from typing import Any, Protocol

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLayout, QMenu, QSizePolicy, QWidget, QWidgetAction, QPushButton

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
from services.mesh_representation import TETRAHEDRAL_VOLUME
from services.mesh_spacing import mesh_spacing_unit_items
from services.mesh_auto_spacing_constants import AUTO_MESH_DEFAULT_QUALITY, AUTO_MESH_QUALITY_ITEMS, AUTO_MESH_QUALITY_KEY
from ui_components import _NoScrollComboBox
from services.tetra_interior_policy import (
    ADAPTIVE_TETRA_INTERIOR_KEY,
    DEFAULT_ADAPTIVE_TETRA_INTERIOR,
)
from ui_components.button_styles import tight_action_button_style
from ui_components.sticky_actions_bar_constants import (
    STICKY_ADAPTIVE_INTERIOR_TEXT,
    STICKY_ADAPTIVE_INTERIOR_TOOLTIP,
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
    STICKY_MESH_UNIT_COMBO_STYLE,
    STICKY_MESH_UNIT_TEXT_STYLE,
    STICKY_REPRESENTATION_COMBO_WIDTH,
    STICKY_REPRESENTATION_ITEMS,
    STICKY_REPRESENTATION_TOOLTIP,
    STICKY_PREVIEW_BUTTON_TEXT,
    STICKY_PREVIEW_BUTTON_TOOLTIP,
    STICKY_SURFACE_EXPORT_BUTTON_TEXT,
    STICKY_STL_EXPORT_BUTTON_TEXT,
    STICKY_3MF_EXPORT_BUTTON_TEXT,
    STICKY_SURFACE_EXPORT_BUTTON_TOOLTIP,
    STICKY_FEM_MESH_BUTTON_TEXT,
    STICKY_FEM_MESH_BUTTON_TOOLTIP,
    STICKY_STEP_SOLID_BUTTON_TEXT,
    STICKY_STEP_SOLID_BUTTON_TOOLTIP,
)
from .command_button import configure_command_button
from .command_bar_constants import (
    COMMAND_BAR_SPACING, COMMAND_CONTROL_PROPERTY, COMMAND_GENERATION_SPACING, COMMAND_NEUTRAL, COMMAND_OUTPUT_WIDTH, COMMAND_OPTIONS_WIDTH, COMMAND_OPTIONS_TEXT,
    COMMAND_BUTTON_PRIMARY_WIDTH, COMMAND_BUTTON_WIDTH, COMMAND_MINIMUM_WIDTH, COMMAND_BAR_COMPACT_SPACING, COMMAND_PRIMARY, COMMAND_PREVIEW,
    COMMAND_SEPARATOR_WIDTH, COMMAND_SEPARATOR_HEIGHT,
)
from .workbench_styles import workbench_stylesheet
from .production_model_button import build_production_model_button
from .texture_actions_dock import apply_workspace, preview_workspace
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

    def _on_mesh_representation_changed(self, index: int) -> None:
        """Store the selected generated-mesh representation."""

    def _bind_left_panel_state_save_widget(self, widget: QWidget) -> None:
        """Bind persistent state saving for a shared control."""

    def apply_sticky_mesh_to_cad_regions(self) -> None:
        """Apply sticky mesh spacing to CAD regions."""

    def run_parametric_generator(self, mode: str) -> None:
        """Generate the active mode with its supported direct representation."""

    def save_current_surface_mesh(self) -> None:
        """Export the current model as a standard surface mesh."""

    def save_selected_generation_format(self) -> None:
        """Export the current product using the selected generation format."""

    def save_current_stl_mesh(self) -> None:
        """Export the current committed mesh directly as STL."""

    def save_current_3mf_mesh(self) -> None:
        """Export the current committed mesh directly as 3MF."""

    def open_fem_mesh_dialog(self) -> None:
        """Open FEM volume-mesh preparation and solver export settings."""

    def save_current_step_solid(self) -> None:
        """Export the current model as a validated STEP B-Rep solid."""


def build_command_bar_controls(owner: StickyActionOwner, layout: QHBoxLayout, actions: QHBoxLayout) -> None:
    """Build mesh and generation groups in the shared bottom command bar."""
    _initialize_action_buttons(owner)
    _add_generation_group(owner, layout)
    _add_volume_mesh_commands(owner, layout)
    dock = _make_dock()
    owner.sticky_actions_group = dock
    _add_secondary_controls(owner, QHBoxLayout(dock))
    layout.addWidget(dock)
    _connect_generation_buttons(owner)


def _add_volume_mesh_commands(owner, layout) -> None:
    owner.mesh_workbench_actions = QWidget()
    row = QHBoxLayout(owner.mesh_workbench_actions)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(COMMAND_BAR_COMPACT_SPACING)
    owner.mesh_generate_button = QPushButton("Generate Mesh")
    owner.mesh_export_button = QPushButton("Export Mesh")
    for button, role in ((owner.mesh_generate_button, COMMAND_PRIMARY), (owner.mesh_export_button, COMMAND_NEUTRAL)):
        configure_command_button(button, 108, role)
        row.addWidget(button)
    layout.addWidget(owner.mesh_workbench_actions)
    owner.mesh_workbench_actions.hide()


def _add_generation_group(owner: StickyActionOwner, layout: QHBoxLayout) -> None:
    owner.generation_actions_group = QWidget()
    generation = QHBoxLayout(owner.generation_actions_group)
    generation.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
    generation.setContentsMargins(0, 0, 0, 0)
    generation.setSpacing(min(COMMAND_GENERATION_SPACING, COMMAND_BAR_COMPACT_SPACING))
    _add_action_buttons(owner, generation)
    layout.addWidget(owner.generation_actions_group)


def _separator() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.VLine)
    line.setFixedSize(COMMAND_SEPARATOR_WIDTH, COMMAND_SEPARATOR_HEIGHT)
    return line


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


def _add_action_buttons(owner: StickyActionOwner, layout: QHBoxLayout) -> None:
    for button, width, role in (
        (owner.sticky_preview_btn, COMMAND_MINIMUM_WIDTH, COMMAND_PREVIEW),
        (owner.sticky_generate_btn, COMMAND_BUTTON_PRIMARY_WIDTH, COMMAND_PRIMARY),
        (owner.production_model_btn, PRODUCTION_BUTTON_WIDTH, COMMAND_NEUTRAL),
        (owner.sticky_output_btn, 76, COMMAND_NEUTRAL),
    ):
        configure_command_button(button, width, role)
        layout.addWidget(button)
    owner.sticky_generate_btn.setProperty("commandFixedSlot", True)
    owner.sticky_generate_btn.setProperty("commandTextOptions", ("Generate", "Stop"))


def _add_secondary_controls(owner: StickyActionOwner, row: QHBoxLayout) -> None:
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(COMMAND_BAR_SPACING)
    row.addWidget(_separator())
    configure_command_button(owner.sticky_mesh_auto_btn, 76)
    row.addWidget(owner.sticky_mesh_auto_btn)
    row.addWidget(_make_auto_mesh_quality_combo(owner))
    row.addWidget(_make_mesh_input(owner))
    row.addWidget(_make_mesh_unit_combo(owner))
    row.addWidget(_make_representation_combo(owner))
    row.addWidget(_make_mesh_options(owner))
    configure_command_button(owner.sticky_cad_mesh_btn)
    row.addWidget(owner.sticky_cad_mesh_btn)


def _make_auto_mesh_quality_combo(owner: StickyActionOwner) -> QComboBox:
    combo = _NoScrollComboBox()
    combo.setProperty(COMMAND_CONTROL_PROPERTY, True)
    for label, value in AUTO_MESH_QUALITY_ITEMS:
        combo.addItem(label, value)
    combo.setCurrentIndex(combo.findData(AUTO_MESH_DEFAULT_QUALITY))
    combo.setFixedSize(90, STICKY_HEADER_CONTROL_HEIGHT)
    combo.setAccessibleName("Auto Mesh quality")
    combo.setToolTip("Auto Mesh quality: Fine gives more detail; Coarse uses fewer mesh points.")
    owner.sticky_mesh_quality_combo = combo
    owner.inputs[AUTO_MESH_QUALITY_KEY] = combo
    combo.currentIndexChanged.connect(owner._on_auto_mesh_quality_changed)
    owner._bind_left_panel_state_save_widget(combo)
    return combo


def _make_mesh_options(owner: StickyActionOwner) -> QPushButton:
    button = QPushButton(COMMAND_OPTIONS_TEXT)
    button.setToolTip(STICKY_REPRESENTATION_TOOLTIP)
    menu = QMenu(button)
    menu.setStyleSheet(workbench_stylesheet())
    action = QWidgetAction(menu)
    action.setDefaultWidget(_make_adaptive_interior_checkbox(owner))
    menu.addAction(action)
    button.setMenu(menu)
    configure_command_button(button, COMMAND_OPTIONS_WIDTH)
    owner.mesh_options_button = button
    button.setVisible(owner.mesh_representation == TETRAHEDRAL_VOLUME)
    return button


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
    owner._style_sticky_cad_mesh_button(False)
    return owner.sticky_cad_mesh_btn


def _make_representation_combo(owner: StickyActionOwner) -> QComboBox:
    combo = QComboBox()
    combo.setProperty(COMMAND_CONTROL_PROPERTY, True)
    for label, value in STICKY_REPRESENTATION_ITEMS:
        combo.addItem(label, value)
    combo.setCurrentIndex(combo.findData(owner.mesh_representation))
    combo.setFixedSize(STICKY_REPRESENTATION_COMBO_WIDTH, STICKY_HEADER_CONTROL_HEIGHT)
    combo.setStyleSheet(STICKY_MESH_UNIT_COMBO_STYLE)
    combo.setToolTip(STICKY_REPRESENTATION_TOOLTIP)
    combo.currentIndexChanged.connect(owner._on_mesh_representation_changed)
    owner.mesh_representation_combo = combo
    return combo


def _make_adaptive_interior_checkbox(owner: StickyActionOwner) -> QCheckBox:
    checkbox = QCheckBox(STICKY_ADAPTIVE_INTERIOR_TEXT)
    checkbox.setChecked(DEFAULT_ADAPTIVE_TETRA_INTERIOR)
    checkbox.setToolTip(STICKY_ADAPTIVE_INTERIOR_TOOLTIP)
    checkbox.setVisible(owner.mesh_representation == TETRAHEDRAL_VOLUME)
    owner.inputs[ADAPTIVE_TETRA_INTERIOR_KEY] = checkbox
    owner.adaptive_tetra_interior_checkbox = checkbox
    owner._bind_left_panel_state_save_widget(checkbox)
    return checkbox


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
    owner.sticky_mesh_unit_combo.setStyleSheet(STICKY_MESH_UNIT_TEXT_STYLE)
    owner.sticky_mesh_unit_combo.currentTextChanged.connect(owner._on_sticky_mesh_unit_changed)
    return owner.sticky_mesh_unit_combo


def _create_generation_buttons(owner: StickyActionOwner) -> None:
    owner.sticky_preview_btn = _make_preview_button(owner)
    owner.sticky_generate_btn = owner.page_builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
    owner.sticky_save_btn = owner.page_builder._make_action_button(STICKY_SURFACE_EXPORT_BUTTON_TEXT, C_BTN_BLUE)
    owner.sticky_save_btn.setToolTip(STICKY_SURFACE_EXPORT_BUTTON_TOOLTIP)
    owner.sticky_fem_mesh_btn = owner.page_builder._make_action_button(STICKY_FEM_MESH_BUTTON_TEXT, C_BTN_BEIGE)
    owner.sticky_fem_mesh_btn.setToolTip(STICKY_FEM_MESH_BUTTON_TOOLTIP)
    owner.sticky_step_solid_btn = owner.page_builder._make_action_button(STICKY_STEP_SOLID_BUTTON_TEXT, C_BTN_BEIGE)
    owner.sticky_step_solid_btn.setToolTip(STICKY_STEP_SOLID_BUTTON_TOOLTIP)
    owner.sticky_output_btn = _make_output_button(owner)
    owner.production_model_btn = build_production_model_button(owner)


def _make_preview_button(owner: StickyActionOwner):
    button = owner.page_builder._make_action_button(STICKY_PREVIEW_BUTTON_TEXT, C_BTN_BLUE)
    button.setToolTip(STICKY_PREVIEW_BUTTON_TOOLTIP)
    button.clicked.connect(lambda: preview_workspace(owner))
    return button


def _make_output_button(owner: StickyActionOwner):
    button = build_output_button(owner)
    _parent_hidden_output_buttons(owner, button)
    return button


def build_output_button(owner: StickyActionOwner, width: int = COMMAND_OUTPUT_WIDTH) -> QPushButton:
    """Build the single labeled menu for all shared output commands."""
    button = QPushButton()
    button.setObjectName("outputMenuButton")
    label = "Cikti" if getattr(owner, "current_language", "EN") == "TR" else "Output"
    button.setText(label)
    button.setToolTip(label)
    button.setAccessibleName(label)
    button.setMenu(_make_output_menu(owner, button))
    configure_command_button(button, width)
    return button


def _make_output_menu(owner: StickyActionOwner, button) -> QMenu:
    menu = QMenu(button)
    def output(callback):
        if owner.current_mode == "Topology Optimization":
            owner.topology_workspace.export_result()
        else:
            callback()

    selected = menu.addAction("Save selected format...", lambda: output(owner.save_selected_generation_format))
    menu.aboutToShow.connect(lambda: selected.setText(f"Save {owner.generation_format}..."))
    menu.addSeparator()
    menu.addAction(STICKY_SURFACE_EXPORT_BUTTON_TEXT, lambda: output(owner.save_current_surface_mesh))
    menu.addAction(STICKY_STL_EXPORT_BUTTON_TEXT, lambda: output(owner.save_current_stl_mesh))
    other_exports = (
        menu.addAction(STICKY_3MF_EXPORT_BUTTON_TEXT, owner.save_current_3mf_mesh),
        menu.addAction(STICKY_FEM_MESH_BUTTON_TEXT, owner.open_fem_mesh_dialog),
        menu.addAction(STICKY_STEP_SOLID_BUTTON_TEXT, owner.save_current_step_solid),
    )
    def sync_exports():
        topology = owner.current_mode == "Topology Optimization"
        for action in other_exports:
            action.setVisible(not topology)
        if topology:
            selected.setText("Export STL...")
    menu.aboutToShow.connect(sync_exports)
    menu.addSeparator()
    label = "RustMech'e gonder" if getattr(owner, "current_language", "EN") == "TR" else "Send to RustMech"
    action = menu.addAction(label, lambda: owner.send_to_rustmech())
    action.setObjectName("sendToRustMechAction")
    menu.addSeparator()
    menu.addMenu(owner.workspace_objects_menu)
    settings = menu.addAction("DoE", owner.open_sample_settings)
    settings.setObjectName("sampleSettingsAction")
    return menu


def _parent_hidden_output_buttons(owner: StickyActionOwner, parent) -> None:
    for button in (owner.sticky_save_btn, owner.sticky_fem_mesh_btn, owner.sticky_step_solid_btn):
        button.setParent(parent)
        button.hide()


def _connect_generation_buttons(owner: StickyActionOwner) -> None:
    owner.sticky_generate_btn.clicked.connect(lambda: apply_workspace(owner))
    owner.sticky_save_btn.clicked.connect(owner.save_current_surface_mesh)
    owner.sticky_fem_mesh_btn.clicked.connect(owner.open_fem_mesh_dialog)
    owner.sticky_step_solid_btn.clicked.connect(owner.save_current_step_solid)
    owner.sticky_cad_mesh_btn.clicked.connect(owner.apply_sticky_mesh_to_cad_regions)


def _action_buttons(owner: StickyActionOwner) -> tuple[Any, ...]:
    return (owner.sticky_preview_btn, owner.sticky_generate_btn, owner.sticky_output_btn, owner.production_model_btn)
