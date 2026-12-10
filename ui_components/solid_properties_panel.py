"""Transactional Properties editor for one solid primitive."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QComboBox, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ui_components.form_controls import with_stepper_unit

from services.solid_primitive_constants import (
    SOLID_BOX, SOLID_MAX_DIMENSION_MM, SOLID_MIN_DIMENSION_MM, SOLID_PLANES,
    SOLID_SURFACE_LABELS, SOLID_SURFACE_PICK_HINT, SOLID_SURFACE_PICK_LABEL,
    SOLID_SURFACE_SELECTED, SOLID_SURFACES,
)
from services.solid_primitive_spec import SolidPrimitiveSpec
from services.solid_surface_reference import (
    SolidSurfaceReference,
    plane_surface_reference,
    solid_with_surface_reference,
)


class _SolidDimensionInput(QDoubleSpinBox):
    """Numeric solid dimension that ignores accidental wheel edits."""

    def wheelEvent(self, event) -> None:
        """Ignore wheel input so scrolling never changes geometry."""
        event.ignore()


class SolidPropertiesPanel(QWidget):
    """Collect Solid settings without mutating the model before Apply."""

    def __init__(self, apply_requested: Callable, cancel_requested: Callable, surface_requested: Callable) -> None:
        super().__init__()
        self.apply_requested = apply_requested
        self.cancel_requested = cancel_requested
        self.surface_requested = surface_requested
        self.controls: dict[str, QWidget] = {}
        self._spec: SolidPrimitiveSpec | None = None
        self._loading = False
        self._build()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)
        layout.addLayout(self._build_form())
        layout.addWidget(self._surface_button())
        layout.addWidget(self._surface_hint())
        layout.addWidget(self._buttons())

    def _build_form(self) -> QFormLayout:
        form = QFormLayout()
        form.setSpacing(6)
        self.kind_label = QLabel()
        form.addRow("Type", self.kind_label)
        for key, label in self._dimension_rows():
            self._add_dimension(form, key, label)
        self._add_surface(form)
        return form

    @staticmethod
    def _dimension_rows() -> tuple[tuple[str, str], ...]:
        return (("length", "Length"), ("width", "Width"), ("height", "Height"), ("radius", "Radius"))

    def _add_dimension(self, form: QFormLayout, key: str, label: str) -> None:
        control = _SolidDimensionInput()
        control.setRange(SOLID_MIN_DIMENSION_MM, SOLID_MAX_DIMENSION_MM)
        control.setDecimals(2)
        control.setSuffix(" mm")
        control.setKeyboardTracking(False)
        form.addRow(label, with_stepper_unit(control))
        self.controls[key] = control

    def _add_surface(self, form: QFormLayout) -> None:
        combo = QComboBox()
        for surface in SOLID_SURFACES:
            combo.addItem(SOLID_SURFACE_LABELS[surface], surface)
        combo.currentIndexChanged.connect(self._surface_changed)
        form.addRow("Reference", combo)
        self.controls["surface"] = combo

    def _surface_button(self) -> QPushButton:
        button = QPushButton(SOLID_SURFACE_PICK_LABEL)
        button.setObjectName("WorkbenchCommand")
        button.clicked.connect(self._request_surface)
        self.controls["surface_button"] = button
        return button

    def _surface_hint(self) -> QLabel:
        label = QLabel(SOLID_SURFACE_PICK_HINT)
        label.setWordWrap(True)
        label.setObjectName("WorkbenchHint")
        self.controls["surface_hint"] = label
        return label

    def _buttons(self) -> QDialogButtonBox:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Apply).setObjectName("PrimaryWorkbenchAction")
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._apply)
        buttons.rejected.connect(self.cancel_requested)
        return buttons

    def load(self, spec: SolidPrimitiveSpec) -> None:
        """Load a creation or edit snapshot without changing its source model."""
        self._loading = True
        self._spec = spec
        self.kind_label.setText(spec.kind.title())
        self._load_dimensions(spec)
        combo = self.controls["surface"]
        combo.setCurrentIndex(max(0, combo.findData(spec.surface)))
        self._set_dimension_visibility(spec.kind)
        self._sync_surface_hint()
        self._loading = False

    def _load_dimensions(self, spec: SolidPrimitiveSpec) -> None:
        for key in ("length", "width", "height", "radius"):
            self.controls[key].setValue(float(getattr(spec, key)))

    def _set_dimension_visibility(self, kind: str) -> None:
        form = self._form_layout()
        for key, shown in self._visible_dimensions(kind).items():
            form.setRowVisible(self.controls[key].parentWidget(), shown)

    def _form_layout(self) -> QFormLayout:
        return self.layout().itemAt(0).layout()

    @staticmethod
    def _visible_dimensions(kind: str) -> dict[str, bool]:
        return {
            "length": kind == SOLID_BOX,
            "width": kind == SOLID_BOX,
            "height": kind != "sphere",
            "radius": kind != SOLID_BOX,
        }

    def _surface_changed(self) -> None:
        if self._loading or self._spec is None:
            return
        surface = self.controls["surface"].currentData()
        if surface in SOLID_PLANES:
            self.set_surface_reference(plane_surface_reference(surface))
            return
        self._spec = self._spec.updated(surface=SOLID_SURFACE_SELECTED)
        self._sync_surface_hint()

    def _request_surface(self) -> None:
        surface = self.controls["surface"].currentData()
        if surface in SOLID_PLANES:
            self.set_surface_reference(plane_surface_reference(surface))
            return
        self.surface_requested()

    def set_surface_reference(self, reference: SolidSurfaceReference) -> None:
        """Store a selected plane or viewport surface in the current draft."""
        if self._spec is None:
            return
        self._spec = solid_with_surface_reference(self._spec, reference)
        self._sync_surface_control(reference.surface)
        self._sync_surface_hint()

    def clear_selected_surface(self) -> None:
        """Release a viewport support surface from the current draft."""
        if self._spec is None or self._spec.surface != SOLID_SURFACE_SELECTED:
            return
        self._spec = self._spec.updated(support_selected=False)
        self._sync_surface_hint()

    def _sync_surface_control(self, surface: str) -> None:
        combo = self.controls["surface"]
        combo.blockSignals(True)
        combo.setCurrentIndex(max(0, combo.findData(surface)))
        combo.blockSignals(False)

    def _sync_surface_hint(self) -> None:
        if self._spec is None or self._spec.surface != SOLID_SURFACE_SELECTED:
            text = "The Solid is centered on the selected construction plane."
        else:
            text = self._selected_surface_hint()
        self.controls["surface_hint"].setText(text)

    def _selected_surface_hint(self) -> str:
        origin = self._spec.support_origin
        if not self._spec.support_selected:
            return SOLID_SURFACE_PICK_HINT
        return f"Selected surface at X {origin[0]:.2f}, Y {origin[1]:.2f}, Z {origin[2]:.2f} mm."

    def _apply(self) -> None:
        if self._spec is None:
            return
        values = {key: self.controls[key].value() for key in ("length", "width", "height", "radius")}
        self.apply_requested(self._spec.updated(**values))
