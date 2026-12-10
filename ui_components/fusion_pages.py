from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QApplication,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from constants import AXES_ITEMS
from core.libraries import get_lattice_equation
from services.custom_equation_catalog import get_custom_equation
from services.structure_equation_choice import is_equation_structure
from localization import PAGE_TITLES
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from services.merge_coordinate import normalized_merge_axis_label
from services.merge_methods import merge_method_by_display_name
from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from services.model_service_constants import (
    CORE_LAYER_AXIS_LABEL,
    CORE_LAYER_CARTESIAN,
    CORE_LAYER_COORDINATES,
    CORE_LAYER_DEBUG_PREFIX,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_SHAPE_LABEL,
    CORE_LAYERS_MODE,
    FIELD_THICKNESS_KEY,
    HYBRID_MODE,
    OVERLAY_AXIS_DEBUG_PREFIX,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.advanced_assembly_constants import (
    ADVANCED_ASSEMBLY_MODE,
    ARCHITECTURE_REGIONS_MODE,
)
from services.fusion_mode_constants import (
    FUSION_NESTED_MERGE_AXIS,
    FUSION_NESTED_MODE,
    nested_volume_default_size,
)
from services.nested_fusion_constants import NESTED_FUSION_VOLUME_SHAPES
from ui_components.custom_widgets import _ChoiceButtonGroup, _NoScrollComboBox
from ui_components.core_layer_volume_controls import (
    attach_core_structure_volume_control_steps,
    core_volume_widget_keys,
)
from ui_components.fusion_structure_size_controls import (
    attach_fusion_structure_size_controls,
    fusion_structure_size_widget_keys,
)
from ui_components.mode_value_collectors import (
    STRUCTURE_THICKNESS_MODE,
    structure_cell_value,
    structure_density_value,
    structure_field_thickness,
    structure_thickness_control_mode,
)
from ui_components.hybrid_layout_constants import HYBRID_OPACITY_COLLAPSED_WIDTH, HYBRID_OPACITY_PANEL_WIDTH, HYBRID_OPACITY_ROW_TOP_GAP
from ui_components.opacity_control import make_opacity_button, make_opacity_panel, make_opacity_wrap

HYBRID_STRUCTURE_COLORS = ["#E53935", "#1E88E5", "#43A047", "#FDD835", "#8E24AA", "#FB8C00", "#00ACC1", "#3949AB"]
from .fusion_card_builders import make_structure_card as make_structure_card, make_merge_card as make_merge_card
from ui_components.structure_card_styles import _apply_hybrid_structure_card_color
from ui_components.assembly_gradient_controls import AssemblyGradientControls
from ui_components.assembly_feature_stack import AssemblyFeatureStack
from ui_components.assembly_part_controls import AssemblyPartControls
from ui_components.numeric_stepper import NumericStepper
from ui_components.compact_inspector import SAMPLE_CONTROL, STRUCTURE_CONTROL


def _is_hybrid_composer(mode: str) -> bool:
    return mode in {"Hybrid", ADVANCED_ASSEMBLY_MODE, ARCHITECTURE_REGIONS_MODE}


class _HybridOpacityCloser(QObject):
    def __init__(self, button: QPushButton, panel: QWidget):
        super().__init__(panel)
        self.button = button
        self.panel = panel
        panel.installEventFilter(self)

    def eventFilter(self, watched, event):
        app = QApplication.instance()
        if watched is self.panel and app is not None:
            if event.type() == QEvent.Type.Show:
                app.installEventFilter(self)
            elif event.type() == QEvent.Type.Hide:
                app.removeEventFilter(self)
        if event.type() != QEvent.Type.MouseButtonPress or not self.panel.isVisible():
            return False
        widget = QApplication.widgetAt(event.globalPosition().toPoint())
        current = widget
        while current is not None:
            if current in {self.panel, self.button}:
                return False
            current = current.parentWidget()
        self.panel.hide()
        self.button.show()
        self.button.setChecked(False)
        return False


class _AssemblyCountStepper(NumericStepper):
    """Use the shared stepper while preserving saved count-field restoration."""

    def __init__(self) -> None:
        super().__init__(1, 10, 0, 1)
        self.setFixedSize(58, 25)
        self.setValue(1)

    def setText(self, value: str) -> None:
        try:
            self.setValue(float(value))
        except (TypeError, ValueError):
            self.setValue(1)


def _combo_selected_value(combo: QComboBox) -> str:
    data = combo.currentData()
    return data if isinstance(data, str) and data else combo.currentText()


def _structure_color(widget: dict, index: int) -> str:
    chip = widget.get("color_chip")
    if chip is not None:
        value = chip.property("structure_color")
        if isinstance(value, str) and value:
            return value
    return str(widget.get("color") or HYBRID_STRUCTURE_COLORS[index % len(HYBRID_STRUCTURE_COLORS)])


def fusion_core_layers_enabled(builder, mode: str) -> bool:
    """Return whether the mode owns per-structure physical volumes."""
    return mode == CORE_LAYERS_MODE or builder._is_fusion_mode(mode)


def hybrid_structure_items(builder) -> list[str]:
    return builder._fusion_items_for_family(builder._family_for_mode("Hybrid"))


def capture_sequential_state(builder, mode: str) -> tuple[list[dict], list[dict]]:
    state = builder.app.sequential_pages[mode]
    structures = []
    merges = []
    for index, widget in enumerate(state.structures):
        structures.append({
            "name": widget["name"].text().strip(),
            "family": builder._family_key_from_text(widget["family"].currentText()),
            "tpms": _combo_selected_value(widget["tpms"]),
            "density": structure_density_value(widget),
            "custom_equation": widget["eq"].toPlainText(),
            "color": _structure_color(widget, index),
            LATTICE_VARIANT_KEY: widget[LATTICE_VARIANT_KEY].currentText(),
        })
        structures[-1].update(widget.get("_core_geometry_state", {}))
        if widget.get("cell") is not None:
            structures[-1].update(_structure_parameter_state(widget))
        if widget.get(CORE_LAYER_LENGTH_X_KEY) is not None:
            structures[-1].update(_structure_volume_state(widget))
    for widget in state.merges:
        merge_state = {
            "method_display": widget["method"].currentData() or widget["method"].currentText(),
            "interphase_enabled": widget["interphase_enabled"].isChecked() if widget.get("interphase_enabled") is not None else False,
            "interphase_thickness": widget["interphase_thickness"].value() if widget.get("interphase_thickness") is not None else 0.0,
            "interphase_family": widget["interphase_family"].currentText() if widget.get("interphase_family") is not None else "Solid",
            "interphase_structure": widget["interphase_structure"].currentData() or widget["interphase_structure"].currentText() if widget.get("interphase_structure") is not None else "Solid",
            "interphase_cell": widget["interphase_cell"].text() if widget.get("interphase_cell") is not None else "1",
            "interphase_density": widget["interphase_density"].text() if widget.get("interphase_density") is not None else "30",
            "parameters": {
                key: (
                    control.currentText()
                    if isinstance(control, (_NoScrollComboBox, _ChoiceButtonGroup))
                    else control.text()
                )
                for key, control in widget["param_widgets"].items()
            },
        }
        if widget.get("boundary_position") is not None:
            merge_state["boundary_position"] = widget["boundary_position"].value()
        merges.append(merge_state)
    return structures, merges


def _structure_parameter_state(widget: dict) -> dict[str, object]:
    return {
        "cell": structure_cell_value(widget),
        THICKNESS_CONTROL_MODE_KEY: structure_thickness_control_mode(widget),
        FIELD_THICKNESS_KEY: structure_field_thickness(widget),
    }


def _structure_volume_state(widget: dict) -> dict[str, object]:
    state = {}
    for key in (*core_volume_widget_keys(), *fusion_structure_size_widget_keys()):
        control = widget.get(key)
        if control is not None and hasattr(control, "value"):
            state[key] = control.value()
        elif control is not None and hasattr(control, "isChecked"):
            state[key] = control.isChecked()
        elif control is not None and hasattr(control, "currentText"):
            state[key] = control.currentText()
        elif isinstance(control, (int, float, str)):
            state[key] = control
    return state


def refresh_sequential_merge_labels(builder, mode: str):
    if mode == HYBRID_MODE or builder._is_fusion_mode(mode):
        return
    state = builder.app.sequential_pages[mode]
    structures = state.structures
    merges = state.merges
    for index, merge_widget in enumerate(merges):
        left_default = f"S{index + 1}" if _is_hybrid_composer(mode) else f"Structure {index + 1}"
        right_default = f"S{index + 2}" if _is_hybrid_composer(mode) else f"Structure {index + 2}"
        left_name = structures[index]["name"].text().strip() or left_default
        right_name = structures[index + 1]["name"].text().strip() or right_default
        left_short = f"S{index + 1}" if left_name.startswith("Structure ") else left_name
        right_short = f"S{index + 2}" if right_name.startswith("Structure ") else right_name
        merge_widget["title"].setText(f"Merge R {index + 1}: {left_short}-{right_short}")
        method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
        merge_widget["description"].setText(method.short_description)


def _structure_card_state(builder, mode: str, preserved: dict | None) -> dict | None:
    if not fusion_core_layers_enabled(builder, mode):
        return preserved
    state = dict(preserved or {})
    state[CORE_LAYER_ENABLED_KEY] = True
    return state


def _sequential_axis_debug_label(builder, mode: str, axis: str) -> str:
    label = normalized_merge_axis_label(axis)
    prefix = CORE_LAYER_DEBUG_PREFIX if fusion_core_layers_enabled(builder, mode) else OVERLAY_AXIS_DEBUG_PREFIX
    if mode == FUSION_NESTED_MODE:
        return f"{prefix}={FUSION_NESTED_MERGE_AXIS}"
    return f"{prefix}={label}"


def rebuild_sequential_regions(builder, mode: str, count: int, prepend: bool = False):
    from ui_components.gui_slices import drain_slices

    return drain_slices(rebuild_sequential_regions_steps(builder, mode, count, prepend))


def rebuild_sequential_regions_steps(builder, mode: str, count: int, prepend: bool = False, *, refresh: bool = True):
    from ui_components.fusion_card_builders import make_structure_card_steps, make_merge_card_steps

    state = builder.app.sequential_pages[mode]
    yield
    preserved_structures, preserved_merges = capture_sequential_state(builder, mode)
    yield
    if prepend and preserved_structures:
        preserved_structures.insert(0, None)
        preserved_merges.insert(0, None)
    yield
    retired_widgets = []
    layout = state.layout
    yield
    container = state.container
    yield
    container.setMinimumHeight(0)
    yield
    if mode == ADVANCED_ASSEMBLY_MODE and hasattr(builder.app, "advanced_base_layout"):
        base_layout = builder.app.advanced_base_layout
        while base_layout.count():
            item = base_layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                retired_widgets.append(item.widget())
        builder.app.assembly_density_note = None
    yield
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            retired_widgets.append(item.widget())
    yield

    structure_widgets = []
    yield
    merge_widgets = []
    yield
    for index in range(count):
        frame, widget = yield from make_structure_card_steps(
            builder,
            mode,
            index,
            _structure_card_state(
                builder,
                mode,
                preserved_structures[index] if index < len(preserved_structures) else None,
            ),
        )
        if mode == ADVANCED_ASSEMBLY_MODE and index == 0:
            builder.app.advanced_base_layout.addWidget(frame)
        else:
            layout.addWidget(frame)
        structure_widgets.append(widget)
        merge_widget = None
        if index < count - 1:
            preserved_merge = preserved_merges[index] if index < len(preserved_merges) else None
            merge_frame, merge_widget = yield from make_merge_card_steps(
                builder,
                mode,
                index,
                preserved_merge,
            )
            merge_widget["frame"] = merge_frame
            if mode == ADVANCED_ASSEMBLY_MODE:
                boundary = NumericStepper(0.001, 0.999, 3, 0.05)
                boundary.setFixedSize(86, 25)
                default = (index + 1) / count
                boundary.setValue(float((preserved_merge or {}).get("boundary_position", default)))
                boundary.setToolTip("Region boundary as a fraction of the selected sample axis.")
                row = QHBoxLayout()
                row.addWidget(QLabel("Boundary (0-1)"))
                row.addWidget(boundary)
                row.addStretch()
                merge_frame.layout().insertLayout(1, row)
                merge_widget["boundary_position"] = boundary
            if mode == ARCHITECTURE_REGIONS_MODE or (mode == ADVANCED_ASSEMBLY_MODE and index > 0):
                widget["layout"].addWidget(merge_frame)
            else:
                layout.addWidget(merge_frame)
            merge_widgets.append(merge_widget)
        yield
    yield

    layout.addStretch()
    yield
    state.structures = structure_widgets
    yield
    state.merges = merge_widgets
    for retired in retired_widgets:
        retired.deleteLater()
    yield
    if mode == CORE_LAYERS_MODE:
        yield from attach_core_structure_volume_control_steps(structure_widgets)
    elif mode == FUSION_NESTED_MODE:
        yield from attach_core_structure_volume_control_steps(
            structure_widgets, show_coordinates=False, show_shape=True,
            show_subtract=False, default_size=nested_volume_default_size,
            allowed_shapes=NESTED_FUSION_VOLUME_SHAPES,
        )
    elif builder._is_fusion_mode(mode):
        attach_fusion_structure_size_controls(structure_widgets)
    yield
    for region in structure_widgets:
        for widget in _structure_live_widgets(region):
            builder.app.register_live_preview_widget(widget, mode)
        if builder._is_fusion_mode(mode):
            builder.app.register_live_preview_widget(region["family"], mode)
    yield
    for merge in merge_widgets:
        builder.app.register_live_preview_widget(merge["method"], mode)
        if merge.get("boundary_position") is not None:
            builder.app.register_live_preview_widget(merge["boundary_position"], mode)
        if merge.get("interphase_enabled") is not None:
            builder.app.register_live_preview_widget(merge["interphase_enabled"], mode)
        if merge.get("interphase_thickness") is not None:
            builder.app.register_live_preview_widget(merge["interphase_thickness"], mode)
        if merge.get("interphase_family") is not None:
            builder.app.register_live_preview_widget(merge["interphase_family"], mode)
        if merge.get("interphase_structure") is not None:
            builder.app.register_live_preview_widget(merge["interphase_structure"], mode)
        if merge.get("interphase_cell") is not None:
            builder.app.register_live_preview_widget(merge["interphase_cell"], mode)
        if merge.get("interphase_density") is not None:
            builder.app.register_live_preview_widget(merge["interphase_density"], mode)
        for widget in merge.get("param_widgets", {}).values():
            builder.app.register_live_preview_widget(widget, mode)
    yield
    if mode in {ADVANCED_ASSEMBLY_MODE, ARCHITECTURE_REGIONS_MODE}:
        widgets = [layout.itemAt(index).widget() for index in range(layout.count())]
        heights = [widget.sizeHint().height() for widget in widgets if widget is not None]
        container.setMinimumHeight(sum(heights) + layout.spacing() * max(len(heights) - 1, 0))
    yield
    if mode == ADVANCED_ASSEMBLY_MODE:
        _sync_assembly_hybrid_ui(builder, refresh=False)
        _sync_assembly_gradient_density_fields(builder, refresh=False)
    yield
    if refresh:
        builder._refresh_sequential_ui(mode)
    yield


def _structure_live_widgets(region: dict) -> list[QWidget]:
    return [
        widget for widget in [
            region["name"],
            region["tpms"],
            region.get("cell"),
            region.get("density_mode"),
            region["density"],
            region["eq"],
            *[region.get(key) for key in core_volume_widget_keys()],
            *[region.get(key) for key in fusion_structure_size_widget_keys()],
        ] if widget is not None
    ]


def refresh_sequential_ui(builder, mode: str):
    if mode not in builder.app.sequential_pages:
        return
    refresh_sequential_merge_labels(builder, mode)
    equation_box = builder.app.page_meta.get(mode, {}).get("equation_box")
    if equation_box is not None and isValid(equation_box):
        builder._set_equation_text(equation_box, sequential_equation_text(builder, mode))
    debug_label = builder.app.page_meta.get(mode, {}).get("debug_label")
    if debug_label is not None and isValid(debug_label):
        state = builder.app.sequential_pages[mode]
        structures = state.structures
        axis_key = "hy_axis" if mode == "Hybrid" else f"{mode}_axis"
        axis = builder.app.inputs.get(axis_key).currentText() if builder.app.inputs.get(axis_key) is not None else "Z"
        debug_parts = [
            f"S{index + 1}={_combo_selected_value(structure['tpms'])}"
            for index, structure in enumerate(structures)
        ]
        debug_parts.append(_sequential_axis_debug_label(builder, mode, axis))
        debug_label.setText(" | ".join(debug_parts))
def update_hybrid_card_opacity(builder, value: int, value_label: QLabel | None = None):
    builder.app.hybrid_card_alpha = int(max(0, min(120, int(value))))
    if value_label is not None:
        value_label.setText(str(int(builder.app.hybrid_card_alpha)))
    state = builder.app.sequential_pages['Hybrid']
    for index, widget in enumerate(state.structures):
        color = _structure_color(widget, index)
        _apply_hybrid_structure_card_color(builder, widget, color)


def _create_advanced_assembly_control_steps(builder):
    group = builder._make_group("Gradient")
    controls = AssemblyGradientControls()
    yield from controls.build_steps(builder.app)
    builder.app.assembly_gradient_controls = controls
    controls.connect_dimensions()
    group.layout().addWidget(controls)
    controls.enabled.hide()
    return group


def _sync_assembly_hybrid_ui(builder, *, refresh: bool = True) -> None:
    enabled = builder.app.inputs.get("Advanced_hybrid_enabled")
    if enabled is None:
        return
    active = enabled.isChecked()
    body = getattr(builder.app, "advanced_hybrid_body", None)
    if body is not None:
        body.setVisible(active)
    for merge in builder.app.sequential_pages["Advanced"].merges:
        frame = merge.get("frame")
        if frame is not None:
            frame.setVisible(active)
    if refresh:
        builder._refresh_sequential_ui(ADVANCED_ASSEMBLY_MODE)


def _sync_assembly_gradient_density_fields(builder, *, refresh: bool = True) -> None:
    enabled = builder.app.inputs.get("Advanced_gradient_enabled")
    if enabled is None:
        return
    builder.app.assembly_gradient_controls.body.setVisible(enabled.isChecked())
    note = getattr(builder.app, "assembly_density_note", None)
    if note is None or not isValid(note):
        note = QLabel("Gradient settings override structure density values.")
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 10px; color: #5A5240;")
        builder.app.advanced_base_layout.addWidget(note)
        builder.app.assembly_density_note = note
    order = getattr(builder.app, "assembly_feature_stack", None)
    features = order.order() if order is not None else []
    gradient_all = "Hybrid" in features and "Gradient" in features and features.index("Hybrid") < features.index("Gradient")
    note.setText("Gradient settings override all region densities." if gradient_all
                 else "Gradient settings override the base structure density.")
    note.setVisible(enabled.isChecked())
    for index, structure in enumerate(builder.app.sequential_pages["Advanced"].structures):
        for key in ("density", "density_mode"):
            control = structure.get(key)
            if control is not None:
                control.setEnabled(not enabled.isChecked() or (index > 0 and not gradient_all))
    if refresh:
        builder._refresh_sequential_ui(ADVANCED_ASSEMBLY_MODE)


def _toggle_assembly_hybrid(builder, checked: bool) -> None:
    if checked and len(builder.app.sequential_pages["Advanced"].structures) < 2:
        builder.app.sequential_pages["Advanced"].count_input.setText("2")
        rebuild_sequential_regions(builder, ADVANCED_ASSEMBLY_MODE, 2)
    _sync_assembly_hybrid_ui(builder)


def _sync_assembly_feature_controls(builder) -> None:
    order = builder.app.assembly_feature_stack.order()
    hybrid = builder.app.inputs["Advanced_hybrid_enabled"].isChecked()
    _toggle_assembly_hybrid(builder, hybrid)
    _sync_assembly_gradient_density_fields(builder)
    twist_group = builder.app.twist_controls[ADVANCED_ASSEMBLY_MODE]["group"]
    twist_group.setChecked("Twist" in order)
    field_twist = "Twist" in order and order[-1] != "Twist"
    builder.app.inputs["Advanced_twist_enabled"].setChecked(field_twist)
    builder.app.inputs["Advanced_twist_after_generated"].setChecked("Twist" in order and not field_twist)


def _structure_control_layout(parent_layout):
    host = QWidget()
    host.setProperty(STRUCTURE_CONTROL, True)
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(parent_layout.spacing())
    parent_layout.addWidget(host)
    return layout


def _add_architecture_regions_activation(builder, layout, regions_group) -> None:
    """Keep region editing closed until a generated Normal sample is selected."""
    controls = _structure_control_layout(layout)
    row = QHBoxLayout()
    button = QPushButton("Divide Generated Sample")
    summary = QLabel("Generate a Normal sample first.")
    summary.setWordWrap(True)
    row.addWidget(button)
    controls.addLayout(row)
    controls.addWidget(summary)
    builder.app.architecture_regions_source_label = summary
    regions_group.hide()

    def activate() -> None:
        sources = getattr(builder.app, "architecture_regions_sources", {})
        family = builder.app.current_main_tab
        source = sources.get(family)
        if source is None:
            summary.setText("Generate a Normal sample first.")
            return
        _seed_architecture_region(builder, source)
        active = getattr(builder.app, "architecture_regions_active", {})
        active[family] = True
        builder.app.architecture_regions_active = active
        summary.setText(
            f"Source: {source['length']:g} × {source['width']:g} × {source['height']:g} mm "
            f"· {source.get('boundary', 'Cuboid')}"
        )
        regions_group.show()

    button.clicked.connect(activate)


def _seed_architecture_region(builder, source: dict) -> None:
    structures = builder.app.sequential_pages["Architecture Regions"].structures
    if not structures:
        return
    first = structures[0]
    selector = first["tpms"]
    architecture = str(source.get("tpms", ""))
    index = selector.findText(architecture)
    if index >= 0:
        selector.setCurrentIndex(index)
    variant = first.get("lattice_variant")
    if variant is not None and source.get("lattice_variant"):
        variant.setCurrentText(str(source["lattice_variant"]))
    equation = first.get("eq")
    if equation is not None and source.get("custom_equation"):
        equation.setPlainText(str(source["custom_equation"]))
    density_mode = first.get("density_mode")
    if density_mode is not None:
        density_mode.setChecked(source.get("thickness_control_mode") != "thickness")
    for key, source_key in (("cell", "cell"), ("density", "density")):
        field = first.get(key)
        if field is not None and source_key in source:
            field.setText(f"{float(source[source_key]):g}")
    if density_mode is not None and not density_mode.isChecked():
        first["density"].setText(f"{float(source.get('field_thickness', 1.0)):g}")


def bind_sequential_inline_sliders(builder, mode: str, toggle) -> None:
    state = builder.app.sequential_pages[mode]
    structures = state.structures
    for structure in structures:
        _bind_structure_inline_sliders(builder, mode, toggle, structure)
    merges = state.merges
    for merge in merges:
        _bind_merge_inline_sliders(builder, mode, toggle, merge)


def _bind_structure_inline_sliders(builder, mode: str, toggle, structure: dict) -> None:
    density_trigger = structure["density_label"] or structure["density_mode"]
    builder._bind_external_inline_live_slider(
        mode, density_trigger, structure["density"],
        "Density / Thickness", (0.01, 95.0, 100, False), toggle,
    )
    if structure.get("cell") is not None:
        builder._bind_external_inline_live_slider(
            mode, structure["cell_label"], structure["cell"], "Cell", (0.1, 20.0, 100, False), toggle,
        )


def _bind_merge_inline_sliders(builder, mode: str, toggle, merge: dict) -> None:
    method = merge_method_by_display_name(builder._selected_merge_display_name(merge["method"]))
    for definition in method.parameter_definitions():
        control = merge.get("param_widgets", {}).get(definition.key)
        label = merge.get("param_labels", {}).get(definition.key)
        spec = builder._merge_parameter_slider_spec(definition)
        if label is not None and isinstance(control, QLineEdit) and spec is not None:
            text = builder._compact_merge_parameter_caption(definition.key, definition.label)
            builder._bind_external_inline_live_slider(mode, label, control, text, spec, toggle)


def collect_sequential_merge_parameters(builder, merge_widget: dict) -> dict:
    method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
    parameters = method.default_parameters()
    interphase_enabled = merge_widget.get("interphase_enabled")
    interphase_thickness = merge_widget.get("interphase_thickness")
    if isinstance(interphase_enabled, QPushButton) and hasattr(interphase_thickness, "value"):
        parameters["interphase_enabled"] = bool(interphase_enabled.isChecked())
        parameters["interphase_thickness"] = float(interphase_thickness.value())
        family_widget = merge_widget.get("interphase_family")
        structure_widget = merge_widget.get("interphase_structure")
        cell_widget = merge_widget.get("interphase_cell")
        density_widget = merge_widget.get("interphase_density")
        if isinstance(family_widget, QComboBox):
            parameters["interphase_family"] = family_widget.currentText().strip().lower()
        if isinstance(structure_widget, QComboBox):
            parameters["interphase_structure"] = structure_widget.currentData() or structure_widget.currentText()
        if isinstance(cell_widget, QLineEdit):
            parameters["interphase_cell"] = float(cell_widget.text() or 1.0)
        if isinstance(density_widget, QLineEdit):
            parameters["interphase_density"] = float(density_widget.text() or 30.0)
    for definition in method.parameter_definitions():
        control = merge_widget["param_widgets"].get(definition.key)
        if control is None:
            continue
        if isinstance(control, (QComboBox, _NoScrollComboBox, _ChoiceButtonGroup)):
            parameters[definition.key] = control.currentText()
        elif definition.kind == "int":
            parameters[definition.key] = int(_merge_parameter_number(control, definition.default))
        else:
            parameters[definition.key] = _merge_parameter_number(control, definition.default)
    return parameters


def _merge_parameter_number(control, default: float) -> float:
    text = control.text() if hasattr(control, "text") else ""
    try:
        return float(text or default)
    except (TypeError, ValueError):
        return float(default)


def _merge_definition_block(builder, index: int, structures: list, merge_widget: dict) -> str:
    method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
    params = collect_sequential_merge_parameters(builder, merge_widget)
    left_name, right_name = _merge_structure_names(index, structures)
    lines = [_merge_context_line(builder, merge_widget, method.display_name)]
    lines.append(method.description_block(f"Merge Region {index + 1}", left_name, right_name, params))
    return "\n".join(line for line in lines if line)


def _merge_structure_names(index: int, structures: list) -> tuple[str, str]:
    left = structures[index]["name"].text().strip() or f"Structure {index + 1}"
    right = structures[index + 1]["name"].text().strip() or f"Structure {index + 2}"
    return left, right


def _merge_context_line(builder, merge_widget: dict, method_name: str) -> str:
    parts = [f"Selected merge method: {method_name}", f"Axis: {_current_sequential_axis(builder)}"]
    boundary = merge_widget.get("boundary_position")
    if boundary is not None and hasattr(boundary, "value"):
        parts.append(f"Boundary: {boundary.value():g}")
    parts.extend(_interphase_definition_parts(merge_widget))
    return " | ".join(parts)


def _current_sequential_axis(builder) -> str:
    axis = builder.app.inputs.get("hy_axis")
    return axis.currentText() if axis is not None and hasattr(axis, "currentText") else "Z"


def _interphase_definition_parts(merge_widget: dict) -> list[str]:
    enabled = merge_widget.get("interphase_enabled")
    if enabled is None or not hasattr(enabled, "isChecked"):
        return []
    if not enabled.isChecked():
        return ["Interphase: off"]
    return ["Interphase: on", *_active_interphase_parts(merge_widget)]


def _active_interphase_parts(merge_widget: dict) -> list[str]:
    return [
        f"Type: {_widget_text(merge_widget.get('interphase_family'), 'Solid')}",
        f"Thickness: {_widget_value(merge_widget.get('interphase_thickness'), 0.0):g} mm",
        f"Structure: {_widget_text(merge_widget.get('interphase_structure'), 'Solid')}",
        f"Cell: {_widget_value(merge_widget.get('interphase_cell'), 1.0):g} mm",
        f"Density: {_widget_value(merge_widget.get('interphase_density'), 30.0):g}%",
    ]


def _widget_text(widget, default: str) -> str:
    if widget is None:
        return default
    data = widget.currentData() if hasattr(widget, "currentData") else None
    return str(data or widget.currentText()) if hasattr(widget, "currentText") else default


def _widget_value(widget, default: float) -> float:
    if widget is None:
        return default
    value = widget.value() if hasattr(widget, "value") else widget.text()
    return float(value or default)


def sequential_equation_text(builder, mode: str):
    state = builder.app.sequential_pages[mode]
    structures = state.structures
    merges = state.merges
    blocks = []
    hybrid_enabled = mode != ADVANCED_ASSEMBLY_MODE or builder.app.inputs.get("Advanced_hybrid_enabled", None) is None or builder.app.inputs["Advanced_hybrid_enabled"].isChecked()
    displayed = structures if hybrid_enabled else structures[:1]
    for index, structure in enumerate(displayed, start=1):
        family = builder._family_key_from_text(structure["family"].currentText())
        name = structure["name"].text().strip() or f"Structure {index}"
        structure_name = _combo_selected_value(structure["tpms"])
        if is_equation_structure(structure_name):
            formula = structure["eq"].toPlainText().strip() or "Custom equation not provided."
        else:
            custom = get_custom_equation(family, structure_name)
            formula = custom.equation if custom is not None else get_lattice_equation(structure_name, family)
        density_summary = (
            "Density: Gradient settings"
            if mode == ADVANCED_ASSEMBLY_MODE and builder.app.inputs.get("Advanced_gradient_enabled") is not None
            and builder.app.inputs["Advanced_gradient_enabled"].isChecked()
            else _structure_parameter_summary(structure)
        )
        blocks.append(
            f"Structure {index}: {name}\n"
            f"Selected Generator: {structure_name}\n"
            f"Family: {structure['family'].currentText()} | {density_summary}\n"
            f"{formula}"
        )
    for index, merge_widget in enumerate(merges if hybrid_enabled else []):
        blocks.append(_merge_definition_block(builder, index, structures, merge_widget))
    return builder._append_twist_note("\n\n".join(blocks), mode)


def _structure_parameter_summary(structure: dict) -> str:
    parts = []
    if structure.get("cell") is not None:
        parts.append(f"Cell: {structure_cell_value(structure):g} mm")
    parts.append(_structure_density_summary(structure))
    return " | ".join(parts)


def _structure_density_summary(structure: dict) -> str:
    if structure_thickness_control_mode(structure) == STRUCTURE_THICKNESS_MODE:
        return f"Thickness: {structure_field_thickness(structure):g} mm"
    return f"Density: {structure_density_value(structure):g}%"


def create_sequential_merge_page(builder, mode: str):
    from ui_components.gui_slices import drain_slices

    return drain_slices(create_sequential_merge_page_steps(builder, mode))


def create_sequential_merge_page_steps(builder, mode: str):
    is_fusion = builder._is_fusion_mode(mode)
    group_before_cards = getattr(builder, "_incremental_page_build", False) and mode != ADVANCED_ASSEMBLY_MODE
    yield
    scroll, _, layout = builder._make_scroll_page()
    yield
    title, subtitle = builder._add_mode_page_header(
        layout,
        mode,
        builder._subtitle_for_mode(mode),
        coordinate_selector=mode not in {CORE_LAYERS_MODE, ARCHITECTURE_REGIONS_MODE} and not is_fusion,
    )
    yield

    params_title = "Partition" if mode == ARCHITECTURE_REGIONS_MODE else PAGE_TITLES["EN"]["parameters"]
    yield
    params = None if is_fusion else builder._make_group(params_title)
    yield
    mesh_state_host = QWidget() if is_fusion else None
    yield
    if mesh_state_host is not None:
        mesh_state_host.setVisible(False)
    yield
    pl = QVBoxLayout(mesh_state_host) if mesh_state_host is not None else params.layout()
    yield
    cell_key = "hy_cell" if mode == "Hybrid" else f"{mode}_cell"
    yield
    axis_key = "hy_axis" if mode == "Hybrid" else f"{mode}_axis"
    yield
    if is_fusion:
        builder.add_input(pl, f"{mode}_mesh", "Mesh Spacing", 0.05, "mm")
    elif mode != CORE_LAYERS_MODE:
        builder.add_input(pl, cell_key, "Unit Cell Size", 1, "mm")
    yield
    if mode == CORE_LAYERS_MODE:
        builder.add_input(pl, axis_key, CORE_LAYER_SHAPE_LABEL, is_dropdown=True, combo_items=list(CORE_LAYER_COORDINATES), wide=196)
        builder.app.inputs[axis_key].setCurrentText(CORE_LAYER_CARTESIAN)
        builder._add_z_origin_selector(pl, mode)
    elif not is_fusion:
        builder.add_input(pl, axis_key, CORE_LAYER_AXIS_LABEL, is_dropdown=True, combo_items=AXES_ITEMS, wide=196)
        builder.app.inputs[axis_key].setCurrentText("Z")
    yield
    unit_cell_group = None
    yield
    if _is_hybrid_composer(mode) and mode != HYBRID_MODE:
        cell_row = builder.app.input_meta[cell_key]["row"]
        axis_row = builder.app.input_meta[axis_key]["row"]
        axis_label = builder.app.input_meta[axis_key]["label"]
        axis_combo = builder.app.inputs[axis_key]
        axis_unit = builder.app.input_meta[axis_key].get("unit")
        if axis_label is not None:
            axis_label.setFixedWidth(82)
        axis_combo.setFixedWidth(56)
        axis_combo.setMinimumWidth(56)
        axis_combo.setMaximumWidth(56)
        if axis_unit is not None:
            axis_unit.setFixedWidth(0)
            axis_unit.hide()
        axis_row.setMaximumWidth(146)
        if mode == ADVANCED_ASSEMBLY_MODE:
            pl.removeWidget(cell_row)
            pl.removeWidget(axis_row)
        else:
            combined_row = QWidget()
            combined_layout = QHBoxLayout(combined_row)
            combined_layout.setContentsMargins(0, 0, 0, 0)
            combined_layout.setSpacing(8)
            combined_layout.addWidget(cell_row)
            if mode == ARCHITECTURE_REGIONS_MODE:
                cell_row.hide()
            combined_layout.addWidget(axis_row)
            combined_layout.addStretch()
            pl.addWidget(combined_row)
    elif mode not in (CORE_LAYERS_MODE, HYBRID_MODE) and not is_fusion:
        unit_cell_group = builder._build_unit_cell_group(mode, [cell_key])
        if unit_cell_group is not None:
            layout.addWidget(unit_cell_group)
    yield
    if params is not None and mode != ADVANCED_ASSEMBLY_MODE:
        layout.addWidget(params)
    yield
    if mesh_state_host is not None:
        layout.addWidget(mesh_state_host)
    yield
    if is_fusion:
        placement = builder._make_group("Placement")
        builder._add_z_origin_selector(placement.layout(), mode)
        layout.addWidget(placement)
    yield

    sample = None if is_fusion or mode == ARCHITECTURE_REGIONS_MODE else builder._make_group(PAGE_TITLES["EN"]["sample"])
    yield
    if sample is not None:
        sl = sample.layout()
        builder.add_input(sl, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        builder.add_input(sl, f"{mode}_radius", "Radius", 1, "mm")
        builder.add_input(sl, f"{mode}_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
        builder.add_input(sl, f"{mode}_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
        if mode != CORE_LAYERS_MODE:
            builder.add_input(sl, f"{mode}_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
        if mode == ADVANCED_ASSEMBLY_MODE:
            sl.addWidget(cell_row)
        mesh_layout = pl if mode == ADVANCED_ASSEMBLY_MODE else sl
        builder.add_input(mesh_layout, f"{mode}_mesh", "Mesh Spacing", 0.05, "mm")
        sl.addWidget(builder._create_sandwich_row(mode, default_thickness=1.0))
        builder.app.inputs[f"{mode}_bound"].currentTextChanged.connect(lambda _, m=mode: builder.app.update_radius_state(m))
        if mode not in {CORE_LAYERS_MODE, ADVANCED_ASSEMBLY_MODE}:
            layout.addWidget(sample)
    yield

    regions_title = "Hybrid Regions" if mode == ADVANCED_ASSEMBLY_MODE else PAGE_TITLES["EN"]["regions"]
    yield
    regions_group = builder._make_group(regions_title)
    yield
    rl = regions_group.layout()
    yield
    if mode == ADVANCED_ASSEMBLY_MODE:
        base_group = builder._make_group("Base Structure")
        builder.app.advanced_base_layout = base_group.layout()
        hybrid_toggle = QCheckBox("Enable Hybrid")
        builder.app.inputs["Advanced_hybrid_enabled"] = hybrid_toggle
        hybrid_toggle.toggled.connect(lambda checked: _toggle_assembly_hybrid(builder, checked))
        rl.addWidget(hybrid_toggle)
        hybrid_toggle.hide()
        hybrid_body = QWidget()
        hybrid_layout = QVBoxLayout(hybrid_body)
        hybrid_layout.setContentsMargins(0, 0, 0, 0)
        hybrid_layout.setSpacing(5)
        hybrid_layout.addWidget(axis_row)
        rl.addWidget(hybrid_body)
        builder.app.advanced_hybrid_body = hybrid_body
        region_layout = hybrid_layout
    else:
        region_layout = rl
    yield
    if _is_hybrid_composer(mode) and not hasattr(builder.app, "hybrid_card_alpha"):
        builder.app.hybrid_card_alpha = 62
    yield
    count_row = QHBoxLayout()
    yield
    count_row.setContentsMargins(0, 0, 0, 0)
    yield
    count_row.setSpacing(5)
    yield
    count_lbl = QLabel("Number of Structures")
    yield
    count_lbl.setMinimumWidth(132)
    yield
    initial_count = 1 if mode == ADVANCED_ASSEMBLY_MODE else 2 if mode == ARCHITECTURE_REGIONS_MODE else 3
    restored_count = getattr(builder.app, "_left_panel_sequential_region_count", None)
    if restored_count is not None:
        initial_count = restored_count(mode, initial_count)
    yield
    if mode == ADVANCED_ASSEMBLY_MODE:
        count_input = _AssemblyCountStepper()
        count_input.setText(str(initial_count))
    else:
        count_input = QLineEdit(str(initial_count))
        count_input.setFixedWidth(builder._numeric_input_width_px())
        count_input.setAlignment(Qt.AlignLeft)
        count_input.setStyleSheet("background: white !important; background-color: white !important;")
        validator = QDoubleValidator(2, 10, 0)
        validator.setLocale(QLocale(QLocale.C))
        count_input.setValidator(validator)
    yield
    apply_btn = QPushButton("Apply")
    yield
    apply_btn.setFixedSize(72, 28)
    yield
    from .workbench_styles import command_button_style
    apply_btn.setStyleSheet(command_button_style("neutral"))
    yield
    apply_btn.clicked.connect(lambda: on_sequential_apply(builder, mode))
    yield
    count_row.addWidget(count_lbl)
    yield
    count_row.addWidget(count_input)
    yield
    count_row.addWidget(apply_btn)
    yield
    if _is_hybrid_composer(mode):
        opacity_btn = make_opacity_button(builder._region_studio_opacity_button_style(False))
        opacity_slider = builder._make_no_scroll_slider(Qt.Orientation.Horizontal) if hasattr(builder, "_make_no_scroll_slider") else None
        if opacity_slider is None:
            from ui_components.custom_widgets import _NoScrollSlider
            opacity_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        opacity_slider.setRange(0, 120)
        opacity_slider.setValue(int(builder.app.hybrid_card_alpha))
        opacity_slider.setFixedSize(120, 20)
        opacity_value = QLabel(str(int(builder.app.hybrid_card_alpha)))
        opacity_value.setFixedWidth(25)
        opacity_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        opacity_value.setProperty("role", "subtle")
        opacity_panel = make_opacity_panel(opacity_slider, opacity_value)
        opacity_wrap = make_opacity_wrap(opacity_btn, opacity_panel)

        def show_opacity_slider(checked: bool) -> None:
            if checked:
                opacity_wrap.setFixedWidth(HYBRID_OPACITY_PANEL_WIDTH)
                opacity_btn.hide()
                opacity_slider.show()
                opacity_value.show()
                opacity_panel.show()
                opacity_slider.setFocus(Qt.FocusReason.MouseFocusReason)
            else:
                opacity_panel.hide()
                opacity_wrap.setFixedWidth(HYBRID_OPACITY_COLLAPSED_WIDTH)
                opacity_btn.show()

        opacity_btn.toggled.connect(show_opacity_slider)
        opacity_slider.valueChanged.connect(lambda value, v=opacity_value: update_hybrid_card_opacity(builder, value, v))
        opacity_filter = _HybridOpacityCloser(opacity_btn, opacity_panel)
        builder.app.hybrid_opacity_filter = opacity_filter
    yield
    count_row.addStretch()
    yield
    region_layout.addLayout(count_row)
    yield
    if _is_hybrid_composer(mode):
        opacity_row = QHBoxLayout()
        opacity_row.setContentsMargins(0, HYBRID_OPACITY_ROW_TOP_GAP, 0, 0)
        opacity_row.setSpacing(0)
        opacity_row.addWidget(opacity_wrap)
        opacity_row.addStretch()
        region_layout.addLayout(opacity_row)
    yield

    debug_label = QLabel("")
    yield
    debug_label.setWordWrap(True)
    yield
    debug_label.setStyleSheet("font-size: 11px; color: #5A5240; font-weight: 600; border: none; background: transparent;")
    yield
    region_layout.addWidget(debug_label)
    yield

    sequence_container = QWidget()
    yield
    sequence_container.setStyleSheet("background: transparent;")
    yield
    sequence_layout = QVBoxLayout(sequence_container)
    yield
    sequence_layout.setContentsMargins(0, 1, 0, 1)
    yield
    sequence_layout.setSpacing(4)
    yield
    region_layout.addWidget(sequence_container)
    yield

    state = builder.app.sequential_pages[mode]
    yield
    state.count_input = count_input
    yield
    state.apply_button = apply_btn
    yield
    state.container = sequence_container
    yield
    state.layout = sequence_layout
    yield
    state.scroll = None
    yield
    state.structures = []
    yield
    state.merges = []
    yield
    if not group_before_cards:
        yield from rebuild_sequential_regions_steps(builder, mode, initial_count, refresh=False)
    yield
    if mode == ARCHITECTURE_REGIONS_MODE:
        _add_architecture_regions_activation(builder, layout, regions_group)
    yield
    twist_group = None if mode == ARCHITECTURE_REGIONS_MODE else builder._add_twist_fields(mode)
    yield
    if mode == ADVANCED_ASSEMBLY_MODE:
        layout.addWidget(sample)
        layout.addWidget(params)
        base_group.setProperty(STRUCTURE_CONTROL, True)
        layout.addWidget(base_group)
        yield
        gradient_group = yield from _create_advanced_assembly_control_steps(builder)
        yield
        builder.app.advanced_hybrid_group = regions_group
        builder.app.assembly_gradient_controls.enabled.toggled.connect(
            lambda _checked: _sync_assembly_gradient_density_fields(builder)
        )
        _sync_assembly_gradient_density_fields(builder, refresh=False)
        _sync_assembly_hybrid_ui(builder, refresh=False)
        twist_feature_toggle = QCheckBox()
        twist_feature_toggle.hide()
        builder.app.inputs["Advanced_twist_feature_enabled"] = twist_feature_toggle
        twist_group.layout().addWidget(twist_feature_toggle)
        for key in ("Advanced_twist_enabled", "Advanced_twist_after_generated"):
            builder.app.inputs[key].hide()
        controls = _structure_control_layout(layout)
        yield
        feature_stack = AssemblyFeatureStack()
        yield from feature_stack.build_steps(
            builder.app, controls,
            {"Gradient": gradient_group, "Hybrid": regions_group, "Twist": twist_group},
            {"Gradient": builder.app.assembly_gradient_controls.enabled,
             "Hybrid": hybrid_toggle, "Twist": twist_feature_toggle},
            lambda: _sync_assembly_feature_controls(builder),
        )
        builder.app.assembly_feature_stack = feature_stack
        yield
        builder.app.assembly_part_controls = AssemblyPartControls(
            builder, controls, builder.app.assembly_feature_stack.button_row,
        )
    else:
        layout.addWidget(regions_group)
    yield
    if mode == CORE_LAYERS_MODE:
        layout.addWidget(sample)
    yield

    if twist_group is not None and mode != ADVANCED_ASSEMBLY_MODE:
        layout.addWidget(twist_group)
    yield

    if not is_fusion and mode in getattr(builder.app, "coordinate_system_selectors", {}):
        coord_note = QLabel("")
        coord_note.setProperty(SAMPLE_CONTROL, True)
        coord_note.setWordWrap(True)
        coord_note.setVisible(False)
        coord_note.setStyleSheet(
            "QLabel { font-size: 10px; color: #6B4A00; background: #FFF8DC; "
            "border: 1px solid #D4AF37; border-radius: 4px; padding: 3px 7px; }"
        )
        if not hasattr(builder.app, "_coord_notes"):
            builder.app._coord_notes = {}
        builder.app._coord_notes[mode] = coord_note
        layout.addWidget(coord_note)
        builder.app.inputs[f"{mode}_bound"].currentTextChanged.connect(
            lambda _, m=mode: builder._update_coord_note(m)
        )
    yield

    live_widgets = [count_input]
    yield
    if mode != ARCHITECTURE_REGIONS_MODE:
        live_widgets.append(builder.app.inputs[f"{mode}_mesh"])
    yield
    if not is_fusion and mode != ARCHITECTURE_REGIONS_MODE:
        live_widgets.extend([
            builder.app.inputs[axis_key], builder.app.inputs[f"{mode}_lx"],
            builder.app.inputs[f"{mode}_ly"], builder.app.inputs[f"{mode}_sandwich_en"],
            builder.app.inputs[f"{mode}_sandwich_thk"], builder.app.inputs[f"{mode}_bound"],
            builder.app.inputs[f"{mode}_radius"],
        ])
        if mode != CORE_LAYERS_MODE:
            live_widgets.extend([builder.app.inputs[f"{mode}_lz"], builder.app.inputs[cell_key]])
    yield
    live_widgets.extend(widget for key, widget in builder.app.inputs.items() if key.startswith(f"{mode}_sandwich_size_"))
    yield
    live_keys = [] if mode == ARCHITECTURE_REGIONS_MODE else [f"{mode}_mesh"] if mode == CORE_LAYERS_MODE or is_fusion else [
        f"{mode}_radius",
        f"{mode}_mesh",
        f"{mode}_lx",
        f"{mode}_ly",
    ]
    yield
    if mode != CORE_LAYERS_MODE and not is_fusion and mode != ARCHITECTURE_REGIONS_MODE:
        live_keys.append(f"{mode}_lz")
    yield
    if mode != CORE_LAYERS_MODE and not is_fusion and mode != ARCHITECTURE_REGIONS_MODE:
        live_keys.insert(0, cell_key)
    yield
    _live_group, live_toggle, _live_controls_layout = builder._add_live_slider_panel(layout, mode, live_keys, live_widgets)
    yield

    equation_group, equation_box = builder._create_equation_group()
    yield
    layout.addWidget(equation_group)
    yield
    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {
            "parameters": params,
            "unit_cell": unit_cell_group,
            "regions": regions_group,
            "twist": twist_group,
            "sample": sample,
            "equation": equation_group,
        },
        "groups": [g for g in [unit_cell_group, params, regions_group, twist_group, sample, equation_group] if g is not None],
        "equation_group": equation_group,
        "equation_box": equation_box,
        "live_toggle": live_toggle,
        "debug_label": debug_label,
    }
    if is_fusion:
        builder.app.page_meta[mode]["inspector_sections"] = {"sample": placement}
    yield
    if group_before_cards:
        # Grow the large card trees in their final parent, avoiding recursive Qt
        # restyling when the inspector groups are moved into place.
        yield from builder.group_empty_inspector_steps(mode, scroll)
        yield from rebuild_sequential_regions_steps(builder, mode, initial_count, refresh=False)
    bind_sequential_inline_sliders(builder, mode, live_toggle)
    yield
    builder._refresh_sequential_ui(mode)
    yield
    if not is_fusion and mode != ARCHITECTURE_REGIONS_MODE:
        builder.app.update_radius_state(mode)
    yield
    layout.addStretch()
    yield
    return scroll


def on_sequential_apply(builder, mode: str):
    state = builder.app.sequential_pages[mode]
    count_input = state.count_input
    try:
        minimum = (2 if builder.app.inputs["Advanced_hybrid_enabled"].isChecked() else 1) if mode == ADVANCED_ASSEMBLY_MODE else 2
        count = max(minimum, min(10, int(float(count_input.text() or "3"))))
    except (ValueError, AttributeError):
        count = 3
    rebuild_sequential_regions(builder, mode, count)
