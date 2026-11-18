from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QLocale, Qt, pyqtSignal as Signal
from PyQt6.QtGui import QDoubleValidator
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from services.model_service_constants import (
    CORE_LAYER_BOUNDARY_TOOLTIP,
    CORE_LAYER_DEFAULT_SPAN_MM,
    CORE_LAYER_DISTANCE_MAX_MM,
    CORE_LAYER_DISTANCE_MIN_MM,
    CORE_LAYER_HEIGHT_TOOLTIP,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
)


CORE_RANGE_START = 0.0
CORE_RANGE_END = CORE_LAYER_DEFAULT_SPAN_MM
CORE_RANGE_DECIMALS = 3
CORE_RANGE_FIELD_WIDTH = 58
CORE_RANGE_INSERT_INDEX = 2


class CoreBoundaryInput(QLineEdit):
    """Line-edit boundary control that stores physical millimeter values."""

    valueChanged = Signal(float)

    def __init__(
        self,
        value: float,
        minimum: float = CORE_RANGE_START,
        maximum: float = CORE_RANGE_END,
        read_only: bool = False,
    ) -> None:
        super().__init__()
        self._minimum = float(minimum)
        self._maximum = float(maximum)
        self._configure_boundary_input(read_only)
        self.setValue(value)
        self.textChanged.connect(self._emit_value_changed)

    def value(self) -> float:
        """Return the physical boundary value in millimeters."""
        return _text_to_distance(self.text(), self._minimum, self._maximum)

    def setValue(self, value: float) -> None:
        """Set the physical boundary value displayed in millimeters."""
        self.setText(_range_text(_clamped_boundary(value, self._minimum, self._maximum)))

    def minimumBoundary(self) -> float:
        """Return the minimum physical boundary."""
        return self._minimum

    def maximumBoundary(self) -> float:
        """Return the maximum physical boundary."""
        return self._maximum

    def _configure_boundary_input(self, read_only: bool) -> None:
        self.setReadOnly(read_only)
        self.setFixedSize(CORE_RANGE_FIELD_WIDTH, 25)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setValidator(_boundary_validator(self._minimum, self._maximum))
        self.setToolTip(CORE_LAYER_BOUNDARY_TOOLTIP)
        self.setStyleSheet(_range_field_style())

    def _emit_value_changed(self, _text: str) -> None:
        if self.hasAcceptableInput() or self.text().strip():
            self.valueChanged.emit(self.value())


def core_structure_range_bounds(boundaries: list[float], structure_count: int) -> list[tuple[float, float]]:
    """Return physical from/to ranges for each core-layer structure."""
    endpoints = _range_endpoints(boundaries, structure_count)
    return [(float(endpoints[index]), float(endpoints[index + 1])) for index in range(max(structure_count, 0))]


def attach_core_structure_range_controls(
    structure_widgets: list[dict[str, Any]],
    merge_widgets: list[dict[str, Any]],
    include_height_input: bool = True,
) -> None:
    """Attach visible from/to controls to core-layer structure cards."""
    ranges = core_structure_range_bounds(_boundary_values(merge_widgets), len(structure_widgets))
    for index, structure in enumerate(structure_widgets):
        start_control = _boundary_control(merge_widgets, index - 1)
        end_control = _boundary_control(merge_widgets, index)
        _attach_structure_range_row(
            structure,
            _preserved_range(structure, ranges[index]),
            start_control,
            end_control,
            include_height_input,
        )


def _attach_structure_range_row(
    structure: dict[str, Any],
    range_values: tuple[float, float],
    start_control: CoreBoundaryInput | None,
    end_control: CoreBoundaryInput | None,
    include_height_input: bool,
) -> None:
    height_value = _preserved_float(structure, CORE_LAYER_HEIGHT_Z_KEY, range_values[1])
    row_widget, start_field, end_widget, height_field = _make_structure_range_row(
        range_values,
        height_value,
        start_control,
        end_control,
        include_height_input,
    )
    structure["range_from"] = start_field
    structure["range_to"] = end_widget
    if height_field is not None:
        structure[CORE_LAYER_HEIGHT_Z_KEY] = height_field
    structure["range_row"] = row_widget
    _insert_range_row(structure, row_widget)


def _make_structure_range_row(
    range_values: tuple[float, float],
    height_value: float,
    start_control: CoreBoundaryInput | None,
    end_control: CoreBoundaryInput | None,
    include_height_input: bool,
) -> tuple[QWidget, CoreBoundaryInput, CoreBoundaryInput, CoreBoundaryInput | None]:
    row_widget = QWidget()
    row = QHBoxLayout(row_widget)
    row.setContentsMargins(0, 2, 0, 0)
    row.setSpacing(1)
    start_field = _prepared_start_widget(start_control, range_values[0])
    end_widget = _prepared_end_widget(end_control, range_values[1])
    height_field = _make_height_field(height_value) if include_height_input else None
    _add_range_widgets(row, start_field, end_widget, height_field)
    return row_widget, start_field, end_widget, height_field


def _add_range_widgets(
    row: QHBoxLayout,
    start_field: CoreBoundaryInput,
    end_widget: CoreBoundaryInput,
    height_field: CoreBoundaryInput | None,
) -> None:
    row.addWidget(_range_label("From"))
    row.addWidget(start_field)
    row.addWidget(_range_label("To"))
    row.addWidget(end_widget)
    if height_field is not None:
        row.addWidget(_range_label("Z"))
        row.addWidget(height_field)
    row.addStretch()


def _prepared_start_widget(control: CoreBoundaryInput | None, fallback: float) -> CoreBoundaryInput:
    if control is None:
        return _make_range_field(fallback, read_only=False)
    field = _make_range_field(control.value(), read_only=True)
    _bind_start_control(control, field)
    return field


def _prepared_end_widget(control: CoreBoundaryInput | None, fallback: float) -> CoreBoundaryInput:
    if control is None:
        return _make_range_field(fallback, read_only=False)
    control.setToolTip(CORE_LAYER_BOUNDARY_TOOLTIP)
    return control


def _range_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    label.setStyleSheet("font-size: 11px; font-weight: 600; color: #5A5240; border: none; background: transparent;")
    return label


def _make_range_field(value: float, read_only: bool) -> CoreBoundaryInput:
    return CoreBoundaryInput(value, CORE_LAYER_DISTANCE_MIN_MM, CORE_LAYER_DISTANCE_MAX_MM, read_only=read_only)


def _make_height_field(fallback: float) -> CoreBoundaryInput:
    field = _make_range_field(fallback, read_only=False)
    field.setToolTip(CORE_LAYER_HEIGHT_TOOLTIP)
    return field


def _set_range_field_value(field: CoreBoundaryInput, value: float) -> None:
    field.blockSignals(True)
    field.setValue(value)
    field.blockSignals(False)


def _bind_start_control(control: CoreBoundaryInput | None, field: CoreBoundaryInput) -> None:
    if control is not None:
        control.valueChanged.connect(lambda value, target=field: _set_range_field_value(target, value))


def _insert_range_row(structure: dict[str, Any], row_widget: QWidget) -> None:
    layout = structure.get("layout")
    if isinstance(layout, QVBoxLayout):
        layout.insertWidget(min(CORE_RANGE_INSERT_INDEX, layout.count()), row_widget)


def _boundary_values(merge_widgets: list[dict[str, Any]]) -> list[float]:
    return [float(control.value()) for control in (_boundary_control(merge_widgets, index) for index in range(len(merge_widgets))) if control is not None]


def _boundary_control(merge_widgets: list[dict[str, Any]], index: int) -> CoreBoundaryInput | None:
    if index < 0 or index >= len(merge_widgets):
        return None
    control = merge_widgets[index].get("boundary_position")
    return control if isinstance(control, CoreBoundaryInput) else None


def _preserved_range(structure: dict[str, Any], fallback: tuple[float, float]) -> tuple[float, float]:
    return (
        _preserved_float(structure, CORE_LAYER_RANGE_FROM_KEY, fallback[0]),
        _preserved_float(structure, CORE_LAYER_RANGE_TO_KEY, fallback[1]),
    )


def _preserved_float(structure: dict[str, Any], key: str, fallback: float) -> float:
    value = structure.get(key, structure.get("_core_geometry_state", {}).get(key))
    return float(value) if isinstance(value, (int, float)) else float(fallback)


def _range_endpoints(boundaries: list[float], structure_count: int) -> list[float]:
    count = max(structure_count, 0)
    endpoints = [CORE_RANGE_START, *boundaries[: max(count - 1, 0)]]
    return [*endpoints, _final_endpoint(endpoints)]


def _final_endpoint(endpoints: list[float]) -> float:
    last = float(endpoints[-1]) if endpoints else CORE_RANGE_START
    previous = float(endpoints[-2]) if len(endpoints) > 1 else CORE_RANGE_START
    step = max(last - previous, CORE_LAYER_DEFAULT_SPAN_MM)
    return last + step


def _range_text(value: float) -> str:
    text = f"{float(value):.{CORE_RANGE_DECIMALS}f}"
    return text.rstrip("0").rstrip(".")


def _text_to_distance(text: str, minimum: float, maximum: float) -> float:
    try:
        value = float((text or "").strip())
    except ValueError:
        value = minimum
    return _clamped_boundary(value, minimum, maximum)


def _clamped_boundary(value: float, minimum: float, maximum: float) -> float:
    return max(float(minimum), min(float(maximum), float(value)))


def _boundary_validator(minimum: float, maximum: float) -> QDoubleValidator:
    validator = QDoubleValidator(minimum, maximum, CORE_RANGE_DECIMALS)
    validator.setLocale(QLocale(QLocale.Language.C))
    return validator


def _range_field_style() -> str:
    return (
        "QLineEdit { background: #F8F6EE; color: #1E2E4A; border: 1px solid #C8B98A; "
        "border-radius: 4px; padding: 0px; }"
    )
