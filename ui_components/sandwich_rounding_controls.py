"""Shared compact sandwich rounding input."""
from ui_components.sandwich_layout_constants import SANDWICH_INPUT_WIDTH

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget
from ui_components.sandwich_layout_constants import SANDWICH_FIRST_LABEL_WIDTH, SANDWICH_ROW_SPACING

from services.sandwich_rounding_constants import (
    DEFAULT_SANDWICH_ROUNDING_MM, MAX_SANDWICH_ROUNDING_MM,
    ROUNDING_DECIMALS, ROUNDING_LABEL, ROUNDING_TOOLTIP, SANDWICH_ROUNDING_SUFFIX,
)


def create_sandwich_rounding_row(builder, mode: str, toggle) -> QWidget:
    """Create and register a rounding radius field enabled with Sandwich."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SANDWICH_ROW_SPACING)
    field = _radius_field(builder)
    label, unit = QLabel(ROUNDING_LABEL), QLabel("mm")
    label.setMinimumWidth(SANDWICH_FIRST_LABEL_WIDTH)
    _register_radius_field(builder, mode, row, field, label, unit)
    for widget in (label, field, unit):
        layout.addWidget(widget)
        widget.setEnabled(toggle.isChecked())
        toggle.toggled.connect(widget.setEnabled)
    layout.addStretch()
    return row


def _radius_field(builder) -> QLineEdit:
    field = QLineEdit(str(DEFAULT_SANDWICH_ROUNDING_MM))
    validator = QDoubleValidator(DEFAULT_SANDWICH_ROUNDING_MM, MAX_SANDWICH_ROUNDING_MM, ROUNDING_DECIMALS)
    validator.setLocale(QLocale(QLocale.C))
    field.setValidator(validator)
    field.setAlignment(Qt.AlignLeft)
    field.setFixedWidth(SANDWICH_INPUT_WIDTH)
    field.setToolTip(ROUNDING_TOOLTIP)
    return field


def _register_radius_field(builder, mode, row, field, label, unit) -> None:
    key = f"{mode}_{SANDWICH_ROUNDING_SUFFIX}"
    builder.app.inputs[key] = field
    builder.app.input_meta[key] = {"label": label, "unit": unit, "base_text": ROUNDING_LABEL, "row": row}
