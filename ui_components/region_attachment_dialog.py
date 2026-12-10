"""Compact Region Studio dialog for axis-aligned additions."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QLocale
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QLabel, QVBoxLayout,
)

from ui_components.form_controls import with_stepper_unit

from services.region_attachment_constants import (
    ATTACHMENT_DIRECTION_LABELS,
    ATTACHMENT_DIRECTIONS,
    ATTACHMENT_GAP,
    ATTACHMENT_OVERLAP,
    ATTACHMENT_TOUCH,
)
from services.region_attachment_request import RegionAttachmentRequest
from ui_components.region_attachment_dialog_constants import (
    ATTACHMENT_DIALOG_MARGIN,
    ATTACHMENT_DIALOG_MINIMUM_WIDTH,
    ATTACHMENT_DIALOG_SPACING,
    ATTACHMENT_DIMENSION_DECIMALS,
    ATTACHMENT_DIMENSION_MAXIMUM_MM,
    ATTACHMENT_DIMENSION_MINIMUM_MM,
    ATTACHMENT_FORM_HORIZONTAL_SPACING,
    ATTACHMENT_FORM_VERTICAL_SPACING,
)


@dataclass(frozen=True)
class RegionAttachmentDialogHandle:
    dialog: QDialog
    direction: QComboBox
    placement: QComboBox
    dimensions: tuple[QDoubleSpinBox, QDoubleSpinBox, QDoubleSpinBox]
    distance: QDoubleSpinBox


def create_region_attachment_dialog(parent, lengths) -> RegionAttachmentDialogHandle:
    """Build the Add Region dialog and return its controls."""
    dialog = _dialog_shell(parent)
    direction = _direction_combo()
    placement = _placement_combo()
    dimensions = tuple(_dimension_spin(value) for value in lengths)
    distance = _dimension_spin(0.0)
    _populate_dialog(dialog, direction, placement, dimensions, distance)
    _bind_placement_distance(placement, distance)
    return RegionAttachmentDialogHandle(dialog, direction, placement, dimensions, distance)


def attachment_request(handle: RegionAttachmentDialogHandle) -> RegionAttachmentRequest:
    """Collect a validated service request from the dialog controls."""
    return RegionAttachmentRequest(
        str(handle.direction.currentData()), str(handle.placement.currentData()),
        tuple(float(widget.value()) for widget in handle.dimensions),
        float(handle.distance.value()),
    )


def _dialog_shell(parent) -> QDialog:
    dialog = QDialog(parent)
    dialog.setWindowTitle("Add Region")
    dialog.setModal(True)
    dialog.setMinimumWidth(ATTACHMENT_DIALOG_MINIMUM_WIDTH)
    return dialog


def _direction_combo() -> QComboBox:
    combo = QComboBox()
    for direction in ATTACHMENT_DIRECTIONS:
        combo.addItem(ATTACHMENT_DIRECTION_LABELS[direction], direction)
    combo.setToolTip("Global axis direction used to place the new region.")
    return combo


def _placement_combo() -> QComboBox:
    combo = QComboBox()
    combo.addItem("Touch", ATTACHMENT_TOUCH)
    combo.addItem("Gap", ATTACHMENT_GAP)
    combo.addItem("Overlap", ATTACHMENT_OVERLAP)
    combo.setToolTip("Touch joins faces; Gap separates; Overlap creates penetration.")
    return combo


def _dimension_spin(value: float) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setLocale(QLocale(QLocale.C))
    spin.setRange(ATTACHMENT_DIMENSION_MINIMUM_MM, ATTACHMENT_DIMENSION_MAXIMUM_MM)
    spin.setDecimals(ATTACHMENT_DIMENSION_DECIMALS)
    spin.setValue(max(float(value), ATTACHMENT_DIMENSION_MINIMUM_MM))
    spin.setSuffix(" mm")
    return spin


def _populate_dialog(dialog, direction, placement, dimensions, distance) -> None:
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(*(ATTACHMENT_DIALOG_MARGIN,) * 4)
    layout.setSpacing(ATTACHMENT_DIALOG_SPACING)
    layout.addWidget(_hint_label())
    layout.addLayout(_form(direction, placement, dimensions, distance))
    layout.addWidget(_buttons(dialog))


def _hint_label() -> QLabel:
    label = QLabel("Add an axis-aligned region beside the selected CAD region.")
    label.setProperty("role", "subtle")
    label.setWordWrap(True)
    return label


def _form(direction, placement, dimensions, distance) -> QFormLayout:
    form = QFormLayout()
    form.setHorizontalSpacing(ATTACHMENT_FORM_HORIZONTAL_SPACING)
    form.setVerticalSpacing(ATTACHMENT_FORM_VERTICAL_SPACING)
    form.addRow("Direction", direction)
    form.addRow("Placement", placement)
    for label, widget in zip(("Length X", "Width Y", "Height Z"), dimensions, strict=True):
        form.addRow(label, with_stepper_unit(widget))
    form.addRow("Distance", with_stepper_unit(distance))
    return form


def _buttons(dialog) -> QDialogButtonBox:
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


def _bind_placement_distance(placement: QComboBox, distance: QDoubleSpinBox) -> None:
    placement.currentIndexChanged.connect(
        lambda _index: distance.setEnabled(placement.currentData() != ATTACHMENT_TOUCH)
    )
    distance.setEnabled(placement.currentData() != ATTACHMENT_TOUCH)
