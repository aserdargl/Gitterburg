from __future__ import annotations

from types import MethodType

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from constants import C_BTN_GREEN
from localization import PAGE_TITLES
from ui_components.button_styles import material_color_button_style
from ui_components.numeric_stepper import NumericStepper
from services.multiple_design_constants import (
    MULTIPLE_DEFAULT_COLORS,
    MULTIPLE_DEFAULT_CELL_MM,
    MULTIPLE_DEFAULT_DENSITY,
    MULTIPLE_DEFAULT_FEATURE_MM,
    MULTIPLE_DEFAULT_GRID_X,
    MULTIPLE_DEFAULT_GRID_Y,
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
    MULTIPLE_MAX_SAMPLE_COUNT,
    MULTIPLE_MODE,
    MULTIPLE_POROUS_STRUCTURES,
    MULTIPLE_SAMPLE_COLOR_KEY,
    MULTIPLE_SAMPLE_FAMILY_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
    MULTIPLE_SAMPLE_ORIGIN_AUTO,
    MULTIPLE_SAMPLE_ORIGIN_MANUAL,
    MULTIPLE_ORIGIN_MATCH_TOLERANCE,
    MULTIPLE_SAMPLE_ORIGIN_MODE_KEY,
    MULTIPLE_SAMPLE_ORIGIN_X_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_MODE_VALUES_KEY,
    MULTIPLE_SAMPLE_MODE_INPUTS_KEY,
    MULTIPLE_SAMPLE_VARIANT_KEY,
    MULTIPLE_SAMPLE_VARIANT_NORMAL,
    MULTIPLE_SAMPLE_VARIANTS,
    MULTIPLE_TOOL_ADD_LABEL,
    MULTIPLE_TOOL_COLOR_LABEL,
    MULTIPLE_TOOL_DELETE_LABEL,
)
from services.structure_item_catalog import structure_items_for_family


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
            self._normalize_multiple_origin_modes()
            return
        self.app.multiple_selected_index = 0
        self.app.multiple_grid_x = MULTIPLE_DEFAULT_GRID_X
        self.app.multiple_grid_y = MULTIPLE_DEFAULT_GRID_Y
        self.app.multiple_samples = [
            self._default_multiple_sample(index) for index in range(MULTIPLE_DEFAULT_SAMPLE_COUNT)
        ]

    def _add_multiple_header(self, layout) -> None:
        title = QLabel("Multiple")
        title.setProperty("role", "heading")
        subtitle = QLabel("Build side-by-side sample variants in one drawing workspace.")
        subtitle.setProperty("role", "subtle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

    def _build_multiple_tools_bar(self, layout) -> None:
        """Build the Multiple toolbar inside the sub-tab panel."""
        self._ensure_multiple_state()
        self._add_grid_tool(layout, "X", "multiple_grid_x_spin", self.app.multiple_grid_x)
        self._add_grid_tool(layout, "Y", "multiple_grid_y_spin", self.app.multiple_grid_y)
        self._add_multiple_toolbar_combo(layout)
        self._add_multiple_color_tool(layout)
        self._add_multiple_toolbar_button(layout, MULTIPLE_TOOL_ADD_LABEL, self._add_multiple_sample)
        self._sync_multiple_toolbar()

    def _add_grid_tool(self, layout, label: str, attr: str, value: int) -> None:
        title = QLabel(label)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        maximum = MULTIPLE_MAX_GRID_X if label == "X" else MULTIPLE_MAX_GRID_Y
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

    def _add_multiple_color_tool(self, layout) -> None:
        button = QPushButton(MULTIPLE_TOOL_COLOR_LABEL)
        button.setFixedSize(70, 28)
        button.clicked.connect(self._choose_multiple_sample_color)
        self.app.multiple_color_button = button
        layout.addWidget(button)

    def _add_multiple_toolbar_button(self, layout, text: str, handler) -> None:
        button = QPushButton(text)
        button.setFixedHeight(28)
        button.clicked.connect(handler)
        layout.addWidget(button)

    def _add_multiple_selector_group(self, layout) -> None:
        group = self._make_group("Samples")
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.app.multiple_sample_buttons = []
        for index in range(MULTIPLE_MAX_SAMPLE_COUNT):
            button = QPushButton(f"S{index + 1}")
            button.setCheckable(True)
            button.setFixedHeight(24)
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
            button = QPushButton(text)
            button.setFixedHeight(24)
            button.clicked.connect(handler)
            row.addWidget(button)
        layout.addLayout(row)

    def _add_multiple_structure_group(self, layout) -> None:
        group = self._make_group(PAGE_TITLES["EN"]["parameters"])
        group_layout = group.layout()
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
        self.add_input(group_layout, "Multiple_spacing", "Spacing Between", MULTIPLE_DEFAULT_SPACING_MM, "mm")
        self._connect_multiple_origin_controls()
        self._connect_multiple_spacing_control()
        self._multiple_family_combo().currentTextChanged.connect(self._on_multiple_family_changed)
        self._multiple_structure_combo().currentTextChanged.connect(self._on_multiple_structure_changed)
        layout.addWidget(group)

    def _add_multiple_sample_group(self, layout) -> None:
        group = self._make_group(PAGE_TITLES["EN"]["dimensions"])
        group_layout = group.layout()
        self.add_input(group_layout, "Multiple_mesh", "Mesh Spacing", MULTIPLE_DEFAULT_MESH_MM, "mm")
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
        button = QPushButton(label)
        button.setCheckable(True)
        button.setFixedHeight(24)
        button.clicked.connect(lambda _checked=False, value=label: self._set_multiple_variant(value))
        self.app.multiple_variant_buttons[label] = button
        return button

    def _add_multiple_variant_content(self, layout) -> None:
        host = QWidget()
        content_layout = QVBoxLayout(host)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(6)
        self.app.multiple_variant_panels = {}
        self.app.multiple_variant_contexts = {}
        for label in MULTIPLE_SAMPLE_VARIANTS:
            self._add_embedded_variant_page(content_layout, label)
        self.app.multiple_variant_content = host
        layout.addWidget(host)

    def _add_embedded_variant_page(self, layout, mode: str) -> None:
        proxy = _MultipleEmbeddedModeApp(self.app, mode)
        builder = self.__class__(proxy)
        proxy.current_main_tab = self._main_tab_for_multiple_family()
        proxy.page_builder = builder
        page = builder.create_mode_page(mode)
        self._bind_multiple_state_save_widgets(proxy.inputs.values())
        panel = self._variant_settings_widget(proxy, mode)
        panel.setVisible(False)
        self.app.multiple_variant_panels[mode] = panel
        self.app.multiple_variant_contexts[mode] = {"app": proxy, "builder": builder, "page": page}
        layout.addWidget(panel)

    def _variant_settings_widget(self, proxy, mode: str) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for group in self._embedded_mode_groups(proxy, mode):
            layout.addWidget(group)
        return host

    def _embedded_mode_groups(self, proxy, mode: str) -> list:
        meta = proxy.page_meta.get(mode, {})
        equation = meta.get("equation_group")
        return [group for group in meta.get("groups", []) if group is not None and group is not equation]

    def _add_multiple_equation_group(self, layout) -> None:
        group, box = self._create_equation_group()
        box.setPlainText("Multiple generates each sample with its own parameters, shifts the meshes along X, and renders them as one preview model.")
        layout.addWidget(group)
        self.app.page_meta[MULTIPLE_MODE] = {"equation_group": group, "equation_box": box}

    def _select_multiple_sample(self, index: int) -> None:
        if index >= len(self.app.multiple_samples):
            return
        self._store_selected_multiple_sample()
        self._load_multiple_sample(index)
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
        samples[index] = self._collect_multiple_sample_from_controls(index)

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
        values = {MULTIPLE_SAMPLE_VARIANT_KEY: variant}
        if variant in MULTIPLE_SAMPLE_VARIANTS:
            values[MULTIPLE_SAMPLE_MODE_VALUES_KEY] = self._embedded_mode_values(variant)
            values[MULTIPLE_SAMPLE_MODE_INPUTS_KEY] = self._embedded_mode_inputs(variant)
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
            "mesh": self.app.get_val("Multiple_mesh"),
        }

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
        column = index % max(int(getattr(self.app, "multiple_grid_x", 1)), 1)
        row = index // max(int(getattr(self.app, "multiple_grid_x", 1)), 1)
        name = str(sample.get(MULTIPLE_SAMPLE_NAME_KEY, f"S{index + 1}"))
        return f"{name} ({column + 1},{row + 1})"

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
        self._resize_multiple_samples(self.app.multiple_grid_x * self.app.multiple_grid_y)
        self._apply_default_multiple_origins()
        self._load_multiple_sample(min(self.app.multiple_selected_index, len(self.app.multiple_samples) - 1))
        self._refresh_multiple_preview()
        self._schedule_multiple_state_save()

    def _resize_multiple_samples(self, count: int) -> None:
        target = max(1, min(int(count), MULTIPLE_MAX_SAMPLE_COUNT))
        while len(self.app.multiple_samples) < target:
            self.app.multiple_samples.append(self._default_multiple_sample(len(self.app.multiple_samples)))
        del self.app.multiple_samples[target:]

    def _grid_spin_value(self, attr: str) -> int:
        spin = getattr(self.app, attr, None)
        return int(spin.value()) if spin is not None else 1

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
        if active:
            return f"QPushButton {{ background: {C_BTN_GREEN}; color: white; font-weight: 700; border-radius: 6px; }}"
        return "QPushButton { background: #FFFFFF; color: #122033; border: 1px solid #B8C7D9; border-radius: 6px; }"

    def _add_multiple_sample(self) -> None:
        self._store_selected_multiple_sample()
        if len(self.app.multiple_samples) >= MULTIPLE_MAX_SAMPLE_COUNT:
            return
        self.app.multiple_samples.append(self._default_multiple_sample(len(self.app.multiple_samples)))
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

    def _set_multiple_variant_surface_visible(self, visible: bool) -> None:
        for name in ("multiple_variant_button_row", "multiple_variant_content"):
            widget = getattr(self.app, name, None)
            if widget is not None:
                widget.setVisible(visible)

    def _selected_multiple_variant(self) -> str:
        variant = getattr(self.app, "multiple_selected_variant", MULTIPLE_SAMPLE_VARIANT_NORMAL)
        if variant in MULTIPLE_SAMPLE_VARIANTS:
            return variant
        return MULTIPLE_SAMPLE_VARIANT_NORMAL

    def _load_multiple_variant_values(self, sample: dict) -> None:
        self.app.multiple_selected_variant = str(sample.get(MULTIPLE_SAMPLE_VARIANT_KEY, MULTIPLE_SAMPLE_VARIANT_NORMAL))
        self._restore_embedded_mode_values(sample)
        self._sync_multiple_variant_panels()

    def _restore_embedded_mode_values(self, sample: dict) -> None:
        variant = self._selected_multiple_variant()
        values = sample.get(MULTIPLE_SAMPLE_MODE_INPUTS_KEY, {})
        if variant in MULTIPLE_SAMPLE_VARIANTS and isinstance(values, dict):
            self._write_embedded_inputs(variant, values)

    def _embedded_mode_values(self, mode: str) -> dict:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        proxy = context.get("app")
        if proxy is None:
            return {}
        collector = getattr(type(self.app), "_collect_mode_values")
        return dict(collector(proxy, mode))

    def _embedded_mode_inputs(self, mode: str) -> dict:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        proxy = context.get("app")
        return proxy.snapshot_inputs() if proxy is not None else {}

    def _write_embedded_inputs(self, mode: str, values: dict) -> None:
        context = getattr(self.app, "multiple_variant_contexts", {}).get(mode, {})
        proxy = context.get("app")
        if proxy is not None:
            proxy.write_inputs(values)

    def _sync_multiple_variant_panels(self) -> None:
        variant = self._selected_multiple_variant()
        for name, button in getattr(self.app, "multiple_variant_buttons", {}).items():
            active = name == variant
            button.setChecked(active)
            button.setStyleSheet(self._multiple_variant_button_style(active))
        for name, panel in getattr(self.app, "multiple_variant_panels", {}).items():
            panel.setVisible(name == variant)

    def _multiple_variant_button_style(self, active: bool) -> str:
        if active:
            return f"QPushButton {{ background: {C_BTN_GREEN}; color: white; font-weight: 700; border-radius: 5px; }}"
        return "QPushButton { background: #FFFFFF; color: #122033; border: 1px solid #B8C7D9; border-radius: 5px; }"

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
            MULTIPLE_SAMPLE_COLOR_KEY: self._default_color(index),
            MULTIPLE_SAMPLE_ORIGIN_MODE_KEY: MULTIPLE_SAMPLE_ORIGIN_AUTO,
            "density": MULTIPLE_DEFAULT_DENSITY,
            "cell": MULTIPLE_DEFAULT_CELL_MM,
            "length": MULTIPLE_DEFAULT_LENGTH_MM,
            "width": MULTIPLE_DEFAULT_WIDTH_MM,
            "height": MULTIPLE_DEFAULT_HEIGHT_MM,
            **self._default_multiple_origin(index),
            "mesh": MULTIPLE_DEFAULT_MESH_MM,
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
        column = index % max(int(getattr(self.app, "multiple_grid_x", 1)), 1)
        row = index // max(int(getattr(self.app, "multiple_grid_x", 1)), 1)
        cell_x, cell_y = self._multiple_origin_cell()
        return {
            MULTIPLE_SAMPLE_ORIGIN_X_KEY: column * cell_x,
            MULTIPLE_SAMPLE_ORIGIN_Y_KEY: row * cell_y,
            MULTIPLE_SAMPLE_ORIGIN_Z_KEY: MULTIPLE_DEFAULT_ORIGIN_Z_MM,
        }

    def _multiple_origin_cell(self) -> tuple[float, float]:
        samples = getattr(self.app, "multiple_samples", []) or []
        lengths = [self._sample_float(sample, "length", MULTIPLE_DEFAULT_LENGTH_MM) for sample in samples]
        widths = [self._sample_float(sample, "width", MULTIPLE_DEFAULT_WIDTH_MM) for sample in samples]
        spacing = self._multiple_spacing_value()
        return max(lengths or [MULTIPLE_DEFAULT_LENGTH_MM]) + spacing, max(widths or [MULTIPLE_DEFAULT_WIDTH_MM]) + spacing

    def _multiple_spacing_value(self) -> float:
        if "Multiple_spacing" in getattr(self.app, "inputs", {}):
            return float(self.app.get_val("Multiple_spacing"))
        return MULTIPLE_DEFAULT_SPACING_MM

    def _connect_multiple_origin_controls(self) -> None:
        for key in ("Multiple_origin_x", "Multiple_origin_y", "Multiple_origin_z"):
            widget = self.app.inputs.get(key)
            if widget is not None and hasattr(widget, "editingFinished"):
                widget.editingFinished.connect(self._mark_multiple_origin_manual)

    def _connect_multiple_spacing_control(self) -> None:
        widget = self.app.inputs.get("Multiple_spacing")
        if widget is not None and hasattr(widget, "editingFinished"):
            widget.editingFinished.connect(self._on_multiple_spacing_changed)

    def _mark_multiple_origin_manual(self) -> None:
        sample = self.app.multiple_samples[self.app.multiple_selected_index]
        sample[MULTIPLE_SAMPLE_ORIGIN_MODE_KEY] = MULTIPLE_SAMPLE_ORIGIN_MANUAL

    def _on_multiple_spacing_changed(self) -> None:
        self._store_selected_multiple_sample()
        self._apply_default_multiple_origins()
        self._load_multiple_sample(self.app.multiple_selected_index)
        self._refresh_multiple_preview()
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
            "Multiple_mesh": "mesh",
            "Multiple_seed_count": "seed_count",
            "Multiple_random_seed": "random_seed",
            "Multiple_smoothing_sigma": "smoothing_sigma",
        }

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
        if hasattr(widget, "setPlainText"):
            widget.setPlainText(str(value))
        elif hasattr(widget, "setChecked") and isinstance(value, bool):
            widget.setChecked(value)
        elif hasattr(widget, "setCurrentText"):
            widget.setCurrentText(str(value))
        elif hasattr(widget, "setText"):
            widget.setText(str(value))
