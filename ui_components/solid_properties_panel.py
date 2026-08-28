"""Editable properties surface for one selected solid primitive."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QSizePolicy, QWidget

from services.solid_primitive_constants import (
    SOLID_BOX,
    SOLID_MAX_DIMENSION_MM,
    SOLID_MIN_DIMENSION_MM,
    SOLID_Z_CENTERED,
    SOLID_Z_NEGATIVE,
    SOLID_Z_POSITIVE,
)
from services.solid_primitive_spec import SolidPrimitiveSpec

Z_OPTIONS = (("0 to +Z", SOLID_Z_POSITIVE), ("0 to -Z", SOLID_Z_NEGATIVE), ("Centered", SOLID_Z_CENTERED))


class _SolidDimensionInput(QDoubleSpinBox):
    """Numeric solid dimension that ignores accidental wheel edits."""

    def wheelEvent(self, event) -> None:
        """Ignore wheel input so scrolling never changes geometry."""
        event.ignore()


class SolidPropertiesPanel(QWidget):
    """Edit dimensions and Z placement for the selected primitive."""

    def __init__(self, changed: Callable[[dict[str, object]], None]) -> None:
        super().__init__()
        self.changed = changed
        self.controls: dict[str, QWidget] = {}
        self._loading = False
        self._build()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def _build(self) -> None:
        layout = QFormLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)
        self.kind_label = QLabel()
        layout.addRow("Type", self.kind_label)
        for key, label in (("length", "Length (X)"), ("width", "Width (Y)"), ("height", "Height (Z)"), ("radius", "Radius")):
            self._add_dimension(layout, key, label)
        self._add_z_mode(layout)

    def _add_dimension(self, layout: QFormLayout, key: str, label: str) -> None:
        control = _SolidDimensionInput()
        control.setRange(SOLID_MIN_DIMENSION_MM, SOLID_MAX_DIMENSION_MM)
        control.setDecimals(2)
        control.setSuffix(" mm")
        control.setKeyboardTracking(False)
        control.valueChanged.connect(lambda value, name=key: self._emit(name, value))
        layout.addRow(label, control)
        self.controls[key] = control

    def _add_z_mode(self, layout: QFormLayout) -> None:
        combo = QComboBox()
        for label, value in Z_OPTIONS:
            combo.addItem(label, value)
        combo.currentIndexChanged.connect(lambda _index: self._emit("z_mode", combo.currentData()))
        layout.addRow("Z Start", combo)
        self.controls["z_mode"] = combo

    def load(self, spec: SolidPrimitiveSpec) -> None:
        """Display one primitive without emitting edit callbacks."""
        self._loading = True
        self.kind_label.setText(spec.kind.title())
        for key in ("length", "width", "height", "radius"):
            self.controls[key].setValue(float(getattr(spec, key)))
        combo = self.controls["z_mode"]
        combo.setCurrentIndex(max(0, combo.findData(spec.z_mode)))
        self._set_dimension_visibility(spec.kind)
        self._loading = False

    def _set_dimension_visibility(self, kind: str) -> None:
        visible = {"length": kind == SOLID_BOX, "width": kind == SOLID_BOX, "height": kind != "sphere", "radius": kind != SOLID_BOX}
        layout = self.layout()
        for key, shown in visible.items():
            layout.labelForField(self.controls[key]).setVisible(shown)
            self.controls[key].setVisible(shown)

    def _emit(self, key: str, value: object) -> None:
        if not self._loading:
            self.changed({key: value})
