from __future__ import annotations

from copy import deepcopy
from types import MethodType

import shiboken6

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from constants import C_BTN_GREEN, C_BTN_RED
from localization import PAGE_TITLES
from ui_components.button_factory import (
    make_multiple_sample_button,
    make_multiple_tool_button,
    make_multiple_variant_button,
)
from ui_components.button_styles import (
    BUTTON_FAMILY_PROPERTY,
    ButtonFamily,
    material_color_button_style,
    menu_popup_style,
    multiple_sample_button_style,
    multiple_variant_button_style,
)
from ui_components.numeric_stepper import NumericStepper
from services.multiple_design_constants import (
    MULTIPLE_DEFAULT_COLORS,
    MULTIPLE_DEFAULT_CELL_MM,
    MULTIPLE_DEFAULT_DENSITY,
    MULTIPLE_DEFAULT_FEATURE_MM,
    MULTIPLE_DEFAULT_GRID_X,
    MULTIPLE_DEFAULT_GRID_Y,
    MULTIPLE_DEFAULT_GRID_Z,
    MULTIPLE_DEFAULT_HEIGHT_MM,
    MULTIPLE_DEFAULT_LENGTH_MM,
    MULTIPLE_DEFAULT_MESH_MM,
    MULTIPLE_DEFAULT_ORIGIN_X_MM,
    MULTIPLE_DEFAULT_ORIGIN_Y_MM,
    MULTIPLE_DEFAULT_ORIGIN_Z_MM,
    MULTIPLE_DEFAULT_RANDOM_SEED,
    MULTIPLE_DEFAULT_SAMPLE_COUNT,
    MULTIPLE_DEFAULT_SEED_COUNT,
    MULTIPLE_DEFAULT_SMOOTHING_SIGMA,
    MULTIPLE_DEFAULT_SPACING_MM,
    MULTIPLE_DEFAULT_WIDTH_MM,
    MULTIPLE_FAMILY_LABELS,
    MULTIPLE_FAMILY_LATTICE,
    MULTIPLE_FAMILY_POROUS,
    MULTIPLE_FAMILY_TPMS,
    MULTIPLE_GRID_STEPPER_DECIMALS,
    MULTIPLE_GRID_STEPPER_HEIGHT,
    MULTIPLE_GRID_STEPPER_STEP,
    MULTIPLE_GRID_STEPPER_WIDTH,
    MULTIPLE_MAX_GRID_X,
    MULTIPLE_MAX_GRID_Y,
    MULTIPLE_MAX_GRID_Z,
    MULTIPLE_MAX_SAMPLE_COUNT,
    MULTIPLE_MODE,
    MULTIPLE_POROUS_STRUCTURES,
    MULTIPLE_SAMPLE_COLOR_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY,
    MULTIPLE_SAMPLE_FAMILY_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
    MULTIPLE_SAMPLE_ORIGIN_AUTO,
    MULTIPLE_SAMPLE_ORIGIN_MANUAL,
    MULTIPLE_ORIGIN_MATCH_TOLERANCE,
    MULTIPLE_SAMPLE_ORIGIN_MODE_KEY,
    MULTIPLE_SAMPLE_ORIGIN_X_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SELECTION_HIGHLIGHT_INPUT_KEY,
    MULTIPLE_SELECTION_HIGHLIGHT_TOOLTIP,
    MULTIPLE_SAMPLE_MODE_VALUES_KEY,
    MULTIPLE_SAMPLE_MODE_INPUTS_KEY,
    MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY,
    MULTIPLE_SAMPLE_MESH_KEY,
    MULTIPLE_SHARED_GEOMETRY_INPUT_KEY,
    MULTIPLE_SHARED_GEOMETRY_LABEL,
    MULTIPLE_SHARED_GEOMETRY_TOOLTIP,
    MULTIPLE_SAMPLE_VARIANT_KEY,
    MULTIPLE_SAMPLE_VARIANT_NORMAL,
    MULTIPLE_SAMPLE_VARIANTS,
    MULTIPLE_VARIANT_DEACTIVATE_LABEL,
    MULTIPLE_VARIANT_EXTRA_WIDGET_ATTRS,
    MULTIPLE_VARIANT_EXTRA_WIDGET_TITLES,
    MULTIPLE_VARIANT_HIDDEN_SECTIONS,
    MULTIPLE_VARIANT_SECTION_TITLES,
    MULTIPLE_SPACING_INPUT_KEY,
    MULTIPLE_TOOL_ADD_LABEL,
    MULTIPLE_TOOL_CHAIN_LABEL,
    MULTIPLE_TOOL_COLOR_LABEL,
    MULTIPLE_TOOL_DELETE_LABEL,
)
from services.model_service_constants import DENSITY_CONTROL_MODE, FIELD_THICKNESS_KEY, THICKNESS_CONTROL_MODE_KEY
from ui_components.mode_value_collectors import STRUCTURE_DENSITY_PROPERTY
from services.structure_item_catalog import structure_items_for_family


_LEFT_PANEL_RESTORED_MULTIPLE_ATTR = "_left_panel_restored_multiple_state"


def _is_live_qt_widget(widget: object) -> bool:
    if not isinstance(widget, QObject):
        return widget is not None
    return bool(shiboken6.isValid(widget))


class MultiplePageMixin:
    def _create_multiple_page(self):
        """Create the single Multiple workspace page."""
        self._ensure_multiple_state()
        scroll, _, layout = self._make_scroll_page()
        self._add_multiple_header(layout)
        self._add_multiple_structure_group(layout)
        self._add_multiple_sample_group(layout)
        self._add_multiple_porous_group(layout)
        self._add_multiple_variant_buttons(layout)
        self._add_multiple_variant_content(layout)
        self._add_multiple_equation_group(layout)
        layout.addStretch()
        self._load_multiple_sample(0)
        return scroll

    def _ensure_multiple_state(self) -> None:
        if hasattr(self.app, "multiple_samples"):
            if not hasattr(self.app, "multiple_shared_geometry_enabled"):
                self.app.multiple_shared_geometry_enabled = False
            if not hasattr(self.app, "multiple_selection_highlight_enabled"):
                self.app.multiple_selection_highlight_enabled = True
            if not hasattr(self.app, "multiple_grid_z"):
                self.app.multiple_grid_z = MULTIPLE_DEFAULT_GRID_Z
            if not hasattr(self.app, "multiple_operation_chain"):
                self.app.multiple_operation_chain = []
            self._sync_pending_multiple_spacing()
            self._normalize_multiple_origin_modes()
            return
        self.app.multiple_selected_index = 0
        self.app.multiple_shared_geometry_enabled = False
        self.app.multiple_selection_highlight_enabled = True
        self.app.multiple_operation_chain = []
        self.app.multiple_sample_spacing = self._pending_multiple_spacing()
        self.app.multiple_grid_x = MULTIPLE_DEFAULT_GRID_X
        self.app.multiple_grid_y = MULTIPLE_DEFAULT_GRID_Y
        self.app.multiple_grid_z = MULTIPLE_DEFAULT_GRID_Z
        self.app.multiple_samples = [
            self._default_multiple_sample(index) for index in range(MULTIPLE_DEFAULT_SAMPLE_COUNT)
        ]

    def _sync_pending_multiple_spacing(self) -> None:
        pending = self._pending_multiple_state()
        if pending:
            spacing = self._pending_multiple_spacing()
            self.app.multiple_sample_spacing = spacing
            self._write_pending_multiple_spacing_widget(spacing)

    def _write_pending_multiple_spacing_widget(self, spacing: float) -> None:
        widget = getattr(self.app, "inputs", {}).get(MULTIPLE_SPACING_INPUT_KEY)
        if widget is not None and hasattr(widget, "setText"):
            if hasattr(widget, "blockSignals"):
                widget.blockSignals(True)
            widget.setText(str(spacing))
            if hasattr(widget, "blockSignals"):
                widget.blockSignals(False)

    def _pending_multiple_spacing(self) -> float:
        state = self._pending_multiple_state()
        try:
            return float(state.get(MULTIPLE_SAMPLE_SPACING_KEY, MULTIPLE_DEFAULT_SPACING_MM))
        except (TypeError, ValueError):
            return float(MULTIPLE_DEFAULT_SPACING_MM)

    def _pending_multiple_state(self) -> dict:
        state = getattr(self.app, _LEFT_PANEL_RESTORED_MULTIPLE_ATTR, {})
        return state if isinstance(state, dict) else {}

    def _add_multiple_header(self, layout) -> None:
        title, subtitle = self._add_mode_page_header(
            layout,
            MULTIPLE_MODE,
            "Build side-by-side sample variants in one drawing workspace.",
        )
        self.app.page_meta[MULTIPLE_MODE] = {"title": title, "subtitle": subtitle, "groups": []}

    def _build_multiple_tools_bar(self, layout) -> None:
        """Build the Multiple toolbar inside the sub-tab panel."""
        self._ensure_multiple_state()
        self._add_grid_tool(layout, "X", "multiple_grid_x_spin", self.app.multiple_grid_x)
        self._add_grid_tool(layout, "Y", "multiple_grid_y_spin", self.app.multiple_grid_y)
        self._add_grid_tool(layout, "Z", "multiple_grid_z_spin", self.app.multiple_grid_z)
        self._add_multiple_toolbar_combo(layout)
        self._add_multiple_selection_highlight_tool(layout)
        self._add_multiple_color_tool(layout)
        self._add_multiple_chain_tool(layout)
        self._add_multiple_add_tool(layout)
        self._sync_multiple_toolbar()

    def _add_grid_tool(self, layout, label: str, attr: str, value: int) -> None:
        title = QLabel(label)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        maximum = self._multiple_grid_maximum(label)
        spin = NumericStepper(1, maximum, MULTIPLE_GRID_STEPPER_DECIMALS, MULTIPLE_GRID_STEPPER_STEP)
        spin.setValue(int(value))
        spin.setFixedSize(MULTIPLE_GRID_STEPPER_WIDTH, MULTIPLE_GRID_STEPPER_HEIGHT)
        spin.valueChanged.connect(lambda _value: self._on_multiple_grid_value_changed())
        setattr(self.app, attr, spin)
        layout.addWidget(title)
        layout.addWidget(spin)

    def _add_multiple_toolbar_combo(self, layout) -> None:
        combo = QComboBox()
        combo.setFixedSize(150, 28)
        combo.currentIndexChanged.connect(self._on_multiple_toolbar_sample_changed)
        self.app.multiple_sample_combo = combo
        layout.addWidget(combo)

    def _add_multiple_selection_highlight_tool(self, layout) -> None:
        check = QCheckBox()
        check.setFixedSize(24, 28)
        check.setToolTip(MULTIPLE_SELECTION_HIGHLIGHT_TOOLTIP)
        check.setChecked(self._is_multiple_selection_highlight_enabled())
        check.toggled.connect(self._on_multiple_selection_highlight_toggled)
        self.app.inputs[MULTIPLE_SELECTION_HIGHLIGHT_INPUT_KEY] = check
        self.app.multiple_selection_highlight_check = check
        layout.addWidget(check)

    def _add_multiple_color_tool(self, layout) -> None:
        button = QPushButton(MULTIPLE_TOOL_COLOR_LABEL)
        button.setFixedSize(70, 28)
        button.clicked.connect(self._choose_multiple_sample_color)
        self.app.multiple_color_button = button
        layout.addWidget(button)

    def _add_multiple_chain_tool(self, layout) -> None:
        self.app.multiple_chain_button = self._multiple_toolbar_text_button(
            MULTIPLE_TOOL_CHAIN_LABEL, self._on_multiple_chain_clicked
        )
        layout.addWidget(self.app.multiple_chain_button)

    def _add_multiple_add_tool(self, layout) -> None:
        button = self._multiple_toolbar_text_button(MULTIPLE_TOOL_ADD_LABEL, self._add_multiple_sample)
        layout.addWidget(button)

    def _multiple_toolbar_text_button(self, text: str, handler) -> QPushButton:
        button = QPushButton(text)
        button.setFixedSize(70, 28)
        button.setStyleSheet(material_color_button_style(C_BTN_GREEN))
        button.clicked.connect(handler)
        return button

    def _add_multiple_selector_group(self, layout) -> None:
        group = self._make_group("Samples")
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.app.multiple_sample_buttons = []
        for index in range(MULTIPLE_MAX_SAMPLE_COUNT):
            button = make_multiple_sample_button(f"S{index + 1}")
            button.clicked.connect(lambda _checked=False, i=index: self._select_multiple_sample(i))
            self.app.multiple_sample_buttons.append(button)
            row.addWidget(button)
        group.layout().addLayout(row)
        self._add_multiple_action_row(group.layout())
        layout.addWidget(group)

    def _add_multiple_action_row(self, layout) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        for text, handler in (
            (MULTIPLE_TOOL_ADD_LABEL, self._add_multiple_sample),
            (MULTIPLE_TOOL_DELETE_LABEL, self._delete_multiple_sample),
        ):
            color = C_BTN_GREEN if text == MULTIPLE_TOOL_ADD_LABEL else C_BTN_RED
            button = make_multiple_tool_button(text, color)
            button.clicked.connect(handler)
            row.addWidget(button)
        layout.addLayout(row)

    def _add_multiple_structure_group(self, layout) -> None:
        group = self._make_group(PAGE_TITLES["EN"]["parameters"])
        group_layout = group.layout()
        self._add_multiple_shared_geometry_toggle(group_layout)
        self.add_input(group_layout, "Multiple_name", "Sample Name", "S1", "")
        self.app.inputs["Multiple_name"].setValidator(None)
        self.add_input(group_layout, "Multiple_family", "Structure Family", is_dropdown=True, combo_items=list(MULTIPLE_FAMILY_LABELS), wide=196)
        self.add_input(group_layout, "Multiple_structure", "Cell Definition", is_dropdown=True, combo_items=structure_items_for_family("tpms"), wide=196)
        self.add_input(group_layout, "Multiple_density", "Relative Density", MULTIPLE_DEFAULT_DENSITY, "%")
        self.add_input(group_layout, "Multiple_cell", "Unit Cell / Feature", MULTIPLE_DEFAULT_CELL_MM, "mm")
        self.add_input(group_layout, "Multiple_lx", "Length (X)", MULTIPLE_DEFAULT_LENGTH_MM, "mm")
        self.add_input(group_layout, "Multiple_ly", "Width (Y)", MULTIPLE_DEFAULT_WIDTH_MM, "mm")
        self.add_input(group_layout, "Multiple_lz", "Height (Z)", MULTIPLE_DEFAULT_HEIGHT_MM, "mm")
        self.add_input(group_layout, "Multiple_origin_x", "Position X", MULTIPLE_DEFAULT_ORIGIN_X_MM, "mm")
        self.add_input(group_layout, "Multiple_origin_y", "Position Y", MULTIPLE_DEFAULT_ORIGIN_Y_MM, "mm")
        self.add_input(group_layout, "Multiple_origin_z", "Position Z", MULTIPLE_DEFAULT_ORIGIN_Z_MM, "mm")
        self.add_input(group_layout, MULTIPLE_SPACING_INPUT_KEY, "Spacing Between", self._initial_multiple_spacing_value(), "mm")
        self._connect_multiple_origin_controls()
        self._connect_multiple_spacing_control()
        self._connect_multiple_shared_geometry_controls()
        self._multiple_family_combo().currentTextChanged.connect(self._on_multiple_family_changed)
        self._multiple_structure_combo().currentTextChanged.connect(self._on_multiple_structure_changed)
        layout.addWidget(group)

    def _add_multiple_shared_geometry_toggle(self, layout) -> None:
        check = QCheckBox(MULTIPLE_SHARED_GEOMETRY_LABEL)
        check.setToolTip(MULTIPLE_SHARED_GEOMETRY_TOOLTIP)
        check.setChecked(self._is_shared_multiple_geometry_enabled())
        check.toggled.connect(self._on_multiple_shared_geometry_toggled)
        self.app.inputs[MULTIPLE_SHARED_GEOMETRY_INPUT_KEY] = check
        self.app.multiple_shared_geometry_check = check
        layout.addWidget(check)

    def _add_multiple_sample_group(self, layout) -> None:
        group = self._make_group(PAGE_TITLES["EN"]["dimensions"])
        group_layout = group.layout()
        self.add_input(group_layout, "Multiple_mesh", "Mesh Spacing", MULTIPLE_DEFAULT_MESH_MM, "mm")
        self._connect_multiple_shared_geometry_controls(("Multiple_mesh",))
        group.setVisible(False)
        layout.addWidget(group)

    def _add_multiple_porous_group(self, layout) -> None:
        group = self._make_group("Porous Parameters")
        group_layout = group.layout()
        self.add_input(group_layout, "Multiple_seed_count", "Seed Count", MULTIPLE_DEFAULT_SEED_COUNT, "")
        self.add_input(group_layout, "Multiple_random_seed", "Random Seed", MULTIPLE_DEFAULT_RANDOM_SEED, "")
        self.add_input(group_layout, "Multiple_smoothing_sigma", "Smoothing Sigma", MULTIPLE_DEFAULT_SMOOTHING_SIGMA, "")
        self.app.multiple_porous_group = group
        layout.addWidget(group)

    def _add_multiple_variant_buttons(self, layout) -> None:
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.app.multiple_variant_buttons = {}
        for label in MULTIPLE_SAMPLE_VARIANTS:
            row.addWidget(self._multiple_variant_button(label))
        row.addStretch()
        self.app.multiple_variant_button_row = row_widget
        layout.addWidget(row_widget)

    def _multiple_variant_button(self, label: str) -> QPushButton:
        button = make_multiple_variant_button(label)
        button.clicked.connect(lambda _checked=False, value=label: self._on_multiple_variant_button_clicked(value))
        self._connect_multiple_variant_context_menu(button, label)
        self.app.multiple_variant_buttons[label] = button
        return button

    def _connect_multiple_variant_context_menu(self, button: QPushButton, label: str) -> None:
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        button.customContextMenuRequested.connect(
            lambda pos, value=label, source=button: self._show_multiple_variant_context_menu(value, source, pos)
        )

    def _handle_ui_edit_context_menu_override(self, widget: QWidget, global_pos) -> bool:
        if not self._is_multiple_variant_button(widget):
            return False
        variant = self._multiple_variant_for_button(widget)
        if variant is None:
            return False
        self._show_multiple_variant_context_menu(variant, widget, widget.mapFromGlobal(global_pos))
        return True

    @staticmethod
    def _is_multiple_variant_button(widget: QWidget) -> bool:
        return widget.property(BUTTON_FAMILY_PROPERTY) == ButtonFamily.MULTIPLE_VARIANT.value

    def _multiple_variant_for_button(self, widget: QWidget) -> str | None:
        for variant, button in getattr(self.app, "multiple_variant_buttons", {}).items():
            if button is widget:
                return str(variant)
        return None

    def _add_multiple_variant_content(self, layout) -> None:
        host = QWidget()
        content_layout = QVBoxLayout(host)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(6)
        self.app.multiple_variant_panels = {}
        self.app.multiple_variant_groups = {}
        self.app.multiple_variant_contexts = {}
        self.app.multiple_variant_pending_inputs = {}
        for label in MULTIPLE_SAMPLE_VARIANTS:
            self._add_embedded_variant_page(content_layout, label)
        host.setVisible(True)
        self.app.multiple_variant_content = host
        self.app.multiple_variant_content_layout = content_layout
        layout.addWidget(host)

    def _add_embedded_variant_page(self, layout, mode: str) -> None:
        group = self._make_group(mode)
        group.toggled.connect(lambda expanded, value=mode: self._on_multiple_variant_group_toggled(value, expanded))
        group.setVisible(False)
        group.setChecked(False)
        self.app.multiple_variant_groups[mode] = group
        self.app.multiple_variant_contexts[mode] = {"loaded": False}
        layout.addWidget(group)

    def _ensure_multiple_variant_loaded(self, mode: str) -> None:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode)
        if not isinstance(context, dict) or self._multiple_variant_context_loaded(context):
            return
        group = getattr(self.app, "multiple_variant_groups", {}).get(mode)
        if group is None:
            return
        context.update(self._create_multiple_variant_context(mode, group))
        self._apply_pending_multiple_variant_inputs(mode)

    def _create_multiple_variant_context(self, mode: str, group) -> dict:
        proxy = _MultipleEmbeddedModeApp(self.app, mode)
        builder = self.__class__(proxy)
        proxy.current_main_tab = self._main_tab_for_multiple_family()
        proxy.page_builder = builder
        page = builder.create_mode_page(mode)
        self._bind_multiple_state_save_widgets(proxy.inputs.values())
        panel = self._variant_settings_widget(proxy, mode)
        group.layout().addWidget(panel)
        self.app.multiple_variant_panels[mode] = panel
        return {"app": proxy, "builder": builder, "page": page, "loaded": True}

    def _apply_pending_multiple_variant_inputs(self, mode: str) -> None:
        pending = getattr(self.app, "multiple_variant_pending_inputs", {}).pop(mode, None)
        if isinstance(pending, dict):
            self._write_embedded_inputs(mode, pending)

    @staticmethod
    def _multiple_variant_context_loaded(context: dict) -> bool:
        return bool(context.get("loaded") or context.get("app") is not None)

    def _variant_settings_widget(self, proxy, mode: str) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self._hide_embedded_multiple_duplicate_rows(proxy, mode)
        self._apply_multiple_variant_section_titles(proxy, mode)
        self._apply_multiple_variant_extra_titles(proxy, mode)
        for group in self._embedded_mode_groups(proxy, mode):
            layout.addWidget(group)
        for widget in self._embedded_mode_extra_widgets(proxy, mode):
            layout.addWidget(widget)
        return host

    def _embedded_mode_groups(self, proxy, mode: str) -> list:
        meta = proxy.page_meta.get(mode, {})
        hidden = self._hidden_embedded_mode_sections(meta)
        equation = meta.get("equation_group")
        return [
            group for group in meta.get("groups", [])
            if group is not None and group is not equation and not self._is_hidden_embedded_group(group, hidden)
        ]

    @staticmethod
    def _hidden_embedded_mode_sections(meta: dict) -> tuple:
        sections = meta.get("section_titles", {})
        return tuple(
            group for key, group in sections.items()
            if key in MULTIPLE_VARIANT_HIDDEN_SECTIONS and group is not None
        )

    @staticmethod
    def _is_hidden_embedded_group(group, hidden: tuple) -> bool:
        return any(group is hidden_group for hidden_group in hidden)

    def _apply_multiple_variant_section_titles(self, proxy, mode: str) -> None:
        sections = proxy.page_meta.get(mode, {}).get("section_titles", {})
        titles = MULTIPLE_VARIANT_SECTION_TITLES.get(mode, {})
        for section_key, title in titles.items():
            group = sections.get(section_key)
            if group is not None and hasattr(group, "setTitle"):
                group.setTitle(title)

    @staticmethod
    def _embedded_mode_extra_widgets(proxy, mode: str) -> list:
        attrs = MULTIPLE_VARIANT_EXTRA_WIDGET_ATTRS.get(mode, ())
        return [getattr(proxy, attr) for attr in attrs if getattr(proxy, attr, None) is not None]

    def _apply_multiple_variant_extra_titles(self, proxy, mode: str) -> None:
        for attr in MULTIPLE_VARIANT_EXTRA_WIDGET_ATTRS.get(mode, ()):
            widget = getattr(proxy, attr, None)
            title = MULTIPLE_VARIANT_EXTRA_WIDGET_TITLES.get(attr)
            if widget is not None and title is not None and hasattr(widget, "setTitle"):
                widget.setTitle(title)

    def _hide_embedded_multiple_duplicate_rows(self, proxy, mode: str) -> None:
        for key in self._embedded_multiple_duplicate_input_keys(mode):
            row = proxy.input_meta.get(key, {}).get("row")
            if row is not None:
                row.setVisible(False)

    @staticmethod
    def _embedded_multiple_duplicate_input_keys(mode: str) -> tuple[str, ...]:
        if mode == "Hybrid":
            return ("hy_cell",)
        return ()

    def _add_multiple_equation_group(self, layout) -> None:
        group, box = self._create_equation_group()
        box.setPlainText("Multiple generates each sample with its own parameters, shifts the meshes along X, and renders them as one preview model.")
        layout.addWidget(group)
        self.app.page_meta.setdefault(MULTIPLE_MODE, {}).update({"equation_group": group, "equation_box": box})

    def _select_multiple_sample(self, index: int) -> None:
        if index >= len(self.app.multiple_samples):
            return
        self._store_selected_multiple_sample()
        self._load_multiple_sample(index)
        self._refresh_multiple_selection_highlight()
        self._schedule_multiple_state_save()

    def _load_multiple_sample(self, index: int) -> None:
        self.app.multiple_is_loading_sample = True
        try:
            self._write_multiple_sample_to_controls(index)
        finally:
            self.app.multiple_is_loading_sample = False

    def _write_multiple_sample_to_controls(self, index: int) -> None:
        self.app.multiple_selected_index = max(0, min(index, len(self.app.multiple_samples) - 1))
        sample = self.app.multiple_samples[self.app.multiple_selected_index]
        self._set_multiple_text("Multiple_name", sample[MULTIPLE_SAMPLE_NAME_KEY])
        self._set_multiple_combo("Multiple_family", self._family_label(sample[MULTIPLE_SAMPLE_FAMILY_KEY]))
        self._refresh_multiple_structure_items(sample[MULTIPLE_SAMPLE_FAMILY_KEY])
        self._set_multiple_combo("Multiple_structure", sample[MULTIPLE_SAMPLE_STRUCTURE_KEY])
        self._load_multiple_numeric_values(sample)
        self._sync_multiple_porous_parameters()
        self._load_multiple_variant_values(sample)
        self._sync_multiple_sample_buttons()
        self._sync_multiple_sticky_mesh_control()

    def _store_selected_multiple_sample(self) -> None:
        if bool(getattr(self.app, "multiple_is_loading_sample", False)):
            return
        samples = getattr(self.app, "multiple_samples", [])
        index = getattr(self.app, "multiple_selected_index", 0)
        if not samples or index >= len(samples):
            return
        sample = self._collect_multiple_sample_from_controls(index)
        samples[index] = sample
        if self._is_shared_multiple_geometry_enabled():
            self._apply_shared_multiple_geometry(sample)

    def _collect_multiple_sample_from_controls(self, index: int) -> dict:
        family = self._family_key(self._multiple_family_combo().currentText())
        existing = self.app.multiple_samples[index] if index < len(self.app.multiple_samples) else {}
        sample = {
            MULTIPLE_SAMPLE_NAME_KEY: self.app.inputs["Multiple_name"].text().strip() or f"S{index + 1}",
            MULTIPLE_SAMPLE_FAMILY_KEY: family,
            MULTIPLE_SAMPLE_STRUCTURE_KEY: self._multiple_structure_combo().currentText(),
            MULTIPLE_SAMPLE_COLOR_KEY: existing.get(MULTIPLE_SAMPLE_COLOR_KEY, self._default_color(index)),
            MULTIPLE_SAMPLE_ORIGIN_MODE_KEY: self._selected_origin_mode(existing),
        }
        sample.update(self._multiple_geometry_values())
        sample.update(self._multiple_porous_values())
        sample.update(self._multiple_variant_values())
        return sample

    def _multiple_variant_values(self) -> dict:
        variant = self._selected_multiple_variant()
        chain = self._selected_multiple_chain()
        values = {
            MULTIPLE_SAMPLE_VARIANT_KEY: variant,
            MULTIPLE_SAMPLE_MODE_INPUTS_KEY: self._embedded_mode_inputs_by_variant(),
            MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY: chain,
        }
        if variant in MULTIPLE_SAMPLE_VARIANTS:
            values[MULTIPLE_SAMPLE_MODE_VALUES_KEY] = self._embedded_mode_values(variant)
        if chain:
            values[MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY] = self._embedded_mode_values_by_chain(chain)
        return values

    def _multiple_geometry_values(self) -> dict:
        return {
            "density": self.app.get_val("Multiple_density"),
            "cell": self.app.get_val("Multiple_cell"),
            "length": self.app.get_val("Multiple_lx"),
            "width": self.app.get_val("Multiple_ly"),
            "height": self.app.get_val("Multiple_lz"),
            MULTIPLE_SAMPLE_ORIGIN_X_KEY: self.app.get_val("Multiple_origin_x"),
            MULTIPLE_SAMPLE_ORIGIN_Y_KEY: self.app.get_val("Multiple_origin_y"),
            MULTIPLE_SAMPLE_ORIGIN_Z_KEY: self.app.get_val("Multiple_origin_z"),
            MULTIPLE_SAMPLE_MESH_KEY: self.app.get_val("Multiple_mesh"),
        }

    def _apply_shared_multiple_geometry(self, source: dict) -> None:
        values = {key: source[key] for key in self._shared_multiple_geometry_keys() if key in source}
        for sample in getattr(self.app, "multiple_samples", []) or []:
            sample.update(values)

    def _on_multiple_shared_geometry_toggled(self, checked: bool) -> None:
        self.app.multiple_shared_geometry_enabled = bool(checked)
        self._schedule_multiple_state_save()

    def _on_multiple_shared_geometry_changed(self) -> None:
        if self._is_shared_multiple_geometry_enabled():
            self._store_selected_multiple_sample()
            self._schedule_multiple_state_save()

    def _is_shared_multiple_geometry_enabled(self) -> bool:
        check = getattr(self.app, "multiple_shared_geometry_check", None)
        if _is_live_qt_widget(check) and hasattr(check, "isChecked"):
            return bool(check.isChecked())
        return bool(getattr(self.app, "multiple_shared_geometry_enabled", False))

    @staticmethod
    def _shared_multiple_geometry_keys() -> tuple[str, ...]:
        return (
            "density",
            "cell",
            "length",
            "width",
            "height",
            MULTIPLE_SAMPLE_MESH_KEY,
        )

    def _multiple_porous_values(self) -> dict:
        return {
            "seed_count": self.app.get_val("Multiple_seed_count"),
            "random_seed": self.app.get_val("Multiple_random_seed"),
            "smoothing_sigma": self.app.get_val("Multiple_smoothing_sigma"),
        }

    def _load_multiple_numeric_values(self, sample: dict) -> None:
        defaults = self._default_multiple_sample(0)
        for key, sample_key in self._multiple_numeric_keys().items():
            self._set_multiple_text(key, str(sample.get(sample_key, defaults[sample_key])))

    def _sync_multiple_sample_buttons(self) -> None:
        for index, button in enumerate(getattr(self.app, "multiple_sample_buttons", [])):
            visible = index < len(self.app.multiple_samples)
            active = index == self.app.multiple_selected_index
            button.setVisible(visible)
            button.setChecked(active)
            button.setStyleSheet(self._multiple_sample_button_style(active))
        self._sync_multiple_toolbar()

    def _sync_multiple_toolbar(self) -> None:
        combo = getattr(self.app, "multiple_sample_combo", None)
        if combo is not None:
            self._sync_multiple_sample_combo(combo)
        button = getattr(self.app, "multiple_color_button", None)
        if button is not None:
            button.setStyleSheet(self._color_button_style(self._selected_sample_color()))
        check = getattr(self.app, "multiple_selection_highlight_check", None)
        if check is not None:
            check.setChecked(self._is_multiple_selection_highlight_enabled())

    def _on_multiple_selection_highlight_toggled(self, enabled: bool) -> None:
        self.app.multiple_selection_highlight_enabled = bool(enabled)
        self._refresh_multiple_preview()
        self._schedule_multiple_state_save()

    def _is_multiple_selection_highlight_enabled(self) -> bool:
        check = getattr(self.app, "multiple_selection_highlight_check", None)
        if _is_live_qt_widget(check) and hasattr(check, "isChecked"):
            return bool(check.isChecked())
        return bool(getattr(self.app, "multiple_selection_highlight_enabled", True))

    def _sync_multiple_sticky_mesh_control(self) -> None:
        sync = getattr(self.app, "_sync_sticky_mesh_control", None)
        if sync is not None:
            sync()

    def _sync_multiple_sample_combo(self, combo: QComboBox) -> None:
        combo.blockSignals(True)
        combo.clear()
        for index, sample in enumerate(self.app.multiple_samples):
            combo.addItem(self._sample_combo_label(index, sample))
        combo.setCurrentIndex(int(getattr(self.app, "multiple_selected_index", 0)))
        combo.blockSignals(False)

    def _sample_combo_label(self, index: int, sample: dict) -> str:
        column, row, layer = self._multiple_grid_position(index)
        name = str(sample.get(MULTIPLE_SAMPLE_NAME_KEY, f"S{index + 1}"))
        return f"{name} ({column + 1},{row + 1},{layer + 1})"

    def _on_multiple_toolbar_sample_changed(self, index: int) -> None:
        if index < 0 or index == getattr(self.app, "multiple_selected_index", 0):
            return
        self._select_multiple_sample(index)

    def _on_multiple_grid_value_changed(self) -> None:
        self._sync_multiple_grid_from_tools()

    def _sync_multiple_grid_from_tools(self) -> None:
        self._store_selected_multiple_sample()
        self.app.multiple_grid_x = self._grid_spin_value("multiple_grid_x_spin")
        self.app.multiple_grid_y = self._grid_spin_value("multiple_grid_y_spin")
        self.app.multiple_grid_z = self._grid_spin_value("multiple_grid_z_spin")
        self._resize_multiple_samples(self._multiple_grid_sample_count())
        self._apply_default_multiple_origins()
        self._load_multiple_sample(min(self.app.multiple_selected_index, len(self.app.multiple_samples) - 1))
        self._refresh_multiple_preview()
        self._schedule_multiple_state_save()

    def _resize_multiple_samples(self, count: int) -> None:
        target = max(1, min(int(count), MULTIPLE_MAX_SAMPLE_COUNT))
        while len(self.app.multiple_samples) < target:
            self.app.multiple_samples.append(self._new_multiple_sample(len(self.app.multiple_samples)))
        del self.app.multiple_samples[target:]

    def _new_multiple_sample(self, index: int) -> dict:
        sample = self._multiple_sample_template(index)
        sample[MULTIPLE_SAMPLE_NAME_KEY] = f"S{index + 1}"
        sample[MULTIPLE_SAMPLE_COLOR_KEY] = self._default_color(index)
        sample[MULTIPLE_SAMPLE_ORIGIN_MODE_KEY] = MULTIPLE_SAMPLE_ORIGIN_AUTO
        sample.update(self._default_multiple_origin(index))
        return sample

    def _multiple_sample_template(self, index: int) -> dict:
        samples = getattr(self.app, "multiple_samples", []) or []
        source_index = max(0, min(int(getattr(self.app, "multiple_selected_index", 0)), len(samples) - 1))
        if samples and isinstance(samples[source_index], dict):
            return deepcopy(samples[source_index])
        return self._default_multiple_sample(index)

    def _grid_spin_value(self, attr: str) -> int:
        spin = getattr(self.app, attr, None)
        return int(spin.value()) if spin is not None else 1

    def _multiple_grid_sample_count(self) -> int:
        return int(self.app.multiple_grid_x) * int(self.app.multiple_grid_y) * int(self.app.multiple_grid_z)

    def _multiple_grid_maximum(self, label: str) -> int:
        return {"X": MULTIPLE_MAX_GRID_X, "Y": MULTIPLE_MAX_GRID_Y}.get(label, MULTIPLE_MAX_GRID_Z)

    def _choose_multiple_sample_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._selected_sample_color()), self.app, "Sample color")
        if not color.isValid():
            return
        self._set_selected_sample_color(color.name())

    def _set_selected_sample_color(self, color: str) -> None:
        self._store_selected_multiple_sample()
        sample = self.app.multiple_samples[self.app.multiple_selected_index]
        sample[MULTIPLE_SAMPLE_COLOR_KEY] = color
        self._sync_multiple_toolbar()
        self._schedule_multiple_state_save()

    def _selected_sample_color(self) -> str:
        sample = self.app.multiple_samples[getattr(self.app, "multiple_selected_index", 0)]
        return str(sample.get(MULTIPLE_SAMPLE_COLOR_KEY, self._default_color(0)))

    def _color_button_style(self, color: str) -> str:
        return material_color_button_style(color)

    def _multiple_sample_button_style(self, active: bool) -> str:
        return multiple_sample_button_style(active)

    def _add_multiple_sample(self) -> None:
        self._store_selected_multiple_sample()
        if len(self.app.multiple_samples) >= MULTIPLE_MAX_SAMPLE_COUNT:
            return
        self.app.multiple_samples.append(self._new_multiple_sample(len(self.app.multiple_samples)))
        self._load_multiple_sample(len(self.app.multiple_samples) - 1)
        self._refresh_multiple_preview()
        self._schedule_multiple_state_save()

    def _delete_multiple_sample(self) -> None:
        if len(self.app.multiple_samples) <= 1:
            return
        self.app.multiple_samples.pop(self.app.multiple_selected_index)
        self._load_multiple_sample(min(self.app.multiple_selected_index, len(self.app.multiple_samples) - 1))
        self._refresh_multiple_preview()
        self._schedule_multiple_state_save()

    def _refresh_multiple_preview(self) -> None:
        """Refresh the Multiple preview after sample-list edits."""
        run_generator = getattr(self.app, "run_generator", None)
        if run_generator is None:
            return
        if getattr(self.app, "current_mode", MULTIPLE_MODE) != MULTIPLE_MODE:
            return
        run_generator(MULTIPLE_MODE, preview=True)

    def _refresh_multiple_selection_highlight(self) -> None:
        if not self._is_multiple_selection_highlight_enabled():
            return
        renderer = getattr(self.app, "apply_render_settings", None)
        if renderer is not None and getattr(self.app, "current_model", None) is not None:
            renderer(False)

    def _prepare_multiple_samples_for_generation(self) -> None:
        """Store controls and refresh automatic sample placement before Generate."""
        self._normalize_multiple_origin_modes()
        self._store_selected_multiple_sample()
        self._apply_default_multiple_origins()
        index = min(self.app.multiple_selected_index, len(self.app.multiple_samples) - 1)
        self._load_multiple_sample(index)

    def _on_multiple_family_changed(self, _text: str) -> None:
        family = self._family_key(self._multiple_family_combo().currentText())
        self._refresh_multiple_structure_items(family)
        self._set_multiple_text("Multiple_cell", str(MULTIPLE_DEFAULT_FEATURE_MM if family == MULTIPLE_FAMILY_POROUS else MULTIPLE_DEFAULT_CELL_MM))
        self._sync_embedded_variant_family()
        self._sync_multiple_porous_parameters()

    def _on_multiple_structure_changed(self, _text: str) -> None:
        self._sync_multiple_porous_parameters()

    def _sync_multiple_porous_parameters(self) -> None:
        family = self._family_key(self._multiple_family_combo().currentText())
        structure = self._multiple_structure_combo().currentText()
        is_porous = family == MULTIPLE_FAMILY_POROUS
        self._set_multiple_row_visible("Multiple_random_seed", is_porous)
        self._set_multiple_row_visible("Multiple_seed_count", is_porous and structure != "Stochastic Foam")
        self._set_multiple_row_visible("Multiple_smoothing_sigma", is_porous and structure == "Stochastic Foam")
        group = getattr(self.app, "multiple_porous_group", None)
        if group is not None:
            group.setVisible(is_porous)
        self._set_multiple_variant_surface_visible(not is_porous)

    def _sync_embedded_variant_family(self) -> None:
        main_tab = self._main_tab_for_multiple_family()
        for context in getattr(self.app, "multiple_variant_contexts", {}).values():
            proxy = context.get("app")
            builder = context.get("builder")
            if proxy is not None:
                proxy.current_main_tab = main_tab
            if builder is not None and hasattr(builder, "refresh_lattice_family_ui"):
                builder.refresh_lattice_family_ui()

    def _set_multiple_variant(self, variant: str) -> None:
        self.app.multiple_selected_variant = variant
        self._sync_multiple_variant_panels()
        self._schedule_multiple_state_save()

    def _show_multiple_variant_context_menu(self, variant: str, button: QPushButton, pos) -> None:
        menu = QMenu(button)
        menu.setStyleSheet(menu_popup_style())
        action = menu.addAction(MULTIPLE_VARIANT_DEACTIVATE_LABEL)
        action.setEnabled(self._selected_multiple_variant() == variant)
        if menu.exec(button.mapToGlobal(pos)) == action:
            self._deactivate_multiple_variant(variant)

    def _deactivate_multiple_variant(self, variant: str) -> None:
        if self._selected_multiple_variant() != variant:
            return
        self.app.multiple_selected_variant = MULTIPLE_SAMPLE_VARIANT_NORMAL
        self.app.multiple_operation_chain = []
        self._sync_multiple_variant_panels()
        self._store_selected_multiple_sample()
        self._schedule_multiple_state_save()

    def _on_multiple_variant_button_clicked(self, variant: str) -> None:
        if self._selected_multiple_variant() == variant:
            self._toggle_multiple_variant_group(variant)
            return
        self._accept_multiple_variant_inline(variant)

    def _on_multiple_chain_clicked(self) -> None:
        previous_variant = self._selected_multiple_variant()
        previous_chain = self._selected_multiple_chain()
        previous_inputs = self._embedded_mode_inputs_by_variant()
        if self._exec_multiple_chain_dialog():
            self._accept_multiple_chain_dialog()
            return
        self._restore_multiple_embedded_inputs(previous_inputs)
        self.app.multiple_selected_variant = previous_variant
        self.app.multiple_operation_chain = previous_chain
        self._sync_multiple_variant_panels()

    def _accept_multiple_chain_dialog(self) -> None:
        chain = self._selected_multiple_chain()
        self.app.multiple_selected_variant = chain[-1] if chain else MULTIPLE_SAMPLE_VARIANT_NORMAL
        self._sync_multiple_variant_panels()
        self._store_selected_multiple_sample()
        self._schedule_multiple_state_save()

    def _exec_multiple_chain_dialog(self) -> bool:
        dialog = self._create_multiple_chain_dialog()
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _create_multiple_chain_dialog(self) -> QDialog:
        dialog = QDialog(self.app)
        dialog.setWindowTitle("Chain")
        dialog.resize(420, 180)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        self._add_multiple_chain_rows(layout)
        layout.addWidget(self._multiple_dialog_buttons(dialog))
        return dialog

    def _add_multiple_chain_rows(self, layout) -> None:
        chain = self._selected_multiple_chain()
        self.app.multiple_chain_combos = []
        for index in range(2):
            layout.addLayout(self._multiple_chain_row(index, chain))
        self._sync_multiple_chain_from_dialog()

    def _multiple_chain_row(self, index: int, chain: list[str]) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        label = QLabel(str(index + 1))
        combo = self._multiple_chain_combo(index, chain)
        edit = QPushButton("Settings")
        edit.clicked.connect(lambda _checked=False, source=combo: self._edit_multiple_chain_step(source))
        row.addWidget(label)
        row.addWidget(combo)
        row.addWidget(edit)
        return row

    def _multiple_chain_combo(self, index: int, chain: list[str]) -> QComboBox:
        combo = QComboBox()
        combo.addItems((MULTIPLE_SAMPLE_VARIANT_NORMAL, *MULTIPLE_SAMPLE_VARIANTS))
        combo.setCurrentText(chain[index] if index < len(chain) else MULTIPLE_SAMPLE_VARIANT_NORMAL)
        combo.currentTextChanged.connect(lambda _text: self._sync_multiple_chain_from_dialog())
        self.app.multiple_chain_combos.append(combo)
        return combo

    def _edit_multiple_chain_step(self, combo: QComboBox) -> None:
        variant = combo.currentText()
        if variant not in MULTIPLE_SAMPLE_VARIANTS:
            return
        self._accept_multiple_variant_inline(variant)

    def _sync_multiple_chain_from_dialog(self) -> None:
        self.app.multiple_operation_chain = self._chain_from_dialog()

    def _chain_from_dialog(self) -> list[str]:
        return [
            combo.currentText()
            for combo in getattr(self.app, "multiple_chain_combos", [])
            if combo.currentText() in MULTIPLE_SAMPLE_VARIANTS
        ]

    def _accept_multiple_variant_inline(self, variant: str) -> None:
        self.app.multiple_selected_variant = variant
        self.app.multiple_operation_chain = [variant]
        self._sync_multiple_variant_panels()
        self._store_selected_multiple_sample()
        self._schedule_multiple_state_save()

    def _multiple_dialog_buttons(self, dialog: QDialog) -> QDialogButtonBox:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Apply")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        return buttons

    def _set_multiple_variant_surface_visible(self, visible: bool) -> None:
        row = getattr(self.app, "multiple_variant_button_row", None)
        if row is not None:
            row.setVisible(visible)
        content = getattr(self.app, "multiple_variant_content", None)
        if content is not None:
            content.setVisible(visible)

    def _selected_multiple_variant(self) -> str:
        variant = getattr(self.app, "multiple_selected_variant", MULTIPLE_SAMPLE_VARIANT_NORMAL)
        if variant in MULTIPLE_SAMPLE_VARIANTS:
            return variant
        return MULTIPLE_SAMPLE_VARIANT_NORMAL

    def _selected_multiple_chain(self) -> list[str]:
        chain = getattr(self.app, "multiple_operation_chain", [])
        if not isinstance(chain, list):
            return []
        return [str(item) for item in chain if str(item) in MULTIPLE_SAMPLE_VARIANTS]

    def _load_multiple_variant_values(self, sample: dict) -> None:
        self.app.multiple_selected_variant = str(sample.get(MULTIPLE_SAMPLE_VARIANT_KEY, MULTIPLE_SAMPLE_VARIANT_NORMAL))
        self.app.multiple_operation_chain = self._sample_operation_chain(sample)
        self._restore_embedded_mode_values(sample)
        self._sync_multiple_variant_panels()

    def _sample_operation_chain(self, sample: dict) -> list[str]:
        chain = sample.get(MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY)
        if isinstance(chain, list):
            return [str(item) for item in chain if str(item) in MULTIPLE_SAMPLE_VARIANTS]
        variant = str(sample.get(MULTIPLE_SAMPLE_VARIANT_KEY, MULTIPLE_SAMPLE_VARIANT_NORMAL))
        return [variant] if variant in MULTIPLE_SAMPLE_VARIANTS else []

    def _restore_embedded_mode_values(self, sample: dict) -> None:
        variant = self._selected_multiple_variant()
        values = sample.get(MULTIPLE_SAMPLE_MODE_INPUTS_KEY, {})
        if not isinstance(values, dict):
            return
        for mode in MULTIPLE_SAMPLE_VARIANTS:
            inputs = self._embedded_inputs_for_variant(values, mode, variant)
            if inputs:
                self._write_embedded_inputs(mode, inputs)

    def _embedded_mode_values(self, mode: str) -> dict:
        self._ensure_multiple_variant_loaded(mode)
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        proxy = context.get("app")
        if proxy is None:
            return {}
        collector = getattr(type(self.app), "_collect_mode_values")
        return dict(collector(proxy, mode))

    def _embedded_mode_values_by_chain(self, chain: list[str]) -> dict:
        return {mode: self._embedded_mode_values(mode) for mode in chain if mode in MULTIPLE_SAMPLE_VARIANTS}

    def _embedded_mode_inputs(self, mode: str) -> dict:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        if not self._multiple_variant_context_loaded(context):
            pending = getattr(self.app, "multiple_variant_pending_inputs", {}).get(mode, {})
            return deepcopy(pending) if isinstance(pending, dict) else {}
        proxy = context.get("app")
        if proxy is None:
            return {}
        values = proxy.snapshot_inputs()
        state = self._embedded_sequential_state(context, mode)
        if state:
            values[MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY] = state
        return values

    def _embedded_sequential_state(self, context: dict, mode: str) -> dict:
        if not self._is_embedded_sequential_mode(context, mode):
            return {}
        builder = context.get("builder")
        capture = getattr(builder, "_capture_sequential_state", None)
        if capture is None:
            return {}
        structures, merges = capture(mode)
        if not structures and not merges:
            return {}
        return {"region_count": len(structures), "regions": structures, "merge_regions": merges}

    def _is_embedded_sequential_mode(self, context: dict, mode: str) -> bool:
        if mode == "Hybrid":
            return True
        builder = context.get("builder")
        is_fusion = getattr(builder, "_is_fusion_mode", None)
        return bool(callable(is_fusion) and is_fusion(mode))

    def _embedded_mode_inputs_by_variant(self) -> dict:
        return {
            mode: self._embedded_mode_inputs(mode)
            for mode in MULTIPLE_SAMPLE_VARIANTS
            if mode in getattr(self.app, "multiple_variant_contexts", {})
        }

    def _restore_multiple_embedded_inputs(self, values: dict) -> None:
        for mode, inputs in values.items():
            if isinstance(inputs, dict):
                self._write_embedded_inputs(mode, inputs)

    def _embedded_inputs_for_variant(self, values: dict, mode: str, selected: str) -> dict:
        mode_values = values.get(mode)
        if isinstance(mode_values, dict):
            return mode_values
        if mode == selected and self._looks_like_legacy_embedded_inputs(values):
            return values
        return {}

    @staticmethod
    def _looks_like_legacy_embedded_inputs(values: dict) -> bool:
        return not any(key in MULTIPLE_SAMPLE_VARIANTS for key in values)

    def _write_embedded_inputs(self, mode: str, values: dict) -> None:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        if not self._multiple_variant_context_loaded(context):
            pending = getattr(self.app, "multiple_variant_pending_inputs", None)
            if isinstance(pending, dict):
                pending[mode] = deepcopy(values)
            return
        proxy = context.get("app")
        if proxy is not None:
            proxy.write_inputs(values)
            self._restore_embedded_sequential_state(context, mode, values)

    def _restore_embedded_sequential_state(self, context: dict, mode: str, values: dict) -> None:
        if not self._is_embedded_sequential_mode(context, mode):
            return
        state = values.get(MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY)
        if not isinstance(state, dict):
            return
        builder = context.get("builder")
        proxy = context.get("app")
        if builder is None or proxy is None:
            return
        self._rebuild_embedded_sequential_widgets(builder, proxy, mode, state)
        self._apply_embedded_sequential_widgets(builder, mode, state)

    def _rebuild_embedded_sequential_widgets(self, builder, proxy, mode: str, state: dict) -> None:
        count = self._embedded_sequential_count(state)
        builder._rebuild_sequential_regions(mode, count)
        count_attr = builder._sequential_mode_state(mode)["count_input_attr"]
        count_input = getattr(proxy, count_attr, None)
        if count_input is not None:
            proxy._write_widget(count_input, count)

    @staticmethod
    def _embedded_sequential_count(state: dict) -> int:
        regions = state.get("regions", [])
        return max(2, int(state.get("region_count", len(regions) or 3)))

    def _apply_embedded_sequential_widgets(self, builder, mode: str, state: dict) -> None:
        attrs = builder._sequential_mode_state(mode)
        structures = getattr(builder.app, attrs["structure_widgets_attr"], [])
        merges = getattr(builder.app, attrs["merge_widgets_attr"], [])
        self._apply_embedded_structure_states(builder.app, structures, state)
        self._apply_embedded_merge_states(builder.app, merges, state)
        builder._refresh_sequential_ui(mode)

    def _apply_embedded_structure_states(self, proxy, widgets: list, state: dict) -> None:
        for index, region_state in enumerate(state.get("regions", [])):
            if index < len(widgets):
                self._apply_embedded_structure_state(proxy, widgets[index], region_state, index)

    def _apply_embedded_merge_states(self, proxy, widgets: list, state: dict) -> None:
        for index, merge_state in enumerate(state.get("merge_regions", [])):
            if index < len(widgets):
                self._apply_embedded_merge_state(proxy, widgets[index], merge_state)

    def _apply_embedded_structure_state(self, proxy, widget: dict, state: dict, index: int) -> None:
        proxy._write_widget(widget["name"], state.get("name", f"S{index + 1}"))
        proxy._write_widget(widget["family"], self._family_label(state.get("family", "tpms")))
        proxy._write_widget(widget["tpms"], state.get("tpms"))
        proxy._write_widget(widget["custom"], state.get("custom_enabled"))
        proxy._write_widget(widget["eq"], state.get("custom_equation", ""))
        self._apply_embedded_structure_density_state(proxy, widget, state)
        proxy._write_widget(widget.get("cell"), state.get("cell"))
        self._apply_embedded_structure_color(widget, state)

    def _apply_embedded_structure_density_state(self, proxy, widget: dict, state: dict) -> None:
        field = widget.get("density")
        use_density = str(state.get(THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE)) == DENSITY_CONTROL_MODE
        density = state.get("density", MULTIPLE_DEFAULT_DENSITY)
        thickness = state.get(FIELD_THICKNESS_KEY)
        if field is not None:
            field.setProperty(STRUCTURE_DENSITY_PROPERTY, str(density))
            field.setProperty(FIELD_THICKNESS_KEY, "" if thickness is None else str(thickness))
        proxy._write_widget(widget.get("density_mode"), use_density)
        proxy._write_widget(field, density if use_density else thickness)

    def _apply_embedded_structure_color(self, widget: dict, state: dict) -> None:
        color = state.get("color")
        chip = widget.get("color_chip")
        styler = widget.get("color_chip_style")
        if isinstance(color, str) and chip is not None and styler is not None:
            chip.setProperty("structure_color", color)
            chip.setStyleSheet(styler(color))

    def _apply_embedded_merge_state(self, proxy, widget: dict, state: dict) -> None:
        proxy._write_widget(widget["method"], state.get("method_display", state.get("method")))
        proxy._write_widget(widget.get("boundary_position"), state.get("boundary_position"))
        proxy._write_widget(widget.get("interphase_enabled"), state.get("interphase_enabled"))
        proxy._write_widget(widget.get("interphase_thickness"), state.get("interphase_thickness"))
        proxy._write_widget(widget.get("interphase_family"), state.get("interphase_family"))
        proxy._write_widget(widget.get("interphase_structure"), state.get("interphase_structure"))
        proxy._write_widget(widget.get("interphase_cell"), state.get("interphase_cell"))
        proxy._write_widget(widget.get("interphase_density"), state.get("interphase_density"))
        for key, value in state.get("parameters", {}).items():
            proxy._write_widget(widget.get("param_widgets", {}).get(key), value)

    def _sync_multiple_variant_panels(self) -> None:
        variant = self._selected_multiple_variant()
        for name, button in getattr(self.app, "multiple_variant_buttons", {}).items():
            active = name == variant
            button.setChecked(active)
            button.setStyleSheet(self._multiple_variant_button_style(active))
        self._sync_multiple_variant_groups(variant)

    def _sync_multiple_variant_groups(self, active_variant: str) -> None:
        if active_variant in MULTIPLE_SAMPLE_VARIANTS:
            self._ensure_multiple_variant_loaded(active_variant)
        self.app.multiple_syncing_variant_groups = True
        try:
            for name, group in getattr(self.app, "multiple_variant_groups", {}).items():
                if hasattr(group, "setVisible"):
                    group.setVisible(name == active_variant)
                if hasattr(group, "setChecked"):
                    group.setChecked(name == active_variant)
        finally:
            self.app.multiple_syncing_variant_groups = False

    def _toggle_multiple_variant_group(self, variant: str) -> None:
        group = getattr(self.app, "multiple_variant_groups", {}).get(variant)
        if group is not None and hasattr(group, "setChecked") and hasattr(group, "isChecked"):
            group.setChecked(not group.isChecked())

    def _on_multiple_variant_group_toggled(self, variant: str, expanded: bool) -> None:
        if getattr(self.app, "multiple_syncing_variant_groups", False) or not expanded:
            return
        self._accept_multiple_variant_inline(variant)

    def _multiple_variant_button_style(self, active: bool) -> str:
        return multiple_variant_button_style(active, font_px=9)

    def _replace_multiple_combo_items(self, combo: QComboBox, items: list[str]) -> None:
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        combo.setCurrentText(current if current in items else items[0])
        combo.blockSignals(False)

    def _set_multiple_row_visible(self, key: str, visible: bool) -> None:
        meta = self.app.input_meta.get(key, {})
        row = meta.get("row")
        if row is not None:
            row.setVisible(visible)

    def _refresh_multiple_structure_items(self, family: str) -> None:
        combo = self._multiple_structure_combo()
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self._structure_items_for_multiple_family(family))
        combo.setCurrentText(current if current in [combo.itemText(i) for i in range(combo.count())] else combo.itemText(0))
        combo.blockSignals(False)

    def _structure_items_for_multiple_family(self, family: str) -> list[str]:
        if family == MULTIPLE_FAMILY_LATTICE:
            return structure_items_for_family("lattice")
        if family == MULTIPLE_FAMILY_POROUS:
            return list(MULTIPLE_POROUS_STRUCTURES)
        return structure_items_for_family("tpms")

    def _multiple_family_combo(self) -> QComboBox:
        return self.app.inputs["Multiple_family"]

    def _multiple_structure_combo(self) -> QComboBox:
        return self.app.inputs["Multiple_structure"]

    def _set_multiple_text(self, key: str, value: str) -> None:
        self.app.inputs[key].setText(str(value))

    def _set_multiple_combo(self, key: str, value: str) -> None:
        self.app.inputs[key].setCurrentText(str(value))

    def _default_multiple_sample(self, index: int) -> dict:
        return {
            MULTIPLE_SAMPLE_NAME_KEY: f"S{index + 1}",
            MULTIPLE_SAMPLE_FAMILY_KEY: MULTIPLE_FAMILY_TPMS,
            MULTIPLE_SAMPLE_STRUCTURE_KEY: "Gyroid",
            MULTIPLE_SAMPLE_VARIANT_KEY: MULTIPLE_SAMPLE_VARIANT_NORMAL,
            MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY: [],
            MULTIPLE_SAMPLE_COLOR_KEY: self._default_color(index),
            MULTIPLE_SAMPLE_ORIGIN_MODE_KEY: MULTIPLE_SAMPLE_ORIGIN_AUTO,
            "density": MULTIPLE_DEFAULT_DENSITY,
            "cell": MULTIPLE_DEFAULT_CELL_MM,
            "length": MULTIPLE_DEFAULT_LENGTH_MM,
            "width": MULTIPLE_DEFAULT_WIDTH_MM,
            "height": MULTIPLE_DEFAULT_HEIGHT_MM,
            **self._default_multiple_origin(index),
            MULTIPLE_SAMPLE_MESH_KEY: MULTIPLE_DEFAULT_MESH_MM,
            "seed_count": MULTIPLE_DEFAULT_SEED_COUNT,
            "random_seed": MULTIPLE_DEFAULT_RANDOM_SEED + index,
            "smoothing_sigma": MULTIPLE_DEFAULT_SMOOTHING_SIGMA,
        }

    def _default_color(self, index: int) -> str:
        return MULTIPLE_DEFAULT_COLORS[index % len(MULTIPLE_DEFAULT_COLORS)]

    def _apply_default_multiple_origins(self) -> None:
        for index, sample in enumerate(self.app.multiple_samples):
            if self._is_auto_multiple_origin(sample):
                sample.update(self._default_multiple_origin(index))

    def _default_multiple_origin(self, index: int) -> dict[str, float]:
        column, row, layer = self._multiple_grid_position(index)
        cell_x, cell_y, cell_z = self._multiple_origin_cell()
        return {
            MULTIPLE_SAMPLE_ORIGIN_X_KEY: column * cell_x,
            MULTIPLE_SAMPLE_ORIGIN_Y_KEY: row * cell_y,
            MULTIPLE_SAMPLE_ORIGIN_Z_KEY: layer * cell_z,
        }

    def _multiple_grid_position(self, index: int) -> tuple[int, int, int]:
        grid_x = max(int(getattr(self.app, "multiple_grid_x", 1)), 1)
        grid_y = max(int(getattr(self.app, "multiple_grid_y", 1)), 1)
        return index % grid_x, (index // grid_x) % grid_y, index // (grid_x * grid_y)

    def _multiple_origin_cell(self) -> tuple[float, float, float]:
        samples = getattr(self.app, "multiple_samples", []) or []
        lengths = [self._sample_float(sample, "length", MULTIPLE_DEFAULT_LENGTH_MM) for sample in samples]
        widths = [self._sample_float(sample, "width", MULTIPLE_DEFAULT_WIDTH_MM) for sample in samples]
        heights = [self._sample_float(sample, "height", MULTIPLE_DEFAULT_HEIGHT_MM) for sample in samples]
        spacing = self._multiple_spacing_value()
        return (
            max(lengths or [MULTIPLE_DEFAULT_LENGTH_MM]) + spacing,
            max(widths or [MULTIPLE_DEFAULT_WIDTH_MM]) + spacing,
            max(heights or [MULTIPLE_DEFAULT_HEIGHT_MM]) + spacing,
        )

    def _multiple_spacing_value(self) -> float:
        if MULTIPLE_SPACING_INPUT_KEY in getattr(self.app, "inputs", {}):
            spacing = float(self.app.get_val(MULTIPLE_SPACING_INPUT_KEY))
            self.app.multiple_sample_spacing = spacing
            return spacing
        return self._initial_multiple_spacing_value()

    def _initial_multiple_spacing_value(self) -> float:
        try:
            return float(getattr(self.app, "multiple_sample_spacing", MULTIPLE_DEFAULT_SPACING_MM))
        except (TypeError, ValueError):
            return float(MULTIPLE_DEFAULT_SPACING_MM)

    def _connect_multiple_origin_controls(self) -> None:
        for key in ("Multiple_origin_x", "Multiple_origin_y", "Multiple_origin_z"):
            widget = self.app.inputs.get(key)
            if widget is not None and hasattr(widget, "editingFinished"):
                widget.editingFinished.connect(self._mark_multiple_origin_manual)

    def _connect_multiple_spacing_control(self) -> None:
        widget = self.app.inputs.get(MULTIPLE_SPACING_INPUT_KEY)
        if widget is not None and hasattr(widget, "textChanged"):
            widget.textChanged.connect(self._on_multiple_spacing_text_changed)
        if widget is not None and hasattr(widget, "editingFinished"):
            widget.editingFinished.connect(self._on_multiple_spacing_changed)

    def _connect_multiple_shared_geometry_controls(self, keys: tuple[str, ...] | None = None) -> None:
        for key in keys or self._shared_multiple_geometry_input_keys():
            widget = self.app.inputs.get(key)
            if widget is not None and hasattr(widget, "editingFinished"):
                widget.editingFinished.connect(self._on_multiple_shared_geometry_changed)

    def _mark_multiple_origin_manual(self) -> None:
        sample = self.app.multiple_samples[self.app.multiple_selected_index]
        sample[MULTIPLE_SAMPLE_ORIGIN_MODE_KEY] = MULTIPLE_SAMPLE_ORIGIN_MANUAL

    def _on_multiple_spacing_changed(self) -> None:
        self._store_selected_multiple_sample()
        self.app.multiple_sample_spacing = self._multiple_spacing_value()
        self._apply_default_multiple_origins()
        self._load_multiple_sample(self.app.multiple_selected_index)
        self._refresh_multiple_preview()
        self._schedule_multiple_state_save()

    def _on_multiple_spacing_text_changed(self, text: str) -> None:
        try:
            self.app.multiple_sample_spacing = float(text)
        except (TypeError, ValueError):
            return
        self._schedule_multiple_state_save()

    def _selected_origin_mode(self, existing: dict) -> str:
        return str(existing.get(MULTIPLE_SAMPLE_ORIGIN_MODE_KEY, MULTIPLE_SAMPLE_ORIGIN_AUTO))

    def _is_auto_multiple_origin(self, sample: dict) -> bool:
        return sample.get(MULTIPLE_SAMPLE_ORIGIN_MODE_KEY) == MULTIPLE_SAMPLE_ORIGIN_AUTO

    def _normalize_multiple_origin_modes(self) -> None:
        for index, sample in enumerate(getattr(self.app, "multiple_samples", []) or []):
            if MULTIPLE_SAMPLE_ORIGIN_MODE_KEY in sample:
                continue
            sample[MULTIPLE_SAMPLE_ORIGIN_MODE_KEY] = self._inferred_origin_mode(sample, index)

    def _inferred_origin_mode(self, sample: dict, index: int) -> str:
        expected = self._default_multiple_origin(index)
        if self._origin_matches(sample, expected):
            return MULTIPLE_SAMPLE_ORIGIN_AUTO
        return MULTIPLE_SAMPLE_ORIGIN_MANUAL

    def _origin_matches(self, sample: dict, expected: dict[str, float]) -> bool:
        for key, expected_value in expected.items():
            delta = abs(self._sample_float(sample, key, expected_value) - expected_value)
            if delta > MULTIPLE_ORIGIN_MATCH_TOLERANCE:
                return False
        return True

    def _sample_float(self, sample: dict, key: str, default: float) -> float:
        return float(sample.get(key, default) or default)

    def _multiple_numeric_keys(self) -> dict[str, str]:
        return {
            "Multiple_density": "density",
            "Multiple_cell": "cell",
            "Multiple_lx": "length",
            "Multiple_ly": "width",
            "Multiple_lz": "height",
            "Multiple_origin_x": MULTIPLE_SAMPLE_ORIGIN_X_KEY,
            "Multiple_origin_y": MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
            "Multiple_origin_z": MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
            "Multiple_mesh": MULTIPLE_SAMPLE_MESH_KEY,
            "Multiple_seed_count": "seed_count",
            "Multiple_random_seed": "random_seed",
            "Multiple_smoothing_sigma": "smoothing_sigma",
        }

    @staticmethod
    def _shared_multiple_geometry_input_keys() -> tuple[str, ...]:
        return (
            "Multiple_density",
            "Multiple_cell",
            "Multiple_lx",
            "Multiple_ly",
            "Multiple_lz",
        )

    def _family_key(self, label: str) -> str:
        if label == "Lattice":
            return MULTIPLE_FAMILY_LATTICE
        if label == "Porous":
            return MULTIPLE_FAMILY_POROUS
        return MULTIPLE_FAMILY_TPMS

    def _family_label(self, key: str) -> str:
        if key == MULTIPLE_FAMILY_LATTICE:
            return "Lattice"
        if key == MULTIPLE_FAMILY_POROUS:
            return "Porous"
        return "TPMS"

    def _main_tab_for_multiple_family(self) -> str:
        family = self._family_key(self._multiple_family_combo().currentText())
        if family == MULTIPLE_FAMILY_LATTICE:
            return "lattice"
        return "tpms"

    def _bind_multiple_state_save_widgets(self, widgets) -> None:
        binder = getattr(self.app, "_bind_left_panel_state_save_widget", None)
        if binder is None:
            return
        for widget in widgets:
            binder(widget)

    def _schedule_multiple_state_save(self) -> None:
        scheduler = getattr(self.app, "_schedule_left_panel_state_save", None)
        if scheduler is not None:
            scheduler()


class _MultipleEmbeddedModeApp:
    """Local app facade for embedding mode pages inside Multiple."""

    def __init__(self, main_app, mode: str) -> None:
        self._main_app = main_app
        self.current_mode = mode
        self.current_main_tab = getattr(main_app, "current_main_tab", "tpms")
        self.current_language = getattr(main_app, "current_language", "EN")
        self.inputs = {}
        self.input_meta = {}
        self.page_meta = {}
        self.live_preview_widgets = {}

    def __getattr__(self, name: str):
        owner_attr = getattr(type(self._main_app), name, None)
        if callable(owner_attr):
            return MethodType(owner_attr, self)
        return getattr(self._main_app, name)

    def get_val(self, key: str) -> float:
        widget = self.inputs[key]
        return float(widget.text()) if hasattr(widget, "text") else float(widget.value())

    def register_live_preview_widget(self, widget, mode: str) -> None:
        self.live_preview_widgets.setdefault(mode, []).append(widget)

    def schedule_live_preview(self, _mode: str) -> None:
        return None

    def snapshot_inputs(self) -> dict:
        return {key: self._read_widget(widget) for key, widget in self.inputs.items()}

    def write_mode_values(self, _mode: str, values: dict) -> None:
        for key, value in values.items():
            widget = self.inputs.get(key)
            if widget is not None:
                self._write_widget(widget, value)

    def write_inputs(self, values: dict) -> None:
        for key, value in values.items():
            widget = self.inputs.get(key)
            if widget is not None:
                self._write_widget(widget, value)

    def _read_widget(self, widget):
        if hasattr(widget, "toPlainText"):
            return widget.toPlainText()
        if hasattr(widget, "isChecked"):
            return widget.isChecked()
        if hasattr(widget, "currentText"):
            return widget.currentText()
        return widget.text() if hasattr(widget, "text") else None

    def _write_widget(self, widget, value) -> None:
        if widget is None or value is None:
            return
        if hasattr(widget, "setPlainText"):
            widget.setPlainText(str(value))
        elif hasattr(widget, "setChecked") and isinstance(value, bool):
            widget.setChecked(value)
        elif hasattr(widget, "setValue"):
            self._write_numeric_widget(widget, value)
        elif hasattr(widget, "setCurrentText"):
            self._write_combo_widget(widget, value)
        elif hasattr(widget, "setText"):
            widget.setText(str(value))

    def _write_numeric_widget(self, widget, value) -> None:
        try:
            widget.setValue(float(value))
        except (TypeError, ValueError):
            return

    def _write_combo_widget(self, widget, value) -> None:
        text = str(value)
        finder = getattr(widget, "findData", None)
        if callable(finder):
            index = finder(text)
            if index >= 0:
                widget.setCurrentIndex(index)
                return
        widget.setCurrentText(text)
