from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox

from services.wall_parameter_solver import FamilyCalibration
from ui_components.region_studio_controls_mixin import RegionStudioControlsMixin
from ui_components.region_studio_visual_sync_mixin import RegionStudioVisualSyncMixin


class RegionStudioDensityThicknessTest(unittest.TestCase):
    def setUp(self) -> None:
        QApplication.instance() or QApplication([])
        self.host = RegionStudioControlsMixin()
        recipe = SimpleNamespace(density=30.0, field_thickness=0.3)
        pair = self.host._region_studio_density_thickness_control(recipe)
        self.pair = pair
        family = QComboBox()
        family.addItem("TPMS", "tpms")
        structure = QComboBox()
        structure.addItem("Gyroid")
        cell = QDoubleSpinBox()
        cell.setValue(2.0)
        self.control = {
            "family": family, "structure": structure, "cell": cell,
            "density": pair["density"]["input"],
            "field_thickness": pair["thickness"]["input"],
            "density_source": pair["source"],
        }
        self.calibration = FamilyCalibration(
            np.array([10.0, 50.0, 90.0]), np.array([0.1, 0.5, 0.9]),
        )

    @patch("ui_components.region_studio_controls_mixin.build_calibration")
    def test_density_and_thickness_update_each_other(self, build) -> None:
        build.return_value = self.calibration
        self.control["density"].setValue(50.0)
        self.host._region_studio_recompute_density_thickness(self.control, "density")
        self.assertEqual(1.0, self.control["field_thickness"].value())
        self.control["field_thickness"].setValue(0.4)
        self.host._region_studio_recompute_density_thickness(self.control, "thickness")
        self.assertEqual(20.0, self.control["density"].value())
        self.assertEqual("thickness", RegionStudioVisualSyncMixin._region_studio_control_thickness_mode(self.control))
        self.assertEqual(0.4, RegionStudioVisualSyncMixin._region_studio_control_field_thickness(self.control))

    def test_both_inputs_and_ranges_fit_the_shared_column(self) -> None:
        self.pair["box"].show()
        QApplication.processEvents()
        self.assertEqual(82, self.pair["box"].width())
        self.assertEqual(
            self.pair["density"]["input"].width(), self.pair["thickness"]["input"].width()
        )
        for key in ("density", "thickness"):
            field = self.pair[key]
            self.assertEqual(18, field["range_label"].height())
            # The stepper and its separate unit label fit inside the column.
            unit_row = field["input"].parentWidget()
            self.assertIs(field["box"], unit_row.parentWidget())
            self.assertTrue(unit_row.unit_label.text())
            self.assertGreaterEqual(unit_row.x(), field["label"].x())
            self.assertLessEqual(unit_row.geometry().right(), field["label"].geometry().right())
            self.assertLessEqual(
                unit_row.unit_label.geometry().right(), unit_row.width() - 1
            )

    @patch("ui_components.region_studio_controls_mixin.build_calibration")
    def test_cell_change_recomputes_last_edited_value(self, build) -> None:
        build.return_value = self.calibration
        self.control["density"].setValue(50.0)
        self.host._region_studio_recompute_density_thickness(self.control, "density")
        self.control["cell"].setValue(3.0)
        self.host._region_studio_recompute_density_thickness(self.control)
        self.assertEqual(1.5, self.control["field_thickness"].value())

    @patch("ui_components.region_studio_controls_mixin.build_calibration")
    def test_porous_family_keeps_density_and_disables_conversion(self, build) -> None:
        self.control["family"].addItem("Porous", "porous")
        self.control["family"].setCurrentIndex(1)
        self.host._region_studio_recompute_density_thickness(self.control, "thickness")
        self.assertFalse(self.control["field_thickness"].isEnabled())
        self.assertEqual("density", self.control["density_source"])
        build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
