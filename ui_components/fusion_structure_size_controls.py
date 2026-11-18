"""Per-structure dimensions for automatic Fusion Z stacking."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from services.model_service_constants import (
    CORE_LAYER_DISTANCE_MIN_MM,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
)
from ui_components.core_layer_volume_controls import CoreVolumeInput
from ui_components.fusion_layout_constants import FUSION_CARD_SPACING, FUSION_SIZE_FIELD_WIDTH

FUSION_SIZE_DEFAULT_MM = 10.0
FUSION_SIZE_INSERT_INDEX = 2
FUSION_SIZE_SPECS = (
    ("Length (X)", CORE_LAYER_LENGTH_X_KEY),
    ("Width (Y)", CORE_LAYER_WIDTH_Y_KEY),
    ("Height (Z)", CORE_LAYER_HEIGHT_KEY),
)


def attach_fusion_structure_size_controls(
    structures: list[dict[str, Any]], purpose: str = "Fusion",
) -> None:
    """Attach independent XYZ size inputs to each physical structure card."""
    for structure in structures:
        layout = structure.get("layout")
        if isinstance(layout, QVBoxLayout):
            layout.insertWidget(FUSION_SIZE_INSERT_INDEX, _make_size_row(structure, purpose))


def fusion_structure_size_widget_keys() -> tuple[str, ...]:
    """Return generation keys owned by the Fusion size controls."""
    return tuple(key for _label, key in FUSION_SIZE_SPECS)


def _make_size_row(structure: dict[str, Any], purpose: str) -> QWidget:
    container = QWidget()
    grid = QGridLayout(container)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(FUSION_CARD_SPACING)
    grid.setVerticalSpacing(FUSION_CARD_SPACING)
    grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    for index, (text, key) in enumerate(FUSION_SIZE_SPECS):
        _add_size_control(grid, structure, index, text, key, purpose)
    return container


def _add_size_control(
    grid: QGridLayout, structure: dict[str, Any], index: int, text: str,
    key: str, purpose: str,
) -> None:
    label = _size_label(text)
    field = CoreVolumeInput(_preserved_value(structure, key), CORE_LAYER_DISTANCE_MIN_MM)
    placement = "against the selected face" if purpose == "Assembly" else "along the selected axis"
    field.setToolTip(f"{text} in millimeters; {purpose} places this part {placement}.")
    field.setFixedWidth(FUSION_SIZE_FIELD_WIDTH)
    structure[key] = field
    grid.addWidget(label, 0, index)
    grid.addWidget(field, 1, index)


def _preserved_value(structure: dict[str, Any], key: str) -> float:
    value = structure.get(key, structure.get("_core_geometry_state", {}).get(key))
    return float(value) if isinstance(value, (int, float)) else FUSION_SIZE_DEFAULT_MM


def _size_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setMinimumWidth(FUSION_SIZE_FIELD_WIDTH)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    label.setStyleSheet("font-size: 10px; font-weight: 600; color: #334155; border: none; background: transparent;")
    return label
