from __future__ import annotations

from typing import Any

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QGridLayout, QLabel, QLineEdit, QPushButton, QWidget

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
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
)

CORE_VOLUME_FIELD_WIDTH = 46
CORE_VOLUME_FIELD_HEIGHT = 24
CORE_VOLUME_DEFAULT_CENTER = 5.0
CORE_VOLUME_DEFAULT_SIZE = 10.0
CORE_VOLUME_ROW_LABEL_WIDTH = 48
CORE_VOLUME_AXIS_LABEL_WIDTH = 42
CORE_VOLUME_SUBTRACT_BUTTON_WIDTH = 74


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


def attach_core_structure_volume_controls(structure_widgets: list[dict[str, Any]]) -> None:
    """Attach explicit volume controls to every Core Layers structure card."""
    for structure in structure_widgets:
        row = _make_volume_row(structure)
        structure["layout"].insertWidget(2, row)


def core_volume_widget_keys() -> tuple[str, ...]:
    """Return all Core Layers volume widget keys."""
    return (*_main_volume_keys(), CORE_LAYER_SUBTRACT_ENABLED_KEY, *_subtract_volume_keys())


def _make_volume_row(structure: dict[str, Any]) -> QWidget:
    row = QWidget()
    grid = QGridLayout(row)
    grid.setContentsMargins(0, 2, 0, 0)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(3)
    _add_main_volume_controls(grid, structure)
    _add_subtract_volume_controls(grid, structure)
    return row


def _add_main_volume_controls(grid: QGridLayout, structure: dict[str, Any]) -> None:
    _add_label(grid, "Center", 0, 0)
    _add_labeled_inputs(grid, structure, _center_specs(False), 0, 1, CORE_VOLUME_DEFAULT_CENTER, _center_minimum())
    _add_label(grid, "Size", 1, 0)
    _add_labeled_inputs(grid, structure, _size_specs(False), 1, 1, CORE_VOLUME_DEFAULT_SIZE, CORE_LAYER_DISTANCE_MIN_MM)


def _add_subtract_volume_controls(grid: QGridLayout, structure: dict[str, Any]) -> None:
    toggle = QPushButton("Subtract")
    toggle.setCheckable(True)
    toggle.setFixedSize(CORE_VOLUME_SUBTRACT_BUTTON_WIDTH, CORE_VOLUME_FIELD_HEIGHT)
    toggle.setChecked(bool(structure.get(CORE_LAYER_SUBTRACT_ENABLED_KEY, False)))
    toggle.setStyleSheet(_subtract_button_style(toggle.isChecked()))
    structure[CORE_LAYER_SUBTRACT_ENABLED_KEY] = toggle
    grid.addWidget(toggle, 2, 0, 1, 2, Qt.AlignLeft)
    fields = [
        *_add_labeled_inputs(grid, structure, _center_specs(True), 3, 1, 0.0, _center_minimum()),
        *_add_labeled_inputs(grid, structure, _size_specs(True), 4, 1, 0.0, CORE_LAYER_DISTANCE_MIN_MM),
    ]
    labels = [_add_label(grid, "Center", 3, 0), _add_label(grid, "Size", 4, 0)]
    toggle.toggled.connect(lambda checked: _sync_subtract_controls(toggle, labels, fields, checked))
    _sync_subtract_controls(toggle, labels, fields, toggle.isChecked())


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
    value = structure.get(key)
    return float(value) if isinstance(value, (int, float)) else float(default)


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
