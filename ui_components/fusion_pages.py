from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QLocale, Qt
from PySide6.QtGui import QColor, QDoubleValidator, QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QDoubleSpinBox,
    QApplication,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from constants import AXES_ITEMS, C_BORDER, C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from core.libraries import get_lattice_equation
from localization import PAGE_TITLES, UI_LABELS
from services.merge_coordinate import normalized_merge_axis_label
from services.merge_methods import merge_method_by_display_name
from services.model_service_constants import (
    CORE_LAYER_AXIS_LABEL,
    CORE_LAYER_BOX_SHELL,
    CORE_LAYER_COORDINATES,
    CORE_LAYER_DEBUG_PREFIX,
    CORE_LAYER_DEFAULT_SPAN_MM,
    CORE_LAYER_DISTANCE_MAX_MM,
    CORE_LAYER_DISTANCE_MIN_MM,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_GLOBAL_HEIGHT_BASE_TEXT,
    CORE_LAYER_GLOBAL_HEIGHT_INPUT_SUFFIX,
    CORE_LAYER_GLOBAL_HEIGHT_LABEL,
    CORE_LAYER_GLOBAL_HEIGHT_UNIT,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_HEIGHT_TOOLTIP,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SHAPE_LABEL,
    CORE_LAYER_TOGGLE_LABEL,
    CORE_LAYER_TOGGLE_SUFFIX,
    CORE_LAYERS_MODE,
    FIELD_THICKNESS_KEY,
    OVERLAY_AXIS_DEBUG_PREFIX,
    THICKNESS_CONTROL_MODE_KEY,
)
from ui_components.custom_widgets import _ChoiceButtonGroup, _NoScrollComboBox
from ui_components.core_layer_range_controls import attach_core_structure_range_controls
from ui_components.mode_value_collectors import (
    STRUCTURE_THICKNESS_MODE,
    structure_cell_value,
    structure_density_value,
    structure_field_thickness,
    structure_thickness_control_mode,
)

HYBRID_STRUCTURE_COLORS = ["#E53935", "#1E88E5", "#43A047", "#FDD835", "#8E24AA", "#FB8C00", "#00ACC1", "#3949AB"]
CORE_TOGGLE_WIDTH = 58
CORE_TOGGLE_HEIGHT = 25
CORE_GLOBAL_HEIGHT_WIDTH = 58
CORE_GLOBAL_HEIGHT_HEIGHT = 25
CORE_GLOBAL_HEIGHT_DECIMALS = 3


from .fusion_card_builders import make_structure_card, make_merge_card

class _NoScrollDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class _InterphaseThicknessEdit(_NoScrollDoubleSpinBox):
    def __init__(self, value: float, unit_label: QLabel):
        super().__init__()
        self.unit_label = unit_label
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(55, 25)
        self.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        self.setRange(0.0, 9999.0)
        self.setDecimals(3)
        self.setSingleStep(0.1)
        self.setKeyboardTracking(False)
        self.setToolTip("Physical thickness in millimeters.\nMin-max: 0-9999 mm")
        self.setStyleSheet(
            "QDoubleSpinBox { background: white; color: #18160F; border: 1px solid #BEB082; "
            "border-radius: 4px; padding: 0px; }"
            "QDoubleSpinBox:disabled { background: #E8E3D8; color: #8B8172; }"
        )
        self.setValue(value)

    def setValue(self, value: float) -> None:
        self.unit_label.setText("mm")
        super().setValue(max(float(value), 0.0))


class _HybridOpacityCloser(QObject):
    def __init__(self, button: QPushButton, panel: QWidget):
        super().__init__(panel)
        self.button = button
        self.panel = panel

    def eventFilter(self, watched, event):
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


def _strip_lattice_variant_suffix(name: str) -> str:
    text = (name or "").strip()
    for suffix in (" (Strut)", " (Sheet)"):
        if text.endswith(suffix):
            return text[: -len(suffix)]
    return text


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


def _color_icon(color: str) -> QIcon:
    pixmap = QPixmap(16, 16)
    qcolor = QColor(color)
    pixmap.fill(qcolor if qcolor.isValid() else QColor("#FFFFFF"))
    return QIcon(pixmap)


def _hybrid_card_background(builder, color: str) -> str:
    qcolor = QColor(color if color else "#FFFFFF")
    if not qcolor.isValid():
        qcolor = QColor("#FFFFFF")
    alpha = int(max(0, min(120, int(getattr(builder.app, "hybrid_card_alpha", 62)))))
    return f"rgba({qcolor.red()}, {qcolor.green()}, {qcolor.blue()}, {alpha})"


def _hybrid_card_border(color: str) -> str:
    qcolor = QColor(color if color else C_BORDER)
    if not qcolor.isValid():
        qcolor = QColor(C_BORDER)
    return qcolor.darker(150).name()


def _hybrid_card_style(builder, color: str) -> str:
    return (
        f"QFrame#HybridStructureCard {{ background: {_hybrid_card_background(builder, color)}; "
        f"border: 1px solid {_hybrid_card_border(color)}; border-radius: 6px; }}"
        "QFrame#HybridStructureCard QLabel { color: #000000; }"
        "QFrame#HybridStructureCard QLineEdit { color: #000000; }"
    )


def _apply_hybrid_structure_card_color(builder, widget: dict, color: str) -> None:
    frame = widget.get("frame")
    if frame is not None:
        frame.setStyleSheet(_hybrid_card_style(builder, color))
    chip = widget.get("color_chip")
    if chip is not None:
        qcolor = QColor(color if color else "#FFFFFF")
        if not qcolor.isValid():
            qcolor = QColor("#FFFFFF")
        chip.setProperty("structure_color", qcolor.name())
        chip.setStyleSheet(widget.get("color_chip_style", lambda c: "")(qcolor.name()))
    widget["color"] = color


def sequential_mode_state(builder, mode: str) -> dict:
    prefix = builder._sequential_mode_prefix(mode)
    return {
        "count_input_attr": f"{prefix}_count_input",
        "apply_btn_attr": f"{prefix}_apply_btn",
        "container_attr": f"{prefix}_sequence_container",
        "layout_attr": f"{prefix}_sequence_layout",
        "scroll_attr": f"{prefix}_sequence_scroll",
        "structure_widgets_attr": f"{prefix}_region_widgets",
        "merge_widgets_attr": f"{prefix}_merge_widgets",
    }


def fusion_core_toggle_key(mode: str) -> str:
    """Return the stored input key for a Fusion core-layer toggle."""
    return f"{mode}{CORE_LAYER_TOGGLE_SUFFIX}"


def fusion_core_layers_enabled(builder, mode: str) -> bool:
    """Return whether a sequential Fusion mode is using core-shell layers."""
    if mode == CORE_LAYERS_MODE:
        return True
    toggle = builder.app.inputs.get(fusion_core_toggle_key(mode))
    return bool(toggle is not None and toggle.isChecked())


def _replace_axis_items(combo: QComboBox, items: list[str], fallback: str) -> None:
    current = combo.currentText()
    combo.blockSignals(True)
    combo.clear()
    combo.addItems(items)
    combo.setCurrentText(current if current in items else fallback)
    combo.blockSignals(False)


def _sync_axis_label(builder, axis_key: str, text: str) -> None:
    label = builder.app.input_meta.get(axis_key, {}).get("label")
    if label is not None:
        label.setText(text)


def _sync_coordinate_selector_enabled(builder, mode: str, enabled: bool) -> None:
    buttons = getattr(builder.app, "coordinate_selector_buttons", {}).get(mode, {})
    for button in buttons.values():
        button.setEnabled(enabled)
        button.setVisible(enabled)
    note = getattr(builder.app, "_coord_notes", {}).get(mode)
    if note is not None and not enabled:
        note.hide()


def _region_count_from_input(builder, mode: str) -> int:
    state = sequential_mode_state(builder, mode)
    count_input = getattr(builder.app, state["count_input_attr"], None)
    try:
        return max(2, min(10, int(float(count_input.text() or "3"))))
    except (ValueError, AttributeError):
        return 3


def sync_fusion_core_controls(builder, mode: str, rebuild: bool = True) -> None:
    """Apply the Fusion core toggle to axis controls and merge cards."""
    core_enabled = fusion_core_layers_enabled(builder, mode)
    axis_key = f"{mode}_axis"
    axis = builder.app.inputs.get(axis_key)
    if axis is not None:
        items = list(CORE_LAYER_COORDINATES) if core_enabled else list(AXES_ITEMS)
        _replace_axis_items(axis, items, CORE_LAYER_BOX_SHELL if core_enabled else "Z")
        _sync_axis_label(builder, axis_key, CORE_LAYER_SHAPE_LABEL if core_enabled else CORE_LAYER_AXIS_LABEL)
    toggle = builder.app.inputs.get(fusion_core_toggle_key(mode))
    if toggle is not None:
        toggle.setStyleSheet(builder._merge_group_button_style(core_enabled))
    _sync_coordinate_selector_enabled(builder, mode, not core_enabled)
    if rebuild:
        rebuild_sequential_regions(builder, mode, _region_count_from_input(builder, mode))


def add_fusion_core_toggle(builder, mode: str, axis_key: str) -> QPushButton:
    """Add the Core toggle beside a Fusion mode's axis selector."""
    toggle = QPushButton(CORE_LAYER_TOGGLE_LABEL)
    toggle.setCheckable(True)
    toggle.setFixedSize(CORE_TOGGLE_WIDTH, CORE_TOGGLE_HEIGHT)
    toggle.setToolTip("Use core-to-shell layer boundaries instead of a straight merge axis.")
    toggle_key = fusion_core_toggle_key(mode)
    builder.app.inputs[toggle_key] = toggle
    builder.app.input_meta[toggle_key] = {
        "label": None,
        "unit": None,
        "base_text": CORE_LAYER_TOGGLE_LABEL,
        "row": builder.app.input_meta[axis_key]["row"],
    }
    axis_layout = builder.app.input_meta[axis_key]["row"].layout()
    axis_layout.insertWidget(max(axis_layout.count() - 1, 0), toggle)
    toggle.toggled.connect(lambda _checked, m=mode: sync_fusion_core_controls(builder, m))
    sync_fusion_core_controls(builder, mode, rebuild=False)
    return toggle


def core_layer_global_height_key(mode: str) -> str:
    """Return the global Z height input key for Core Layers."""
    return f"{mode}{CORE_LAYER_GLOBAL_HEIGHT_INPUT_SUFFIX}"


def add_core_layer_global_height_input(builder, mode: str, axis_key: str) -> QLineEdit:
    """Add one global Core Layers Z height input beside Layer Shape."""
    height_input = QLineEdit(str(int(CORE_LAYER_DEFAULT_SPAN_MM)))
    height_input.setValidator(_positive_distance_validator())
    height_input.setAlignment(Qt.AlignCenter)
    height_input.setFixedSize(CORE_GLOBAL_HEIGHT_WIDTH, CORE_GLOBAL_HEIGHT_HEIGHT)
    height_input.setToolTip(CORE_LAYER_HEIGHT_TOOLTIP)
    height_input.setStyleSheet(builder.app._global_line_edit_style())
    height_key = core_layer_global_height_key(mode)
    height_label, height_unit = _insert_global_height_widgets(
        builder.app.input_meta[axis_key]["row"].layout(),
        height_input,
    )
    builder.app.inputs[height_key] = height_input
    builder.app.input_meta[height_key] = {
        "label": height_label,
        "unit": height_unit,
        "base_text": CORE_LAYER_GLOBAL_HEIGHT_BASE_TEXT,
        "row": builder.app.input_meta[axis_key]["row"],
    }
    return height_input


def _positive_distance_validator() -> QDoubleValidator:
    validator = QDoubleValidator(
        CORE_LAYER_DISTANCE_MIN_MM,
        CORE_LAYER_DISTANCE_MAX_MM,
        CORE_GLOBAL_HEIGHT_DECIMALS,
    )
    validator.setLocale(QLocale(QLocale.C))
    return validator


def _insert_global_height_widgets(axis_layout: QHBoxLayout, height_input: QLineEdit) -> tuple[QLabel, QLabel]:
    insert_index = max(axis_layout.count() - 1, 0)
    label = QLabel(CORE_LAYER_GLOBAL_HEIGHT_LABEL)
    unit = QLabel(CORE_LAYER_GLOBAL_HEIGHT_UNIT)
    axis_layout.insertWidget(insert_index, label)
    axis_layout.insertWidget(insert_index + 1, height_input)
    axis_layout.insertWidget(insert_index + 2, unit)
    return label, unit


def sequential_structure_defaults(builder, mode: str, index: int) -> tuple[str, str]:
    if builder._is_fusion_mode(mode):
        family_defaults = ["tpms", "lattice", "porous", "auxetic"]
        family = family_defaults[index % len(family_defaults)]
    else:
        family = builder._family_for_mode("Hybrid")
    items = builder._fusion_items_for_family(family)
    name = items[index % len(items)] if items else "Gyroid"
    return family, name


def hybrid_structure_items(builder) -> list[str]:
    return builder._fusion_items_for_family(builder._family_for_mode("Hybrid"))


def capture_sequential_state(builder, mode: str) -> tuple[list[dict], list[dict]]:
    state = sequential_mode_state(builder, mode)
    structures = []
    merges = []
    for index, widget in enumerate(getattr(builder.app, state["structure_widgets_attr"], [])):
        structures.append({
            "name": widget["name"].text().strip(),
            "family": builder._family_key_from_text(widget["family"].currentText()),
            "tpms": _combo_selected_value(widget["tpms"]),
            "density": structure_density_value(widget),
            "custom_enabled": widget["custom"].isChecked(),
            "custom_equation": widget["eq"].toPlainText(),
            "color": _structure_color(widget, index),
        })
        if widget.get("cell") is not None:
            structures[-1].update(_structure_parameter_state(widget))
        if widget.get(CORE_LAYER_RANGE_FROM_KEY) is not None:
            structures[-1].update(_structure_range_state(widget))
    for widget in getattr(builder.app, state["merge_widgets_attr"], []):
        merge_state = {
            "method_display": widget["method"].currentData() or widget["method"].currentText(),
            "contact_tolerance": widget["tolerance"].value() if widget.get("tolerance") is not None else 0.0,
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


def _structure_range_state(widget: dict) -> dict[str, object]:
    state = {
        CORE_LAYER_RANGE_FROM_KEY: widget[CORE_LAYER_RANGE_FROM_KEY].value(),
        CORE_LAYER_RANGE_TO_KEY: widget[CORE_LAYER_RANGE_TO_KEY].value(),
    }
    height_control = widget.get(CORE_LAYER_HEIGHT_Z_KEY)
    if height_control is not None:
        state[CORE_LAYER_HEIGHT_Z_KEY] = height_control.value()
    return state


def refresh_sequential_merge_labels(builder, mode: str):
    state = sequential_mode_state(builder, mode)
    structures = getattr(builder.app, state["structure_widgets_attr"], [])
    merges = getattr(builder.app, state["merge_widgets_attr"], [])
    for index, merge_widget in enumerate(merges):
        left_default = f"S{index + 1}" if mode == "Hybrid" else f"Structure {index + 1}"
        right_default = f"S{index + 2}" if mode == "Hybrid" else f"Structure {index + 2}"
        left_name = structures[index]["name"].text().strip() or left_default
        right_name = structures[index + 1]["name"].text().strip() or right_default
        left_short = f"S{index + 1}" if left_name.startswith("Structure ") else left_name
        right_short = f"S{index + 2}" if right_name.startswith("Structure ") else right_name
        merge_widget["title"].setText(f"Merge R {index + 1}: {left_short}-{right_short}")
        method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
        merge_widget["description"].setText(method.short_description)


def _merge_card_state(builder, mode: str, index: int, count: int, preserved: dict | None) -> dict | None:
    if not fusion_core_layers_enabled(builder, mode):
        return preserved
    state = dict(preserved or {})
    state[CORE_LAYER_ENABLED_KEY] = True
    state.setdefault("boundary_position", (index + 1) * CORE_LAYER_DEFAULT_SPAN_MM)
    return state


def _structure_card_state(builder, mode: str, preserved: dict | None) -> dict | None:
    if not fusion_core_layers_enabled(builder, mode):
        return preserved
    state = dict(preserved or {})
    state[CORE_LAYER_ENABLED_KEY] = True
    return state


def _sequential_axis_debug_label(builder, mode: str, axis: str) -> str:
    label = normalized_merge_axis_label(axis)
    prefix = CORE_LAYER_DEBUG_PREFIX if fusion_core_layers_enabled(builder, mode) else OVERLAY_AXIS_DEBUG_PREFIX
    return f"{prefix}={label}"


def rebuild_sequential_regions(builder, mode: str, count: int):
    state = sequential_mode_state(builder, mode)
    preserved_structures, preserved_merges = capture_sequential_state(builder, mode)
    layout = getattr(builder.app, state["layout_attr"])
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()

    structure_widgets = []
    merge_widgets = []
    for index in range(count):
        frame, widget = make_structure_card(
            builder,
            mode,
            index,
            _structure_card_state(
                builder,
                mode,
                preserved_structures[index] if index < len(preserved_structures) else None,
            ),
        )
        layout.addWidget(frame)
        structure_widgets.append(widget)
        merge_widget = None
        if index < count - 1:
            preserved_merge = preserved_merges[index] if index < len(preserved_merges) else None
            merge_frame, merge_widget = make_merge_card(
                builder,
                mode,
                index,
                _merge_card_state(builder, mode, index, count, preserved_merge),
            )
            if mode == "Hybrid":
                widget["layout"].addWidget(merge_frame)
            else:
                layout.addWidget(merge_frame)
            merge_widgets.append(merge_widget)

    layout.addStretch()
    setattr(builder.app, state["structure_widgets_attr"], structure_widgets)
    setattr(builder.app, state["merge_widgets_attr"], merge_widgets)
    if fusion_core_layers_enabled(builder, mode):
        attach_core_structure_range_controls(structure_widgets, merge_widgets, mode != CORE_LAYERS_MODE)
    for region in structure_widgets:
        for widget in _structure_live_widgets(region):
            builder.app.register_live_preview_widget(widget, mode)
        if builder._is_fusion_mode(mode):
            builder.app.register_live_preview_widget(region["family"], mode)
    for merge in merge_widgets:
        builder.app.register_live_preview_widget(merge["method"], mode)
        if merge.get("tolerance") is not None:
            builder.app.register_live_preview_widget(merge["tolerance"], mode)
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
    builder._refresh_sequential_ui(mode)


def _structure_live_widgets(region: dict) -> list[QWidget]:
    return [
        widget for widget in [
            region["name"],
            region["tpms"],
            region.get("cell"),
            region.get("density_mode"),
            region["density"],
            region["custom"],
            region["eq"],
        ] if widget is not None
    ]


def refresh_sequential_ui(builder, mode: str):
    refresh_sequential_merge_labels(builder, mode)
    equation_box = builder.app.page_meta.get(mode, {}).get("equation_box")
    if equation_box is not None and isValid(equation_box):
        builder._set_equation_text(equation_box, sequential_equation_text(builder, mode))
    debug_label = builder.app.page_meta.get(mode, {}).get("debug_label")
    if debug_label is not None and isValid(debug_label):
        state = sequential_mode_state(builder, mode)
        structures = getattr(builder.app, state["structure_widgets_attr"], [])
        axis_key = "hy_axis" if mode == "Hybrid" else f"{mode}_axis"
        axis = builder.app.inputs.get(axis_key).currentText() if builder.app.inputs.get(axis_key) is not None else "Z"
        debug_parts = [
            f"S{index + 1}={_combo_selected_value(structure['tpms'])}"
            for index, structure in enumerate(structures)
        ]
        debug_parts.append(_sequential_axis_debug_label(builder, mode, axis))
        debug_label.setText(" | ".join(debug_parts))
    builder._rebuild_sequential_live_controls(mode)


def rebuild_sequential_live_controls(builder, mode: str):
    meta = builder.app.page_meta.get(mode, {})
    dynamic_layout = meta.get("live_dynamic_layout")
    dynamic_group = meta.get("live_dynamic_group")
    if dynamic_layout is None or dynamic_group is None:
        return
    if not isValid(dynamic_layout) or not isValid(dynamic_group):
        return

    while dynamic_layout.count():
        item = dynamic_layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()

    slider_count = 0
    state = sequential_mode_state(builder, mode)

    density_group = QGroupBox("Structure Sliders")
    density_layout = QVBoxLayout()
    density_layout.setSpacing(4)
    density_group.setLayout(density_layout)
    for index, structure in enumerate(getattr(builder.app, state["structure_widgets_attr"], []), start=1):
        slider_count += _add_structure_sliders(builder, density_layout, structure, index, mode)
    dynamic_layout.addWidget(density_group)

    for index, merge in enumerate(getattr(builder.app, state["merge_widgets_attr"], []), start=1):
        method = merge_method_by_display_name(merge["method"].currentText())
        method_group = QGroupBox(f"Merge {index} Sliders")
        method_layout = QVBoxLayout()
        method_layout.setSpacing(4)
        method_group.setLayout(method_layout)
        local_count = 0
        for definition in method.parameter_definitions():
            control = merge.get("param_widgets", {}).get(definition.key)
            spec = builder._merge_parameter_slider_spec(definition)
            if control is None or spec is None or not isinstance(control, QLineEdit):
                continue
            minimum, maximum, scale, integer = spec
            builder._add_external_bound_slider(
                method_layout,
                control,
                f"M{index} {builder._compact_merge_parameter_caption(definition.key, definition.label)}",
                minimum,
                maximum,
                scale,
                mode,
                integer=integer,
            )
            local_count += 1
            slider_count += 1
        method_group.setVisible(local_count > 0)
        if local_count > 0:
            dynamic_layout.addWidget(method_group)

    dynamic_group.setVisible(slider_count > 0)


def _add_structure_sliders(builder, layout: QVBoxLayout, structure: dict, index: int, mode: str) -> int:
    count = 0
    if structure.get("cell") is not None:
        builder._add_external_bound_slider(layout, structure["cell"], f"S{index} Cell", 0.1, 20.0, 100, mode, integer=False)
        count += 1
    label, minimum, maximum = _structure_value_slider_spec(structure, index)
    builder._add_external_bound_slider(layout, structure["density"], label, minimum, maximum, 100, mode, integer=False)
    return count + 1


def _structure_value_slider_spec(structure: dict, index: int) -> tuple[str, float, float]:
    if structure_thickness_control_mode(structure) == STRUCTURE_THICKNESS_MODE:
        return f"S{index} Thickness", 0.01, 20.0
    return f"S{index} Density", 5.0, 95.0


def update_hybrid_card_opacity(builder, value: int, value_label: QLabel | None = None):
    builder.app.hybrid_card_alpha = int(max(0, min(120, int(value))))
    if value_label is not None:
        value_label.setText(str(int(builder.app.hybrid_card_alpha)))
    state = sequential_mode_state(builder, "Hybrid")
    for index, widget in enumerate(getattr(builder.app, state["structure_widgets_attr"], [])):
        color = _structure_color(widget, index)
        _apply_hybrid_structure_card_color(builder, widget, color)


def collect_sequential_merge_parameters(builder, merge_widget: dict) -> dict:
    method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
    parameters = method.default_parameters()
    tolerance = merge_widget.get("tolerance")
    if isinstance(tolerance, QDoubleSpinBox):
        parameters["contact_tolerance"] = float(tolerance.value())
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
            parameters[definition.key] = int(float(control.text() or definition.default))
        else:
            parameters[definition.key] = float(control.text() or definition.default)
    return parameters


def sequential_equation_text(builder, mode: str):
    state = sequential_mode_state(builder, mode)
    structures = getattr(builder.app, state["structure_widgets_attr"], [])
    merges = getattr(builder.app, state["merge_widgets_attr"], [])
    blocks = []
    for index, structure in enumerate(structures, start=1):
        family = builder._family_key_from_text(structure["family"].currentText())
        name = structure["name"].text().strip() or f"Structure {index}"
        structure_name = _combo_selected_value(structure["tpms"])
        if structure["custom"].isChecked():
            formula = structure["eq"].toPlainText().strip() or "Custom equation not provided."
        else:
            formula = get_lattice_equation(structure_name, family)
        blocks.append(
            f"Structure {index}: {name}\n"
            f"Selected Generator: {structure_name}\n"
            f"Family: {structure['family'].currentText()} | {_structure_parameter_summary(structure)}\n"
            f"{formula}"
        )
    for index, merge_widget in enumerate(merges):
        method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
        left_name = structures[index]["name"].text().strip() or f"Structure {index + 1}"
        right_name = structures[index + 1]["name"].text().strip() or f"Structure {index + 2}"
        blocks.append(
            method.description_block(
                f"Merge Region {index + 1}",
                left_name,
                right_name,
                collect_sequential_merge_parameters(builder, merge_widget),
            )
        )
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
    scroll, _, layout = builder._make_scroll_page()
    title = QLabel(builder.app.mode_titles[mode])
    title.setProperty("role", "heading")
    subtitle = QLabel(builder._subtitle_for_mode(mode))
    subtitle.setProperty("role", "subtle")
    title_row = QHBoxLayout()
    title_row.setContentsMargins(0, 0, 0, 0)
    title_row.setSpacing(6)
    title_row.addWidget(title)
    if mode != CORE_LAYERS_MODE:
        builder._add_coordinate_selector(title_row, mode)
    title_row.addStretch()
    layout.addLayout(title_row)
    layout.addWidget(subtitle)

    params = builder._make_group(PAGE_TITLES["EN"]["parameters"])
    pl = params.layout()
    cell_key = "hy_cell" if mode == "Hybrid" else f"{mode}_cell"
    axis_key = "hy_axis" if mode == "Hybrid" else f"{mode}_axis"
    if mode != CORE_LAYERS_MODE:
        builder.add_input(pl, cell_key, "Unit Cell Size", 1, "mm")
    if mode == CORE_LAYERS_MODE:
        builder.add_input(pl, axis_key, CORE_LAYER_SHAPE_LABEL, is_dropdown=True, combo_items=list(CORE_LAYER_COORDINATES), wide=196)
        builder.app.inputs[axis_key].setCurrentText(CORE_LAYER_BOX_SHELL)
        core_height_input = add_core_layer_global_height_input(builder, mode, axis_key)
    else:
        builder.add_input(pl, axis_key, CORE_LAYER_AXIS_LABEL, is_dropdown=True, combo_items=AXES_ITEMS, wide=196)
        builder.app.inputs[axis_key].setCurrentText("Z")
        if builder._is_fusion_mode(mode):
            add_fusion_core_toggle(builder, mode, axis_key)
        core_height_input = None
    unit_cell_group = None
    if mode == "Hybrid":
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
        combined_row = QWidget()
        combined_layout = QHBoxLayout(combined_row)
        combined_layout.setContentsMargins(0, 0, 0, 0)
        combined_layout.setSpacing(8)
        combined_layout.addWidget(cell_row)
        combined_layout.addWidget(axis_row)
        combined_layout.addStretch()
        pl.addWidget(combined_row)
    elif mode != CORE_LAYERS_MODE:
        unit_cell_group = builder._build_unit_cell_group(mode, [cell_key])
        if unit_cell_group is not None:
            layout.addWidget(unit_cell_group)
    layout.addWidget(params)

    sample = builder._make_group(PAGE_TITLES["EN"]["sample"])
    sl = sample.layout()
    builder.add_input(sl, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
    builder.add_input(sl, f"{mode}_radius", "Radius", 1, "mm")
    builder.add_input(sl, f"{mode}_lx", "Sample Length (X)", 5, "mm")
    builder.add_input(sl, f"{mode}_ly", "Sample Width (Y)", 5, "mm")
    if mode != CORE_LAYERS_MODE:
        builder.add_input(sl, f"{mode}_lz", "Sample Height (Z)", 5, "mm")
    builder.add_input(sl, f"{mode}_mesh", "Mesh Density Points", 30, "")
    sl.addWidget(builder._create_sandwich_row(mode, default_thickness=1.0))
    builder.app.inputs[f"{mode}_bound"].currentTextChanged.connect(lambda _, m=mode: builder.app.update_radius_state(m))
    if mode != CORE_LAYERS_MODE:
        layout.addWidget(sample)

    regions_group = builder._make_group(PAGE_TITLES["EN"]["regions"])
    rl = regions_group.layout()
    if mode == "Hybrid" and not hasattr(builder.app, "hybrid_card_alpha"):
        builder.app.hybrid_card_alpha = 62
    count_row = QHBoxLayout()
    count_row.setSpacing(5)
    count_lbl = QLabel("Number of Structures")
    count_lbl.setMinimumWidth(132)
    count_input = QLineEdit("3")
    count_input.setFixedWidth(builder._numeric_input_width_px())
    count_input.setAlignment(Qt.AlignLeft)
    count_input.setStyleSheet("background: white !important; background-color: white !important;")
    validator = QDoubleValidator(2, 10, 0)
    validator.setLocale(QLocale(QLocale.C))
    count_input.setValidator(validator)
    apply_btn = QPushButton("Apply")
    apply_btn.setFixedSize(72, 28)
    apply_btn.setStyleSheet(
        f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; font-size: 10px; "
        f"border-radius: 6px; border: none; padding: 0px; }}"
        f"QPushButton:hover {{ border: 1.5px solid rgba(255,255,255,0.40); }}"
        f"QPushButton:pressed {{ padding: 0px; }}"
    )
    apply_btn.clicked.connect(lambda: on_sequential_apply(builder, mode))
    count_row.addWidget(count_lbl)
    count_row.addWidget(count_input)
    count_row.addWidget(apply_btn)
    if mode == "Hybrid":
        opacity_btn = QPushButton("Opacity")
        opacity_btn.setCheckable(True)
        opacity_btn.setFixedSize(65, 25)
        opacity_btn.setStyleSheet(builder._region_studio_opacity_button_style(False))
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
        opacity_panel = QWidget()
        opacity_panel.setFixedSize(150, 25)
        opacity_panel_layout = QHBoxLayout(opacity_panel)
        opacity_panel_layout.setContentsMargins(0, 0, 0, 0)
        opacity_panel_layout.setSpacing(5)
        opacity_panel_layout.addWidget(opacity_slider)
        opacity_panel_layout.addWidget(opacity_value)
        opacity_panel.hide()

        opacity_wrap = QWidget()
        opacity_wrap.setFixedSize(150, 25)
        opacity_wrap_layout = QHBoxLayout(opacity_wrap)
        opacity_wrap_layout.setContentsMargins(0, 0, 0, 0)
        opacity_wrap_layout.setSpacing(0)
        opacity_wrap_layout.addWidget(opacity_btn, 0, Qt.AlignRight)
        opacity_wrap_layout.addWidget(opacity_panel, 0, Qt.AlignRight)

        def show_opacity_slider(checked: bool) -> None:
            if checked:
                opacity_btn.hide()
                opacity_slider.show()
                opacity_value.show()
                opacity_panel.show()
                opacity_slider.setFocus(Qt.FocusReason.MouseFocusReason)
            else:
                opacity_panel.hide()
                opacity_btn.show()

        opacity_btn.toggled.connect(show_opacity_slider)
        opacity_slider.valueChanged.connect(lambda value, v=opacity_value: update_hybrid_card_opacity(builder, value, v))
        opacity_filter = _HybridOpacityCloser(opacity_btn, opacity_panel)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(opacity_filter)
        builder.app.hybrid_opacity_filter = opacity_filter
    count_row.addStretch()
    if mode == "Hybrid":
        count_row.addWidget(opacity_wrap)
    rl.addLayout(count_row)

    debug_label = QLabel("")
    debug_label.setWordWrap(True)
    debug_label.setStyleSheet("font-size: 11px; color: #5A5240; font-weight: 600; border: none; background: transparent;")
    rl.addWidget(debug_label)

    sequence_container = QWidget()
    sequence_container.setStyleSheet("background: transparent;")
    sequence_layout = QVBoxLayout(sequence_container)
    sequence_layout.setContentsMargins(0, 1, 0, 1)
    sequence_layout.setSpacing(4)
    rl.addWidget(sequence_container)

    state = sequential_mode_state(builder, mode)
    setattr(builder.app, state["count_input_attr"], count_input)
    setattr(builder.app, state["apply_btn_attr"], apply_btn)
    setattr(builder.app, state["container_attr"], sequence_container)
    setattr(builder.app, state["layout_attr"], sequence_layout)
    setattr(builder.app, state["scroll_attr"], None)
    setattr(builder.app, state["structure_widgets_attr"], [])
    setattr(builder.app, state["merge_widgets_attr"], [])
    rebuild_sequential_regions(builder, mode, 3)
    layout.addWidget(regions_group)
    if mode == CORE_LAYERS_MODE:
        layout.addWidget(sample)

    twist_group = builder._add_twist_fields(mode)
    layout.addWidget(twist_group)

    if mode in getattr(builder.app, "coordinate_selector_buttons", {}):
        coord_note = QLabel("")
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

    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    actions_grid = QGridLayout()
    actions.layout().addLayout(actions_grid)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
    preview_btn = builder._make_action_button(UI_LABELS["EN"]["preview"], C_BTN_BLUE)
    save_btn = builder._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
    stop_btn = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    field_btn = builder._make_action_button("Field", C_BTN_BLUE)
    field_btn.setCheckable(True)
    field_btn.setToolTip("Show scalar field coloring for this hybrid/fusion model.")
    generate_btn.clicked.connect(lambda: builder.app.run_generator(mode))
    preview_btn.clicked.connect(lambda: builder.app.run_generator(mode, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    field_btn.toggled.connect(lambda checked: builder._toggle_hybrid_field_view(field_btn, checked))
    actions_grid.addWidget(generate_btn, 0, 0)
    actions_grid.addWidget(preview_btn, 0, 1)
    actions_grid.addWidget(save_btn, 0, 2)
    actions_grid.addWidget(stop_btn, 0, 3)
    actions_grid.addWidget(field_btn, 1, 0)
    layout.addWidget(actions)

    live_widgets = [
        count_input,
        builder.app.inputs[axis_key],
        builder.app.inputs[f"{mode}_lx"],
        builder.app.inputs[f"{mode}_ly"],
        builder.app.inputs[f"{mode}_mesh"],
        builder.app.inputs[f"{mode}_sandwich_en"],
        builder.app.inputs[f"{mode}_sandwich_thk"],
        builder.app.inputs[f"{mode}_bound"],
        builder.app.inputs[f"{mode}_radius"],
    ]
    if core_height_input is not None:
        live_widgets.append(core_height_input)
    if mode != CORE_LAYERS_MODE:
        live_widgets.append(builder.app.inputs[f"{mode}_lz"])
    if mode != CORE_LAYERS_MODE:
        live_widgets.append(builder.app.inputs[cell_key])
    core_toggle = builder.app.inputs.get(fusion_core_toggle_key(mode))
    if core_toggle is not None:
        live_widgets.append(core_toggle)
    for region in getattr(builder.app, state["structure_widgets_attr"], []):
        live_widgets.extend(_structure_live_widgets(region))
        if builder._is_fusion_mode(mode):
            live_widgets.append(region["family"])
    for merge in getattr(builder.app, state["merge_widgets_attr"], []):
        live_widgets.append(merge["method"])
        live_widgets.append(merge["tolerance"])
        if merge.get("boundary_position") is not None:
            live_widgets.append(merge["boundary_position"])
        live_widgets.extend(merge.get("param_widgets", {}).values())
    live_keys = [
        f"{mode}_radius",
        f"{mode}_mesh",
        f"{mode}_lx",
        f"{mode}_ly",
    ]
    if mode == CORE_LAYERS_MODE:
        live_keys.append(core_layer_global_height_key(mode))
    else:
        live_keys.append(f"{mode}_lz")
    if mode != CORE_LAYERS_MODE:
        live_keys.insert(0, cell_key)
    live_group, live_toggle, live_controls_layout = builder._add_live_slider_panel(layout, mode, live_keys, live_widgets)
    live_dynamic_group = QGroupBox("Hybrid / Fusion Sliders")
    live_dynamic_layout = QVBoxLayout()
    live_dynamic_layout.setSpacing(6)
    live_dynamic_group.setLayout(live_dynamic_layout)
    live_controls_layout.addWidget(live_dynamic_group)
    layout.addWidget(live_group)

    equation_group, equation_box = builder._create_equation_group()
    layout.addWidget(equation_group)
    builder._set_equation_text(equation_box, sequential_equation_text(builder, mode))
    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {
            "parameters": params,
            "unit_cell": unit_cell_group,
            "regions": regions_group,
            "twist": twist_group,
            "sample": sample,
            "actions": actions,
            "live": live_group,
            "equation": equation_group,
        },
        "groups": [g for g in [unit_cell_group, params, regions_group, twist_group, sample, actions, live_group, equation_group] if g is not None],
        "equation_group": equation_group,
        "equation_box": equation_box,
        "live_toggle": live_toggle,
        "live_dynamic_group": live_dynamic_group,
        "live_dynamic_layout": live_dynamic_layout,
        "debug_label": debug_label,
        "field_button": field_btn,
    }
    rebuild_sequential_live_controls(builder, mode)
    refresh_sequential_ui(builder, mode)
    builder.app.update_radius_state(mode)
    layout.addStretch()
    return scroll


def on_sequential_apply(builder, mode: str):
    state = sequential_mode_state(builder, mode)
    count_input = getattr(builder.app, state["count_input_attr"])
    try:
        count = max(2, min(10, int(float(count_input.text() or "3"))))
    except (ValueError, AttributeError):
        count = 3
    rebuild_sequential_regions(builder, mode, count)
    refresh_sequential_ui(builder, mode)
