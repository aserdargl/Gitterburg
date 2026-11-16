"""Shared structure form used by the Truss and TPMS feature modules."""

from PySide6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget
from localization import PAGE_TITLES, UI_LABELS
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from services.structure_equation_choice import items_with_equation_choice
from services.lattice_variant_constants import LATTICE_VARIANT_KEY, LATTICE_VARIANTS
from services.ui_performance_constants import (
    UI_STEP_DIMENSION_FIELDS_CREATED, UI_STEP_EQUATION_CONTROLS_CREATED,
    UI_STEP_MODE_FIELDS_CREATED, UI_STEP_MODE_PAGE_FINALIZED,
    UI_STEP_MODE_PAGE_HEADER_CREATED, UI_STEP_MODE_PAGE_SHELL_CREATED,
    UI_STEP_SEQUENTIAL_CONTROLS_CREATED, UI_STEP_STRUCTURE_SELECTOR_CREATED,
)
from services.ui_performance_log import record_ui_performance_step
from ui_components.compact_inspector import SAMPLE_CONTROL, STRUCTURE_CONTROL
from ui_components.inspector_sections import organize_inspector_sections_steps, prepare_advanced_section
from ui_components.node_sphere_controls import add_node_sphere_control
from ui_components.equation_editor_factory import create_custom_equation_editor
from ui_components.gradient_spatial_profile_editor import connect_gradient_spatial_profile_dimensions
from ui_components.structure_equation_selection import sync_structure_equation_editor


def family_page_steps(owner, mode, prepared=None):
    """Preserve cooperative creation for sequential and ordinary structure pages."""
    from services.model_service_constants import CORE_LAYERS_MODE

    if mode in {"Hybrid", "Advanced", "Architecture Regions", CORE_LAYERS_MODE}:
        from ui_components.fusion_pages import create_sequential_merge_page_steps

        page = yield from create_sequential_merge_page_steps(owner, mode)
        owner._place_dimensions_first(page)
        return page
    return (yield from owner._registered_mode_page_steps(mode, prepared))


def standard_page_steps(self, mode, prepared=None):
    """Build the existing form in GUI-owned slices without changing control IDs."""
    scroll, _, layout = self._make_scroll_page()
    yield
    existing_input_keys = set(self.app.inputs)
    record_ui_performance_step(UI_STEP_MODE_PAGE_SHELL_CREATED)
    title, subtitle = yield from self._add_mode_page_header_steps(
        layout,
        mode,
        self._subtitle_for_mode(mode),
        coordinate_selector=True,
    )
    yield
    record_ui_performance_step(UI_STEP_MODE_PAGE_HEADER_CREATED)

    catalog_items = prepared["structure_items"] if prepared is not None else self._items_for_mode(mode)
    type_items = items_with_equation_choice(catalog_items)
    selector_row = QWidget(layout.parentWidget())
    yield
    selector_layout = QVBoxLayout(selector_row)
    yield
    selector_layout.setContentsMargins(0, 0, 0, 0)
    selector_layout.setSpacing(4)
    selector_row.setProperty(STRUCTURE_CONTROL, True)
    yield from self.add_input_steps(selector_layout, f"{mode}_type", self._structure_selector_label(mode), is_dropdown=True, combo_items=type_items, wide=196)
    self._place_tpms_morphology_next_to_structure(mode)
    yield
    yield from self.add_input_steps(
        selector_layout,
        f"{mode}_{LATTICE_VARIANT_KEY}",
        "Form",
        is_dropdown=True,
        combo_items=list(LATTICE_VARIANTS),
        wide=196,
    )
    variant_row = self.app.input_meta[f"{mode}_{LATTICE_VARIANT_KEY}"]["row"]
    variant_row.setVisible(self._family_for_mode(mode) == "lattice")
    yield
    add_node_sphere_control(self, selector_layout, mode)
    yield
    self._add_custom_strut_editor_button(selector_layout, mode)
    yield
    if mode == "Graded":
        type_meta = self.app.input_meta.get(f"{mode}_type", {})
        if type_meta.get("label") is not None:
            type_meta["label"].hide()
        if type_meta.get("unit") is not None:
            type_meta["unit"].hide()
    yield
    layout.addWidget(selector_row)
    yield
    record_ui_performance_step(UI_STEP_STRUCTURE_SELECTOR_CREATED)

    parameters = self._make_group(PAGE_TITLES["EN"]["parameters"])
    yield
    parameters_layout = parameters.layout()
    yield from self._add_mode_specific_fields_steps(mode, parameters_layout)
    record_ui_performance_step(UI_STEP_MODE_FIELDS_CREATED)
    inline_unit_cell_keys = {
        "Normal": "Normal_cell",
        "Gradient": "g_cell",
        "Shift": "Shift_cell",
    }
    inline_unit_cell_key = inline_unit_cell_keys.get(mode)
    if inline_unit_cell_key and inline_unit_cell_key in self.app.input_meta:
        selector_layout.addWidget(self.app.input_meta[inline_unit_cell_key]["row"])
    yield

    inline_density_keys = {
        "Normal": "Normal_dens",
        "Shift": "Shift_dens",
    }
    inline_density_key = inline_density_keys.get(mode)
    if inline_density_key and inline_density_key in self.app.input_meta:
        selector_layout.addWidget(self.app.input_meta[inline_density_key]["row"])
    yield

    sample = self._make_group(PAGE_TITLES["EN"]["dimensions"])
    yield
    sample_layout = sample.layout()
    yield from self.add_input_steps(sample_layout, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
    yield from self.add_input_steps(sample_layout, f"{mode}_radius", "Radius", 1, "mm")
    yield from self.add_input_steps(sample_layout, f"{mode}_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
    yield from self.add_input_steps(sample_layout, f"{mode}_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
    yield from self.add_input_steps(sample_layout, f"{mode}_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
    if mode == "Gradient":
        connect_gradient_spatial_profile_dimensions(self.app)
    yield
    yield from self.add_input_steps(sample_layout, f"{mode}_mesh", "Mesh Spacing", 0.05, "mm")
    yield
    sandwich = yield from self._create_sandwich_row_steps(mode, parent=sample_layout.parentWidget())
    sample_layout.addWidget(sandwich)
    yield
    record_ui_performance_step(UI_STEP_DIMENSION_FIELDS_CREATED)
    boundary_widget = self.app.inputs[f"{mode}_bound"]
    boundary_widget.currentTextChanged.connect(lambda _, m=mode: self.app.update_radius_state(m))
    if mode in getattr(self.app, "coordinate_system_selectors", {}):
        coord_note = QLabel("")
        coord_note.setProperty(SAMPLE_CONTROL, True)
        coord_note.setWordWrap(True)
        coord_note.setVisible(False)
        coord_note.setStyleSheet(
            "QLabel { font-size: 10px; color: #6B4A00; background: #FFF8DC; "
            "border: 1px solid #D4AF37; border-radius: 4px; padding: 3px 7px; }"
        )
        if not hasattr(self.app, "_coord_notes"):
            self.app._coord_notes = {}
        self.app._coord_notes[mode] = coord_note
        if mode == "Gradient":
            self.app._gradient_coord_note = coord_note
        layout.addWidget(coord_note)
        boundary_widget.currentTextChanged.connect(lambda _, m=mode: self._update_coord_note(m))
    yield

    custom_group = self._make_group(PAGE_TITLES["EN"]["custom"])
    yield
    custom_group.setVisible(False)
    yield
    custom_layout = custom_group.layout()
    custom_editor = create_custom_equation_editor(UI_LABELS["EN"]["custom_placeholder"])
    custom_editor.setEnabled(False)
    custom_editor.setVisible(False)
    yield

    def on_structure_changed(structure_name):
        sync_structure_equation_editor(structure_name, custom_editor, custom_group)

    structure_selector = self.app.inputs[f"{mode}_type"]
    structure_selector.currentTextChanged.connect(on_structure_changed)
    on_structure_changed(structure_selector.currentText())
    yield

    self.app.inputs[f"{mode}_custom_eq"] = custom_editor
    custom_layout.addWidget(custom_editor)
    yield

    unit_cell_keys = {
        "Normal": [],
        "Gradient": [],
        "Anisotropic": ["aniso_cx", "aniso_cy", "aniso_cz"],
        "Shift": [],
        "Hierarchic": ["hi_c1", "hi_c2"],
    }.get(mode, [])
    unit_cell_group = self._build_unit_cell_group(mode, unit_cell_keys)
    yield
    if unit_cell_group is not None:
        layout.addWidget(unit_cell_group)
    yield
    if mode == "Gradient":
        # Its only general field (g_cell) now belongs to the structure selector.
        # Do not retain an empty group for saved section state to reopen.
        parameters.hide()
        parameters.deleteLater()
        parameters = None
    elif parameters_layout.count() > 0:
        layout.addWidget(parameters)
    yield
    if mode == "Gradient" and hasattr(self.app, "_gradient_parameter_host"):
        self.app._gradient_parameter_host.setProperty(STRUCTURE_CONTROL, True)
        layout.addWidget(self.app._gradient_parameter_host)
    yield
    layout.addWidget(sample)
    yield
    if mode in getattr(self.app, "coordinate_system_selectors", {}):
        layout.addWidget(coord_note)
    yield
    layout.addWidget(custom_group)
    yield
    advanced_group = prepare_advanced_section(mode, layout)
    twist_group = self._add_twist_fields(mode, advanced_group)
    yield
    twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
    generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
    if twist_toggle is not None:
        twist_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
    yield
    if generated_toggle is not None:
        generated_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
    yield
    (advanced_group.layout() if advanced_group is not None else layout).addWidget(twist_group)
    yield

    live_keys = [
        key for key in self.app.inputs
        if key not in existing_input_keys and isinstance(self.app.inputs[key], QLineEdit)
    ]
    live_widgets = [self.app.inputs[key] for key in self.app.inputs if key not in existing_input_keys]
    _live_group, live_toggle, _live_controls_layout = self._add_live_slider_panel(
        layout, mode, live_keys, live_widgets
    )
    yield

    equation_group, equation_box = self._create_equation_group()
    yield
    layout.addWidget(equation_group)
    yield
    self._bind_mode_equation(mode, equation_box)
    yield
    record_ui_performance_step(UI_STEP_EQUATION_CONTROLS_CREATED)
    self.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "custom_editor": custom_editor,
        "section_titles": {
            "custom": custom_group,
            "unit_cell": unit_cell_group,
            "parameters": parameters,
            "sample": sample,
            "twist": twist_group,
            "equation": equation_group,
        },
        "groups": [
            g for g in (
                [unit_cell_group, sample, parameters, custom_group, twist_group, equation_group]
                if mode == "Gradient"
                else [unit_cell_group, parameters, sample, custom_group, twist_group, equation_group]
            ) if g is not None
        ],
        "equation_group": equation_group,
        "equation_box": equation_box,
        "live_toggle": live_toggle,
        "unit_cell_geometry": {
            "before": twist_group if advanced_group is not None else sample,
            "group": None,
            "layout": advanced_group.layout() if advanced_group is not None else layout,
        },
    }
    if advanced_group is not None:
        self.app.page_meta[mode]["advanced_group"] = advanced_group
    yield from self._sync_unit_cell_geometry_group_steps(mode)
    yield from organize_inspector_sections_steps(self, mode, layout, selector_row, sample, twist_group)
    self.app.update_radius_state(mode)
    yield
    record_ui_performance_step(UI_STEP_SEQUENTIAL_CONTROLS_CREATED)
    layout.addStretch()
    record_ui_performance_step(UI_STEP_MODE_PAGE_FINALIZED)
    self._place_dimensions_first(scroll)
    yield
    return scroll
