"""Direct panel dimensions with existing input-state persistence."""
from math import isfinite

from PyQt6.QtCore import QLocale, Qt
from PyQt6.QtGui import QDoubleValidator
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget

from services.sandwich_dimensions import AXES, PANEL_DIMENSION_PREFIX
from ui_components.sandwich_layout_constants import (
    SANDWICH_FIRST_LABEL_WIDTH, SANDWICH_ROW_SPACING,
    SANDWICH_THICKNESS_INPUT_OFFSET, SANDWICH_UNIT_WIDTH,
)

MIN_PANEL_SIZE = 0.01
MAX_PANEL_SIZE = 99999.9
PANEL_DECIMALS = 3


def create_sandwich_dimension_row(builder, mode, toggle):
    """Register XYZ fields; show the two axes perpendicular to the panels."""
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


class SandwichDimensionControls:
    def __init__(self, builder, mode, toggle):
        self.app, self.mode, self.toggle = builder.app, mode, toggle
        self.row = QWidget()
        layout = QHBoxLayout(self.row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SANDWICH_ROW_SPACING)
        self.second_label_width = (
            SANDWICH_THICKNESS_INPUT_OFFSET - SANDWICH_FIRST_LABEL_WIDTH
            - builder._numeric_input_width_px() - SANDWICH_UNIT_WIDTH
            - 4 * SANDWICH_ROW_SPACING
        )
        self.widgets = {}
        self.reference = self._sample_spans()
        for index, axis in enumerate(AXES):
            label, unit = QLabel(axis.upper()), QLabel("mm")
            unit.setFixedWidth(SANDWICH_UNIT_WIDTH)
            field = QLineEdit(f"{self.reference[index]:g}")
            validator = QDoubleValidator(MIN_PANEL_SIZE, MAX_PANEL_SIZE, PANEL_DECIMALS)
            validator.setLocale(QLocale(QLocale.Language.C))
            field.setValidator(validator)
            field.setFixedWidth(builder._numeric_input_width_px())
            field.setToolTip("Panel size, centered on the sample.")
            key = self._key(axis)
            self.app.inputs[key] = field
            self.app.input_meta[key] = {"label": label, "unit": unit, "base_text": axis.upper(), "row": self.row}
            self.widgets[axis] = (label, field, unit)
            for widget in self.widgets[axis]:
                layout.addWidget(widget)
            button = self.app.inputs[f"{mode}_sandwich_axis_{axis}"]
            button.toggled.connect(self.sync)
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

    def _axis(self):
        return next((axis for axis in AXES if self.app.inputs[f"{self.mode}_sandwich_axis_{axis}"].isChecked()), "z")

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
        lateral = [axis for axis in AXES if axis != self._axis()]
        for index, axis in enumerate(AXES):
            label, field, unit = self.widgets[axis]
            is_first = axis == lateral[0]
            text = f"Panel {axis.upper()}" if is_first else axis.upper()
            label.setText(text)
            label.setFixedWidth(SANDWICH_FIRST_LABEL_WIDTH if is_first else self.second_label_width)
            label.setAlignment((Qt.AlignmentFlag.AlignLeft if is_first else Qt.AlignmentFlag.AlignHCenter) | Qt.AlignmentFlag.AlignVCenter)
            self.app.input_meta[self._key(axis)]["base_text"] = text
            if spans[index] != self.reference[index]:
                field.setText(f"{spans[index]:g}")
            for widget in (label, field, unit):
                widget.setVisible(axis != self._axis())
                widget.setEnabled(self.toggle.isChecked())
        self.reference = spans

    def restore(self, values):
        self.reference = self._sample_spans()
        for index, axis in enumerate(AXES):
            self.widgets[axis][1].setText(str(values.get(self._key(axis), f"{self.reference[index]:g}")))
        self.sync()
