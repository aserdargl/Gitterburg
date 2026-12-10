"""Per-region Gradient and Hybrid controls for CAD Region Studio."""

from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui_components.form_controls import with_stepper_unit

from services.region_feature_values import FEATURE_AXES, FEATURE_MODES
from services.structure_item_catalog import structure_items_for_family


class RegionFeatureControls(QWidget):
    """Edit feature settings that are persisted with one region recipe."""

    def __init__(self, recipe, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.mode = self._combo(FEATURE_MODES, recipe.feature_mode, 85)
        layout.addLayout(self._row(("Feature", self.mode)))

        self.gradient_axis = self._combo(FEATURE_AXES, recipe.gradient_axis, 48)
        self.gradient_start = self._spin(recipe.gradient_start, 0.1, 99.9, "%")
        self.gradient_middle = self._spin(recipe.gradient_middle or 30.0, 0.1, 99.9, "%")
        self.middle_enabled = QCheckBox("Middle")
        self.middle_enabled.setChecked(recipe.gradient_middle is not None)
        self.gradient_middle.setEnabled(self.middle_enabled.isChecked())
        self.middle_enabled.toggled.connect(self.gradient_middle.setEnabled)
        self.gradient_end = self._spin(recipe.gradient_end, 0.1, 99.9, "%")
        self.gradient_row = QWidget()
        self.gradient_row.setLayout(self._row(
            ("Axis", self.gradient_axis), ("Start", self.gradient_start),
        ))
        self.gradient_values_row = QWidget()
        self.gradient_values_row.setLayout(self._row(
            ("", self.middle_enabled), ("", self.gradient_middle), ("End", self.gradient_end),
        ))
        layout.addWidget(self.gradient_row)
        layout.addWidget(self.gradient_values_row)

        self.hybrid_family = self._combo(("tpms", "lattice"), recipe.hybrid_family, 75)
        self.hybrid_structure = self._combo((), "", 120)
        self.hybrid_cell = self._spin(recipe.hybrid_cell, 0.01, 500.0, " mm")
        self.hybrid_density = self._spin(recipe.hybrid_density, 0.1, 99.9, "%")
        self.hybrid_axis = self._combo(FEATURE_AXES, recipe.hybrid_axis, 48)
        self.hybrid_width = self._spin(recipe.hybrid_width, 0.001, 0.9, "", 3)
        self.hybrid_row = QWidget()
        self.hybrid_row.setLayout(self._row(
            ("Family 2", self.hybrid_family), ("Structure 2", self.hybrid_structure),
        ))
        self.hybrid_values_row = QWidget()
        self.hybrid_values_row.setLayout(self._row(
            ("Cell 2", self.hybrid_cell), ("Density 2", self.hybrid_density),
        ))
        self.hybrid_merge_row = QWidget()
        self.hybrid_merge_row.setLayout(self._row(
            ("Axis", self.hybrid_axis), ("Blend width", self.hybrid_width),
        ))
        layout.addWidget(self.hybrid_row)
        layout.addWidget(self.hybrid_values_row)
        layout.addWidget(self.hybrid_merge_row)
        self.hybrid_family.currentTextChanged.connect(self._update_structures)
        self.mode.currentTextChanged.connect(self._update_visibility)
        self._update_structures(recipe.hybrid_family, recipe.hybrid_structure)
        self._update_visibility(recipe.feature_mode)

    @staticmethod
    def _row(*items):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for label, widget in items:
            row.addWidget(QLabel(label))
            row.addWidget(with_stepper_unit(widget))
        row.addStretch(1)
        return row

    @staticmethod
    def _combo(items, current, width):
        combo = QComboBox()
        combo.addItems(items)
        combo.setFixedWidth(width)
        combo.setCurrentIndex(max(0, combo.findText(str(current))))
        return combo

    @staticmethod
    def _spin(value, minimum, maximum, suffix, decimals=2):
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setValue(float(value))
        spin.setSuffix(suffix)
        spin.setFixedWidth(75)
        return spin

    def _update_structures(self, family, preferred=None):
        current = preferred or self.hybrid_structure.currentText()
        self.hybrid_structure.clear()
        self.hybrid_structure.addItems(structure_items_for_family(family))
        self.hybrid_structure.setCurrentIndex(max(0, self.hybrid_structure.findText(current)))

    def _update_visibility(self, mode):
        self.gradient_row.setVisible(mode == "Gradient")
        self.gradient_values_row.setVisible(mode == "Gradient")
        self.hybrid_row.setVisible(mode == "Hybrid")
        self.hybrid_values_row.setVisible(mode == "Hybrid")
        self.hybrid_merge_row.setVisible(mode == "Hybrid")

    def set_family(self, family):
        self.mode.setEnabled(family in {"tpms", "lattice"})
        if not self.mode.isEnabled():
            self.mode.setCurrentText("Normal")

    def apply_to(self, recipe):
        recipe.feature_mode = self.mode.currentText()
        recipe.gradient_axis = self.gradient_axis.currentText()
        recipe.gradient_start = self.gradient_start.value()
        recipe.gradient_middle = self.gradient_middle.value() if self.middle_enabled.isChecked() else None
        recipe.gradient_end = self.gradient_end.value()
        recipe.hybrid_family = self.hybrid_family.currentText()
        recipe.hybrid_structure = self.hybrid_structure.currentText()
        recipe.hybrid_cell = self.hybrid_cell.value()
        recipe.hybrid_density = self.hybrid_density.value()
        recipe.hybrid_axis = self.hybrid_axis.currentText()
        recipe.hybrid_width = self.hybrid_width.value()

    def input_widgets(self):
        return [self.mode, self.gradient_axis, self.gradient_start, self.middle_enabled,
                self.gradient_middle, self.gradient_end, self.hybrid_family,
                self.hybrid_structure, self.hybrid_cell, self.hybrid_density,
                self.hybrid_axis, self.hybrid_width]
