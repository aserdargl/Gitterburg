from ui_components.background_task_mixin import BackgroundTaskMixin
from PySide6.QtWidgets import QLabel, QWidget
from tests.qt_heartbeat import measure_operation

import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QVBoxLayout

from services.wall_parameter_solver import FamilyCalibration
from ui_components.density_thickness_pair_constants import DENSITY_THICKNESS_INPUT_SUFFIX
from ui_components.mode_page_core_mixin import ModePageCoreMixin
from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin

import numpy as np


class _App(BackgroundTaskMixin, QWidget):
    current_main_tab = "tpms"
    merge_button_font_size = 11

    def __init__(self) -> None:
        super().__init__()
        self.status = QLabel()
        self._init_background_task_state()
        self.inputs = {}
        self.input_meta = {}

    def _global_line_edit_style(self) -> str:
        return ""

    def _global_dropdown_style(self) -> str:
        return ""


class _Host(ModePageFieldsMixin, ModePageCoreMixin):
    def __init__(self) -> None:
        self.app = _App()


class _ModeStateHost(MainWindowModeStateMixin):
    def __init__(self, inputs: dict) -> None:
        self.inputs = inputs

    def get_val(self, key: str) -> float:
        return float(self.inputs[key].text())


class StandardDensityThicknessPairTest(unittest.TestCase):
    """Regression checks for the shared two-input density/thickness row."""

    def setUp(self) -> None:
        QApplication.instance() or QApplication([])
        self.host = _Host()
        self.page = QWidget()
        layout = QVBoxLayout(self.page)
        self.host._add_density_mode_input(layout, "Normal", "Normal_dens", "Relative Density")
        self.host.add_input(layout, "Normal_cell", "Unit Cell Size", 2, "mm")
        self.host.add_input(layout, "Normal_type", "Structure", "Gyroid", is_dropdown=True, combo_items=["Gyroid"])
        self.host._connect_density_thickness_dependencies("Normal")

    @staticmethod
    def _calibration() -> FamilyCalibration:
        return FamilyCalibration(np.array([10.0, 50.0, 90.0]), np.array([0.1, 0.5, 0.9]))

    def test_row_has_two_inputs_and_no_legacy_mode_button(self) -> None:
        self.assertIn(f"Normal{DENSITY_THICKNESS_INPUT_SUFFIX}", self.host.app.inputs)
        self.assertNotIn("Normal_thickness_control_mode", self.host.app.inputs)

    def test_cell_inputs_align_and_thickness_label_fits(self) -> None:
        """Keep paired fields aligned without clipping the thickness label."""
        self.page.setStyleSheet("QWidget { font-family: 'Segoe UI'; font-size: 11px; }")
        for width in (385, 285):
            self.page.resize(width, 200)
            self.page.show()
            QApplication.processEvents()
            density = self.host.app.inputs["Normal_dens"]
            cell = self.host.app.inputs["Normal_cell"]
            thickness = self.host.app.inputs["Normal_field_thickness"]
            label = self.host.app.input_meta["Normal_field_thickness"]["label"]
            self.assertEqual(density.x(), cell.x())
            self.assertGreaterEqual(label.width(), label.sizeHint().width())
            self.assertGreater(thickness.x(), label.geometry().right())

    @patch("ui_components.mode_page_fields_mixin.build_calibration")
    def test_editing_either_input_updates_the_other(self, calibration) -> None:
        calibration.return_value = self._calibration()
        thickness = self.host.app.inputs[f"Normal{DENSITY_THICKNESS_INPUT_SUFFIX}"]
        self.host.app.inputs["Normal_dens"].setText("50")
        measure_operation(lambda: self.host._recompute_density_thickness_pair("Normal", "density"), lambda: not self.host.app._background_tasks and not self.host.app._background_pending)
        self.assertEqual("1", thickness.text())
        thickness.setText("0.4")
        measure_operation(lambda: self.host._recompute_density_thickness_pair("Normal", "thickness"), lambda: not self.host.app._background_tasks and not self.host.app._background_pending)
        self.assertEqual("20", self.host.app.inputs["Normal_dens"].text())

    @patch("ui_components.mode_page_fields_mixin.build_calibration")
    def test_generation_uses_the_last_edited_input(self, calibration) -> None:
        calibration.return_value = self._calibration()
        thickness = self.host.app.inputs[f"Normal{DENSITY_THICKNESS_INPUT_SUFFIX}"]
        thickness.setText("0.4")
        measure_operation(lambda: self.host._recompute_density_thickness_pair("Normal", "thickness"), lambda: not self.host.app._background_tasks and not self.host.app._background_pending)
        values = _ModeStateHost(self.host.app.inputs)._with_density_thickness_control(
            "Normal", {"density": 20.0}, "Normal_dens",
        )
        self.assertEqual("thickness", values["thickness_control_mode"])
        self.assertEqual(0.4, values["field_thickness"])


if __name__ == "__main__":
    unittest.main()
