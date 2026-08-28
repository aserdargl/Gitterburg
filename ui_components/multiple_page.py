from __future__ import annotations


import shiboken6

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QCheckBox,
    QComboBox,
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
from services.multiple_workspace_state import (
    sample_template,
)
from ui_components.multiple_embedded_mode_app import _MultipleEmbeddedModeApp
from ui_components.multiple_embedded_state_mixin import MultipleEmbeddedStateMixin
from ui_components.multiple_grid_state_mixin import MultipleGridStateMixin
from ui_components.multiple_chain_dialog_mixin import MultipleChainDialogMixin
from services.structure_item_catalog import canonical_structure_item, structure_items_for_family
from ui_components.structure_combo_tooltips import apply_structure_item_tooltips


_LEFT_PANEL_RESTORED_MULTIPLE_ATTR = "_left_panel_restored_multiple_state"


def _is_live_qt_widget(widget: object) -> bool:
    if not isinstance(widget, QObject):
        return widget is not None
    return bool(shiboken6.isValid(widget))


class MultiplePageMixin(MultipleEmbeddedStateMixin, MultipleGridStateMixin, MultipleChainDialogMixin):
    def _create_multiple_page(self):
        """Create the single Multiple workspace page."""
        self._ensure_multiple_state()
        scroll, _, layout = self._make_scroll_page()
        self._add_multiple_header(layout)
        self._add_multiple_properties_group(layout)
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

    def _add_multiple_properties_group(self, layout) -> None:
        group = self._make_group("Multiple Properties")
        group.setObjectName("MultiplePropertiesGroup")
        group_layout = group.layout()
        self._add_multiple_grid_tools(group_layout)
        self._add_multiple_sample_tools(group_layout)
        self._add_multiple_property_actions(group_layout)
        layout.addWidget(group)
        self._sync_multiple_toolbar()

    def _add_multiple_grid_tools(self, layout) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for label, attr in (("X", "multiple_grid_x"), ("Y", "multiple_grid_y"), ("Z", "multiple_grid_z")):
            self._add_grid_tool(row, label, f"{attr}_spin", getattr(self.app, attr))
        row.addStretch()
        layout.addLayout(row)

    def _add_multiple_sample_tools(self, layout) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self._add_multiple_toolbar_combo(row)
        self._add_multiple_selection_highlight_tool(row)
        self._add_multiple_color_tool(row)
        row.addStretch()
        layout.addLayout(row)

    def _add_multiple_property_actions(self, layout) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self._add_multiple_chain_tool(row)
        self._add_multiple_add_tool(row)
        row.addStretch()
        layout.addLayout(row)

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

    def store_selected_multiple_sample(self) -> None:
        """Persist the visible Multiple controls into the active sample."""
        self._store_selected_multiple_sample()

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
        return sample_template(
            samples,
            getattr(self.app, "multiple_selected_index", 0),
            index,
            self._default_multiple_sample(index),
        )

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

    def _accept_multiple_variant_inline(self, variant: str) -> None:
        self.app.multiple_selected_variant = variant
        self.app.multiple_operation_chain = [variant]
        self._sync_multiple_variant_panels()
        self._store_selected_multiple_sample()
        self._schedule_multiple_state_save()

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
        current = canonical_structure_item(combo.currentText())
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        apply_structure_item_tooltips(combo)
        combo.setCurrentText(current if current in items else items[0])
        combo.blockSignals(False)

    def _set_multiple_row_visible(self, key: str, visible: bool) -> None:
        meta = self.app.input_meta.get(key, {})
        row = meta.get("row")
        if row is not None:
            row.setVisible(visible)

    def _refresh_multiple_structure_items(self, family: str) -> None:
        combo = self._multiple_structure_combo()
        current = canonical_structure_item(combo.currentText())
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self._structure_items_for_multiple_family(family))
        apply_structure_item_tooltips(combo)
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
