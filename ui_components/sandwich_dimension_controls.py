"""Direct panel dimensions with existing input-state persistence."""
from math import isfinite

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget

from services.sandwich_dimensions import AXES, PANEL_DIMENSION_PREFIX
from services.tpms_morph_field import MORPH_MODE
from ui_components.sandwich_layout_constants import SANDWICH_INPUT_WIDTH, SANDWICH_ROW_SPACING, SANDWICH_UNIT_WIDTH

MIN_PANEL_SIZE = 0.01
MAX_PANEL_SIZE = 99999.9
PANEL_DECIMALS = 3


def create_sandwich_dimension_row(builder, mode, toggle):
    """Register a compact XYZ row shared by the desktop inspectors and DoE."""
    controller = SandwichDimensionControls(builder, mode, toggle)
    controllers = getattr(builder.app, "sandwich_dimension_controls", {})
    builder.app.sandwich_dimension_controls = controllers
    controllers[mode] = controller
    return controller.row


def restore_sandwich_dimensions(app, values, allowed_keys=None):
    """Synchronize sample references after signal-blocked state restoration."""
    for controller in getattr(app, "sandwich_dimension_controls", {}).values():
        if allowed_keys is None or any(key.startswith(controller.mode + "_") for key in allowed_keys):
            controller.restore(values)
            if controller.mode == MORPH_MODE:
                migrated = legacy_morph_sandwich_values(values)
                for key, value in migrated.items():
                    app._apply_widget_value(app.inputs[key], value)


def legacy_morph_sandwich_values(values):
    """Map the former separate Morph plates into the shared Sandwich controls."""
    enabled_key = f"{MORPH_MODE}_sandwich_en"
    sides = ("bottom", "top")
    if enabled_key in values or not any(f"morph_plate_{side}" in values for side in sides):
        return {}
    sizes = []
    for side in sides:
        enabled = values.get(f"morph_plate_{side}", False)
        if str(enabled).strip().casefold() in {"true", "1"}:
            try:
                size = float(values.get(f"morph_plate_{side}_thickness", 1.))
            except (ValueError, TypeError):
                size = 1.
            sizes.append(size if isfinite(size) and size > 0 else 1.)
    return {enabled_key: bool(sizes), f"{MORPH_MODE}_sandwich_thk": f"{sum(sizes) / len(sizes):g}" if sizes else "1"}


class SandwichDimensionControls:
    def __init__(self, builder, mode, toggle):
        self.app, self.mode, self.toggle = builder.app, mode, toggle
        self.row = QWidget()
        self.row.setObjectName("SandwichPanelDimensions")
        layout = QHBoxLayout(self.row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SANDWICH_ROW_SPACING)
        unit = QLabel("mm")
        unit.setFixedWidth(SANDWICH_UNIT_WIDTH)
        self.widgets = {}
        self.reference = self._sample_spans()
        for index, axis in enumerate(AXES):
            label = QLabel(axis.upper())
            field = QLineEdit(f"{self.reference[index]:g}")
            validator = QDoubleValidator(MIN_PANEL_SIZE, MAX_PANEL_SIZE, PANEL_DECIMALS)
            validator.setLocale(QLocale(QLocale.C))
            field.setValidator(validator)
            field.setFixedWidth(SANDWICH_INPUT_WIDTH)
            field.setToolTip("Panel size, centered on the sample. The selected plate axis uses Panel Thickness.")
            field.setAccessibleName(f"Panel {axis.upper()} (mm)")
            label.setBuddy(field)
            key = self._key(axis)
            self.app.inputs[key] = field
            self.app.input_meta[key] = {"label": label, "unit": unit, "base_text": axis.upper(), "row": self.row}
            self.widgets[axis] = field
            layout.addWidget(label)
            layout.addWidget(field)
        layout.addWidget(unit)
        layout.addStretch()
        toggle.toggled.connect(self.sync)
        for suffix in ("lx", "ly", "lz"):
            widget = self.app.inputs.get(f"{mode}_{suffix}")
            signal = getattr(widget, "textChanged", None) or getattr(widget, "currentTextChanged", None)
            if signal is not None:
                signal.connect(self.sync)
        self.sync()

    def _key(self, axis):
        return f"{self.mode}_{PANEL_DIMENSION_PREFIX}{axis}"

    def _sample_spans(self):
        lengths = []
        for axis in AXES:
            field = self.app.inputs.get(f"{self.mode}_l{axis}")
            text = field.text() if field is not None else "1"
            try:
                value = float(text)
            except ValueError:
                return getattr(self, "reference", (1.0, 1.0, 1.0))
            if not isfinite(value) or value <= 0:
                return getattr(self, "reference", (1.0, 1.0, 1.0))
            lengths.append(value)
        return tuple(lengths)

    def sync(self, *_args):
        spans = self._sample_spans()
        for index, axis in enumerate(AXES):
            if spans[index] != self.reference[index]:
                self.widgets[axis].setText(f"{spans[index]:g}")
        self.reference = spans
        self.row.setEnabled(self.toggle.isChecked())

    def restore(self, values):
        self.reference = self._sample_spans()
        for index, axis in enumerate(AXES):
            self.widgets[axis].setText(str(values.get(self._key(axis), f"{self.reference[index]:g}")))
        self.sync()
