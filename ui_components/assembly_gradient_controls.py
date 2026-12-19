"""Gradient controls owned by the Assembly page."""

from __future__ import annotations

from PySide6.QtCore import QLocale
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from services.gradient_spatial_profile_constants import (
    GRADIENT_PROFILE_AXIS_KEY, GRADIENT_PROFILE_ENABLED_KEY, GRADIENT_PROFILE_POINTS_KEY,
)
from ui_components.form_controls import OPTIONAL_NUMERIC_TEXT
from ui_components.gradient_spatial_profile_editor import GradientSpatialProfileEditor, bind_profile_storage


class AssemblyGradientControls(QWidget):
    """Collect the same gradient parameters as the standalone Gradient mode."""

    def build_steps(self, app, owner_mode="Advanced", family=None):
        self.owner_mode = owner_mode
        self.app = app
        self.fields: dict[str, QLineEdit] = {}
        self.axes: dict[str, QCheckBox] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.enabled = QCheckBox("Enable Gradient")
        layout.addWidget(self.enabled)
        self.body = QWidget()
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(5)
        self.system = self._choice(("cartesian", "cylindrical", "spherical"))
        self.mode = self._choice(("density", "cell_pitch"))
        selector = getattr(app, "coordinate_system_selectors", {}).get(owner_mode)
        if selector is not None:
            def active():
                return family is None or app.current_main_tab == family
            selector.systemChanged.connect(lambda value: active() and self.system.setCurrentText(value))
            self.system.currentTextChanged.connect(lambda value: active() and selector.set_current_system(value))
            if family and active():
                self.system.setCurrentText(app.page_builder._coordinate_system_for_mode(owner_mode))
        body.addLayout(self._row(("Coordinates", self.system)))
        body.addLayout(self._row(("Mode", self.mode)))
        yield
        self.cp_density = self._field("30")
        self.cp_row = QWidget()
        self.cp_row.setLayout(self._row(("Relative Density (%)", self.cp_density)))
        body.addWidget(self.cp_row)
        self.helical = QCheckBox("Helical")
        self.turns = self._field("1.0")
        self.soft = QCheckBox("Soft")
        self.softness = self._field("1.1")
        self.axis_rows: dict[str, QWidget] = {}
        header = QHBoxLayout()
        axis_title = QLabel("Axis")
        axis_title.setFixedWidth(72)
        header.addWidget(axis_title)
        self.axis_headers = {}
        for label in ("Start", "Middle", "End"):
            title = QLabel(label)
            title.setFixedWidth(44)
            header.addWidget(title)
            self.axis_headers[label.lower()] = title
        header.addStretch()
        body.addLayout(header)
        for axis in "xyz":
            check = QCheckBox(axis.upper())
            check.setChecked(axis == "z")
            check.setFixedWidth(72)
            self.axes[axis] = check
            start, middle, end = (self._field("80"), self._field(""), self._field("15"))
            middle.setPlaceholderText("Auto")
            middle.setProperty(OPTIONAL_NUMERIC_TEXT, True)
            for suffix, field in (("start", start), ("middle", middle), ("end", end)):
                self.fields[f"{axis}_{suffix}"] = field
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            for widget in (check, start, middle, end):
                line.addWidget(widget)
            line.addStretch()
            body.addWidget(row)
            self.axis_rows[axis] = row
            yield
        body.addLayout(self._row(("Helical", self.helical), ("Turns", self.turns)))
        body.addLayout(self._row(("Soft", self.soft), ("Softness", self.softness)))
        body.addWidget(QLabel("Advanced Gradient Settings"))
        self.profile = GradientSpatialProfileEditor({"x": 5.0, "y": 5.0, "z": 5.0})
        body.addWidget(self.profile)
        layout.addWidget(self.body)
        yield
        self._register_storage()
        self.enabled.toggled.connect(self.body.setVisible)
        self.mode.currentTextChanged.connect(self._sync)
        self.system.currentTextChanged.connect(self._sync)
        self.helical.toggled.connect(self._sync)
        self.soft.toggled.connect(self._sync)
        self.body.hide()
        self._sync()

    @staticmethod
    def _choice(items: tuple[str, ...]) -> QComboBox:
        choice = QComboBox()
        choice.addItems(items)
        choice.setFixedWidth(122)
        return choice

    @staticmethod
    def _field(value: str) -> QLineEdit:
        field = QLineEdit(value)
        field.setFixedWidth(44)
        validator = QDoubleValidator()
        validator.setLocale(QLocale(QLocale.C))
        field.setValidator(validator)
        return field

    @staticmethod
    def _row(*items: tuple[str, QWidget]) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(4)
        for label, widget in items:
            row.addWidget(QLabel(label))
            row.addWidget(widget)
        row.addStretch()
        return row

    def _register_storage(self) -> None:
        controls = {
            "enabled": self.enabled, "system": self.system, "mode": self.mode,
            "cp_density": self.cp_density, "helical": self.helical,
            "turns": self.turns, "soft": self.soft, "softness": self.softness,
            "profile_enabled": self.profile.enabled, "profile_axis": self.profile.axis,
            "profile_data": bind_profile_storage(self.profile),
        }
        controls.update({f"{axis}_enabled": check for axis, check in self.axes.items()})
        controls.update(self.fields)
        self.storage = controls
        if self.owner_mode == "Advanced":
            self.app.inputs.update({f"Advanced_gradient_{key}": widget for key, widget in controls.items()})

    def connect_dimensions(self) -> None:
        for axis, suffix in (("x", "lx"), ("y", "ly"), ("z", "lz")):
            field = self.app.inputs[f"{self.owner_mode}_{suffix}"]
            field.textChanged.connect(lambda value, key=axis: self.profile.set_assembly_axis_length(key, float(value or 0)))
            self.profile.set_assembly_axis_length(axis, float(field.text() or 0))

    def _sync(self, *_args) -> None:
        density = self.mode.currentText() == "density"
        system = self.system.currentText()
        cartesian = system == "cartesian"
        self.cp_row.setVisible(not density)
        self.axis_headers["start"].setText("Start" if density else "Start n")
        self.axis_headers["middle"].setVisible(density)
        self.axis_headers["end"].setText("End" if density else "End n")
        labels = {
            "cartesian": ("X", "Y", "Z"),
            "cylindrical": ("Radial", "Axial", "Angular"),
            "spherical": ("Radial", "Polar", "Azimuth"),
        }
        for axis, label in zip("xyz", labels[system]):
            self.axes[axis].setText(label)
        self.helical.setEnabled(density)
        self.turns.setEnabled(density and self.helical.isChecked())
        self.soft.setEnabled(density and self.helical.isChecked())
        self.softness.setEnabled(density and self.helical.isChecked() and self.soft.isChecked())
        self.profile.set_available(density and cartesian)
        for axis in "xyz":
            self.fields[f"{axis}_middle"].setVisible(density)
        if not cartesian and not density:
            self.mode.setCurrentText("density")

    def values(self) -> dict:
        mode = self.mode.currentText()
        result = {
            "gradient_mode": mode, "gradient_coord_system": self.system.currentText(),
            "gradient_helical_enabled": self.helical.isChecked() and mode == "density",
            "gradient_helical_turns": float(self.turns.text() or 0),
            "gradient_helical_soft": self.soft.isChecked() and mode == "density",
            "gradient_helical_softness": float(self.softness.text() or 0),
            "cp_density": float(self.cp_density.text() or 0),
            GRADIENT_PROFILE_ENABLED_KEY: self.profile.enabled.isChecked() and mode == "density",
            GRADIENT_PROFILE_AXIS_KEY: self.profile.axis.currentData(),
            GRADIENT_PROFILE_POINTS_KEY: self.profile.profile_points(),
        }
        for axis in "xyz":
            result[f"grad_{axis}"] = self.axes[axis].isChecked()
            for suffix in ("start", "end"):
                result[f"{axis}_{suffix}"] = float(self.fields[f"{axis}_{suffix}"].text() or 0)
            middle = self.fields[f"{axis}_middle"].text().strip()
            if middle and mode == "density":
                result[f"{axis}_middle"] = float(middle)
        return result
