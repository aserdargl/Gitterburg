from ui_components.background_task_mixin import BackgroundTaskMixin
from PySide6.QtWidgets import QLabel, QWidget
from tests.qt_heartbeat import measure_operation

import unittest

from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton

from services.model_service_constants import (
    WALL_LAYERS_COUNT_SUFFIX,
    WALL_LAYERS_LOCK_CELL_SUFFIX,
    WALL_LAYERS_LOCK_COUNT_SUFFIX,
    WALL_LAYERS_LOCK_DENSITY_SUFFIX,
    WALL_LAYERS_LOCK_THICKNESS_SUFFIX,
    WALL_LAYERS_MODE,
    WALL_LAYERS_THICKNESS_SUFFIX,
)
from services.wall_parameter_solver import DENSITY, THICKNESS
from ui_components.mode_page_fields_mixin import ModePageFieldsMixin


class _StubApp(BackgroundTaskMixin, QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.status = QLabel()
        self._init_background_task_state()
        self.inputs = {}
        self.input_meta = {}
        self.current_main_tab = "tpms"


class _Host(ModePageFieldsMixin):
    def __init__(self) -> None:
        self.app = _StubApp()


class WallParamCouplingUITest(unittest.TestCase):
    """End-to-end check of the reactive Wall Layers parameter wiring."""

    def setUp(self) -> None:
        QApplication.instance() or QApplication([])
        self.host = _Host()
        inputs = self.host.app.inputs
        inputs["Wall Layers_dens"] = QLineEdit("30")
        inputs[f"{WALL_LAYERS_MODE}{WALL_LAYERS_THICKNESS_SUFFIX}"] = QLineEdit("1.0")
        inputs["Wall Layers_cell"] = QLineEdit("4")
        inputs[f"{WALL_LAYERS_MODE}{WALL_LAYERS_COUNT_SUFFIX}"] = QLineEdit("2")
        combo = QComboBox()
        combo.addItem("Gyroid")
        inputs["Wall Layers_type"] = combo
        for suffix in (
            WALL_LAYERS_LOCK_DENSITY_SUFFIX,
            WALL_LAYERS_LOCK_THICKNESS_SUFFIX,
            WALL_LAYERS_LOCK_CELL_SUFFIX,
            WALL_LAYERS_LOCK_COUNT_SUFFIX,
        ):
            lock = QPushButton()
            lock.setCheckable(True)
            inputs[f"{WALL_LAYERS_MODE}{suffix}"] = lock
        self.host._connect_wall_param_coupling()

    def _lock(self, suffix: str) -> None:
        self.host.app.inputs[f"{WALL_LAYERS_MODE}{suffix}"].setChecked(True)

    def test_editing_density_updates_thickness(self) -> None:
        inputs = self.host.app.inputs
        inputs["Wall Layers_dens"].setText("60")
        measure_operation(lambda: self.host._recompute_wall_params(DENSITY), lambda: not self.host.app._background_tasks and not self.host.app._background_pending)
        thickness = float(inputs[f"{WALL_LAYERS_MODE}{WALL_LAYERS_THICKNESS_SUFFIX}"].text())
        self.assertNotAlmostEqual(thickness, 1.0, places=3)
        self.assertEqual(inputs["Wall Layers_dens"].text(), "60")

    def test_locked_density_edit_thickness_updates_cell(self) -> None:
        inputs = self.host.app.inputs
        self._lock(WALL_LAYERS_LOCK_DENSITY_SUFFIX)
        inputs[f"{WALL_LAYERS_MODE}{WALL_LAYERS_THICKNESS_SUFFIX}"].setText("2.0")
        measure_operation(lambda: self.host._recompute_wall_params(THICKNESS), lambda: not self.host.app._background_tasks and not self.host.app._background_pending)
        self.assertNotAlmostEqual(float(inputs["Wall Layers_cell"].text()), 4.0, places=3)
        self.assertEqual(inputs["Wall Layers_dens"].text(), "30")

    def test_conflict_reverts_edited_field(self) -> None:
        inputs = self.host.app.inputs
        self._lock(WALL_LAYERS_LOCK_THICKNESS_SUFFIX)
        self._lock(WALL_LAYERS_LOCK_CELL_SUFFIX)
        inputs["Wall Layers_dens"].setText("75")
        measure_operation(lambda: self.host._recompute_wall_params(DENSITY), lambda: not self.host.app._background_tasks and not self.host.app._background_pending)
        self.assertEqual(inputs["Wall Layers_dens"].text(), "30")


if __name__ == "__main__":
    unittest.main()
