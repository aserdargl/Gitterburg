from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QLineEdit, QPushButton, QWidget

from constants import DROPDOWN_BACKGROUND

from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_DISTANCE_MAX_MM,
    CORE_LAYER_DISTANCE_MIN_MM,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_VOLUME_BOX,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SHAPES,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
)

CORE_VOLUME_FIELD_WIDTH = 46
CORE_VOLUME_FIELD_HEIGHT = 24
CORE_VOLUME_DEFAULT_CENTER = 5.0
CORE_VOLUME_DEFAULT_SIZE = 10.0
CORE_VOLUME_ROW_LABEL_WIDTH = 48
CORE_VOLUME_AXIS_LABEL_WIDTH = 42
CORE_VOLUME_SUBTRACT_BUTTON_WIDTH = 74
CORE_VOLUME_SHAPE_WIDTH = 88
CORE_VOLUME_COLUMN_SPACING = 2


class CoreVolumeInput(QLineEdit):
    """Line-edit control for Core Layers physical box values."""

    def __init__(self, value: float, minimum: float) -> None:
        super().__init__(_volume_text(value))
        self.minimum = float(minimum)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(CORE_VOLUME_FIELD_WIDTH, CORE_VOLUME_FIELD_HEIGHT)
        self.setValidator(_volume_validator(self.minimum))
        self.setStyleSheet(_volume_field_style())

    def value(self) -> float:
        """Return the current millimeter value."""
        return _text_to_volume(self.text(), self.minimum)


def attach_core_structure_volume_controls(
    structure_widgets: list[dict[str, Any]], show_coordinates: bool = True,
    show_shape: bool = True, show_subtract: bool = True,
    default_size: Callable[[int], float] | None = None,
    allowed_shapes: tuple[str, ...] = CORE_LAYER_VOLUME_SHAPES,
) -> None:
    """Attach explicit volume controls to every Core Layers structure card."""
    from ui_components.gui_slices import drain_slices

    drain_slices(attach_core_structure_volume_control_steps(
        structure_widgets, show_coordinates, show_shape, show_subtract, default_size, allowed_shapes,
    ))


def attach_core_structure_volume_control_steps(
    structure_widgets: list[dict[str, Any]], show_coordinates: bool = True,
    show_shape: bool = True, show_subtract: bool = True,
    default_size: Callable[[int], float] | None = None,
    allowed_shapes: tuple[str, ...] = CORE_LAYER_VOLUME_SHAPES,
):
    for index, structure in enumerate(structure_widgets):
        size = CORE_VOLUME_DEFAULT_SIZE if default_size is None else default_size(index)
        row = yield from _volume_row_steps(structure, show_coordinates, show_shape, show_subtract, size, allowed_shapes)
        structure["layout"].insertWidget(2, row)
        yield


def core_volume_widget_keys() -> tuple[str, ...]:
    """Return all Core Layers volume widget keys."""
    return (CORE_LAYER_VOLUME_SHAPE_KEY, *_main_volume_keys(), CORE_LAYER_SUBTRACT_ENABLED_KEY, CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY, *_subtract_volume_keys())


def _volume_row_steps(
    structure: dict[str, Any], show_coordinates: bool, show_shape: bool,
    show_subtract: bool, default_size: float, allowed_shapes: tuple[str, ...],
):
    row = QWidget()
    grid = QGridLayout(row)
    grid.setContentsMargins(0, 2, 0, 0)
    grid.setHorizontalSpacing(CORE_VOLUME_COLUMN_SPACING)
    grid.setVerticalSpacing(3)
    _add_main_volume_controls(grid, structure, show_coordinates, show_shape, default_size, allowed_shapes)
    yield
    if show_subtract:
        _add_subtract_volume_controls(grid, structure)
        yield
    return row


def _add_main_volume_controls(
    grid: QGridLayout, structure: dict[str, Any], show_coordinates: bool,
    show_shape: bool, default_size: float, allowed_shapes: tuple[str, ...],
) -> None:
    shape = _add_shape_selector(grid, structure, CORE_LAYER_VOLUME_SHAPE_KEY, 0, options=allowed_shapes)
    shape.setVisible(show_shape)
    center_label = _add_label(grid, "Center", 1, 0)
    center_fields = _add_labeled_inputs(grid, structure, _center_specs(False), 1, 1, 0.0, _center_minimum())
    _set_widgets_visible([center_label, *center_fields], show_coordinates)
    _add_label(grid, "Size", 2, 0)
    fields = _add_labeled_inputs(grid, structure, _size_specs(False), 2, 1, default_size, CORE_LAYER_DISTANCE_MIN_MM)
    shape.currentTextChanged.connect(lambda text: _sync_shape_fields(text, fields))
    _sync_shape_fields(shape.currentText(), fields)


def _set_widgets_visible(widgets: list[QWidget], visible: bool) -> None:
    for widget in widgets:
        widget.setVisible(visible)


def _add_subtract_volume_controls(grid: QGridLayout, structure: dict[str, Any]) -> None:
    toggle = QPushButton("Subtract")
    toggle.setCheckable(True)
    toggle.setFixedSize(CORE_VOLUME_SUBTRACT_BUTTON_WIDTH, CORE_VOLUME_FIELD_HEIGHT)
    toggle.setChecked(bool(structure.get(CORE_LAYER_SUBTRACT_ENABLED_KEY, False)))
    toggle.setStyleSheet(_subtract_button_style(toggle.isChecked()))
    structure[CORE_LAYER_SUBTRACT_ENABLED_KEY] = toggle
    grid.addWidget(toggle, 3, 0, 1, 2, Qt.AlignLeft)
    shape = _add_shape_selector(grid, structure, CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY, 3, 2)
    fields = [
        *_add_labeled_inputs(grid, structure, _center_specs(True), 4, 1, 0.0, _center_minimum()),
        *_add_labeled_inputs(grid, structure, _size_specs(True), 5, 1, 0.0, CORE_LAYER_DISTANCE_MIN_MM),
    ]
    labels = [_add_label(grid, "Center", 4, 0), _add_label(grid, "Size", 5, 0)]
    shape.currentTextChanged.connect(lambda text: _sync_shape_fields(text, fields[6:]))
    toggle.toggled.connect(lambda checked: _sync_subtract_controls(toggle, labels, [shape, *fields], checked))
    _sync_shape_fields(shape.currentText(), fields[6:])
    _sync_subtract_controls(toggle, labels, [shape, *fields], toggle.isChecked())


def _add_shape_selector(
    grid: QGridLayout, structure: dict[str, Any], key: str, row: int,
    column: int = 0, options: tuple[str, ...] = CORE_LAYER_VOLUME_SHAPES,
) -> QComboBox:
    combo = QComboBox()
    combo.addItems(list(options))
    combo.setFixedSize(CORE_VOLUME_SHAPE_WIDTH, CORE_VOLUME_FIELD_HEIGHT)
    preserved = _preserved_shape(structure, key)
    combo.setCurrentText(preserved if preserved in options else options[0])
    combo.setToolTip("Coordinate system and object shape for this Core volume.")
    combo.setStyleSheet(_shape_combo_style())
    structure[key] = combo
    grid.addWidget(combo, row, column, 1, 2, Qt.AlignLeft)
    return combo


def _add_labeled_inputs(
    grid: QGridLayout,
    structure: dict[str, Any],
    specs: tuple[tuple[str, str], ...],
    row: int,
    start_col: int,
    default: float,
    minimum: float,
) -> list[QWidget]:
    widgets: list[QWidget] = []
    for offset, (label_text, key) in enumerate(specs):
        label = _value_label(label_text)
        field = CoreVolumeInput(_preserved_float(structure, key, default), minimum)
        field.setToolTip(_tooltip(key))
        structure[key] = field
        grid.addWidget(label, row, start_col + offset * 2)
        grid.addWidget(field, row, start_col + offset * 2 + 1)
        widgets.extend((label, field))
    return widgets


def _add_label(grid: QGridLayout, text: str, row: int, column: int) -> QLabel:
    label = QLabel(text)
    label.setFixedWidth(CORE_VOLUME_ROW_LABEL_WIDTH)
    label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    label.setStyleSheet("font-size: 11px; font-weight: 600; color: #5A5240; border: none; background: transparent;")
    grid.addWidget(label, row, column)
    return label


def _value_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setFixedWidth(CORE_VOLUME_AXIS_LABEL_WIDTH)
    label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    label.setStyleSheet("font-size: 10px; font-weight: 600; color: #334155; border: none; background: transparent;")
    return label


def _sync_shape_fields(shape: str, widgets: list[QWidget]) -> None:
    labels = widgets[0::2]
    fields = widgets[1::2]
    _set_shape_labels(shape, labels)
    _sync_hidden_size_values(shape, fields)
    for index, widget in enumerate([*labels, *fields]):
        widget.setVisible(_shape_field_visible(shape, index % 3))


def _set_shape_labels(shape: str, labels: list[QWidget]) -> None:
    texts = ("Diameter", "Width", "Height")
    if shape == CORE_LAYER_VOLUME_BOX:
        texts = ("Length", "Width", "Height")
    for label, text in zip(labels, texts):
        if hasattr(label, "setText"):
            label.setText(text)


def _sync_hidden_size_values(shape: str, fields: list[QWidget]) -> None:
    if len(fields) < 3 or shape == CORE_LAYER_VOLUME_BOX:
        return
    diameter = _diameter_text(fields[0])
    if shape == CORE_LAYER_VOLUME_CYLINDER and hasattr(fields[1], "setText"):
        fields[1].setText(diameter)
    if shape == CORE_LAYER_VOLUME_SPHERE:
        for field in fields[1:]:
            if hasattr(field, "setText"):
                field.setText(diameter)


def _shape_field_visible(shape: str, index: int) -> bool:
    if shape == CORE_LAYER_VOLUME_SPHERE:
        return index == 0
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        return index != 1
    return True


def _sync_subtract_controls(toggle: QPushButton, labels: list[QLabel], fields: list[QWidget], checked: bool) -> None:
    toggle.setStyleSheet(_subtract_button_style(checked))
    for widget in [*labels, *fields]:
        widget.setVisible(bool(checked))
        widget.setEnabled(bool(checked))


def _center_specs(subtract: bool) -> tuple[tuple[str, str], ...]:
    prefix = "subtract_" if subtract else ""
    return (("X", f"{prefix}{CORE_LAYER_CENTER_X_KEY}"), ("Y", f"{prefix}{CORE_LAYER_CENTER_Y_KEY}"), ("Z", f"{prefix}{CORE_LAYER_CENTER_Z_KEY}"))


def _size_specs(subtract: bool) -> tuple[tuple[str, str], ...]:
    prefix = "subtract_" if subtract else ""
    return (("Length", f"{prefix}{CORE_LAYER_LENGTH_X_KEY}"), ("Width", f"{prefix}{CORE_LAYER_WIDTH_Y_KEY}"), ("Height", f"{prefix}{CORE_LAYER_HEIGHT_KEY}"))


def _main_center_keys() -> tuple[str, str, str]:
    return (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY)


def _main_size_keys() -> tuple[str, str, str]:
    return (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)


def _main_volume_keys() -> tuple[str, ...]:
    return (*_main_center_keys(), *_main_size_keys())


def _subtract_volume_keys() -> tuple[str, ...]:
    return (
        CORE_LAYER_SUBTRACT_CENTER_X_KEY,
        CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
        CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
        CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
        CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
        CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    )


def _preserved_float(structure: dict[str, Any], key: str, default: float) -> float:
    value = structure.get(key, structure.get("_core_geometry_state", {}).get(key))
    return float(value) if isinstance(value, (int, float)) else float(default)


def _preserved_shape(structure: dict[str, Any], key: str) -> str:
    value = structure.get(key, structure.get("_core_geometry_state", {}).get(key, CORE_LAYER_VOLUME_BOX))
    return str(value) if value in CORE_LAYER_VOLUME_SHAPES else CORE_LAYER_VOLUME_BOX


def _diameter_text(field: QWidget) -> str:
    value = _text_to_volume(field.text(), CORE_LAYER_DISTANCE_MIN_MM) if hasattr(field, "text") else 0.0
    return _volume_text(value)


def _tooltip(key: str) -> str:
    prefix = "Subtraction " if key.startswith("subtract_") else ""
    return f"{prefix}{key.replace('_', ' ').title()} in millimeters."


def _center_minimum() -> float:
    return -CORE_LAYER_DISTANCE_MAX_MM


def _text_to_volume(text: str, minimum: float) -> float:
    try:
        return max(float((text or "").strip()), minimum)
    except ValueError:
        return max(0.0, minimum)


def _volume_text(value: float) -> str:
    text = f"{float(value):.3f}"
    return text.rstrip("0").rstrip(".")


def _volume_validator(minimum: float) -> QDoubleValidator:
    validator = QDoubleValidator(minimum, CORE_LAYER_DISTANCE_MAX_MM, 3)
    validator.setLocale(QLocale(QLocale.C))
    return validator


def _volume_field_style() -> str:
    return "QLineEdit { background: #F8F6EE; color: #1E2E4A; border: 1px solid #C8B98A; border-radius: 4px; padding: 0px; }"


def _subtract_button_style(checked: bool) -> str:
    color = "#2F7D6D" if checked else "#6C735B"
    border = "#1F5F52" if checked else "#565D48"
    return f"QPushButton {{ background: {color}; color: white; border: 1px solid {border}; border-radius: 5px; font-weight: 700; padding: 0px; }}"


def _shape_combo_style() -> str:
    return f"QComboBox {{ background: {DROPDOWN_BACKGROUND}; color: #1E2E4A; border: 1px solid #C8B98A; border-radius: 4px; padding-left: 4px; }}"
