from __future__ import annotations

from source_behavior_fixtures import select_mode

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast

from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLineEdit

from main_ui import GitterburgApp, LEFT_PANEL_STATE_FILE
from core.acceleration_settings import (
    current_acceleration_settings,
    set_rust_acceleration_enabled,
)
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
)
from services.left_panel_state_repository import LeftPanelStateRepository
from services.advanced_porous_spinodal_state_migration import SPINODAL_INPUT_PREFIX
from services.multiple_design_constants import (
    MULTIPLE_GRID_X_KEY,
    MULTIPLE_GRID_Y_KEY,
    MULTIPLE_GRID_Z_KEY,
    MULTIPLE_MODE,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_VALUES_KEY,
    MULTIPLE_SELECTED_INDEX_KEY,
    MULTIPLE_SPACING_INPUT_KEY,
)


import pytest
from source_behavior_fixtures import clean_widgets  # noqa: F401

pytestmark = pytest.mark.usefixtures("clean_widgets")


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class LeftPanelStatePersistenceTests(unittest.TestCase):
    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    @staticmethod
    def _qapp() -> QApplication:
        app = QApplication.instance()
        if app is None:
            app = QApplication([])
        return app

    @staticmethod
    def _stub_app() -> tuple[GitterburgApp, dict[str, Any]]:
        app = cast(Any, GitterburgApp.__new__(GitterburgApp))
        app.inputs = {
            "Normal_lx": {"value": "0"},
            "Normal_dens": {"value": "30"},
        }
        app.input_meta = {}
        app.current_language = "EN"
        app.current_main_tab = "lattice"
        app.current_mode = "Normal"
        app.sub_tabs_by_main = {"lattice": ["Normal"]}
        app.all_modes = ["Normal"]
        app._manual_input_panel_width_by_mode = {}

        events: dict[str, Any] = {"tabs": {"main": "", "sub": ""}}
        app.input_events = events
        app._serialize_widget_value = lambda widget: widget["value"]
        app._apply_widget_value = lambda widget, value: widget.__setitem__(
            "value", str(value)
        )
        app.get_val = lambda key: (
            float(app.inputs[key].text())
            if hasattr(app.inputs[key], "text")
            else float(app.inputs[key]["value"])
        )
        app._mesh_percent_to_points_v2 = lambda percent: int(percent)
        app._mesh_percent_to_points = lambda percent: int(percent)
        app.switch_main_tab = lambda main_tab_id: events["tabs"].__setitem__(
            "main", main_tab_id
        )
        app.switch_sub_tab = lambda mode: events["tabs"].__setitem__("sub", mode)
        app.update_radius_state = lambda mode: app.input_events.setdefault(
            "radius_modes", []
        ).append(mode)
        app._is_mesh_input_key = lambda key: key.endswith("_mesh")
        app._clamp_input_panel_width = lambda width: max(320, min(720, int(width)))
        app._left_panel_state_path = lambda: Path("")
        app.left_panel_state_repository = LeftPanelStateRepository()
        return app, events

    def test_left_panel_state_roundtrip_on_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / LEFT_PANEL_STATE_FILE
            app, events = self._stub_app()

            app.inputs["Normal_lx"]["value"] = "21"
            app.inputs["Normal_dens"]["value"] = "60"
            app._left_panel_state_path = lambda: path
            app._collect_left_panel_state()
            app._left_panel_state_path().write_text(
                json.dumps(app._collect_left_panel_state(), ensure_ascii=False),
                encoding="utf-8",
            )

            app.inputs["Normal_lx"]["value"] = "11"
            app.inputs["Normal_dens"]["value"] = "99"
            app._restore_left_panel_state()
            tabs = events["tabs"]

            self.assertEqual(app.inputs["Normal_lx"]["value"], "21")
            self.assertEqual(app.inputs["Normal_dens"]["value"], "60")
            self.assertEqual(tabs, {"main": "", "sub": ""})

    def test_scalar_bar_appearance_survives_restart(self) -> None:
        """Color-bar typography, placement, precision, and palette must be restored."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / LEFT_PANEL_STATE_FILE
            first_app, _ = self._stub_app()
            first_app._left_panel_state_path = lambda: path
            first_app.scalar_bar_font_family = "cambria"
            first_app.scalar_bar_font_size = 14
            first_app.scalar_bar_title_font_size = 15
            first_app.scalar_bar_text_color = "#7F1D1D"
            first_app.scalar_bar_text_bold = True
            first_app.scalar_bar_text_italic = True
            first_app.scalar_bar_precision = 4
            first_app.scalar_bar_position = (0.42, 0.27)
            first_app.scalar_bar_title = "CSA"
            first_app.scalar_palette_mode = "thermal"
            first_app._save_left_panel_state()

            restarted_app, _ = self._stub_app()
            restarted_app._left_panel_state_path = lambda: path
            restarted_app._restore_left_panel_state()

            self.assertEqual("cambria", restarted_app.scalar_bar_font_family)
            self.assertEqual(14, restarted_app.scalar_bar_font_size)
            self.assertEqual(15, restarted_app.scalar_bar_title_font_size)
            self.assertEqual("#7F1D1D", restarted_app.scalar_bar_text_color)
            self.assertTrue(restarted_app.scalar_bar_text_bold)
            self.assertTrue(restarted_app.scalar_bar_text_italic)
            self.assertEqual(4, restarted_app.scalar_bar_precision)
            self.assertEqual((0.42, 0.27), restarted_app.scalar_bar_position)
            self.assertEqual("CSA", restarted_app.scalar_bar_title)
            self.assertEqual("thermal", restarted_app.scalar_palette_mode)

    def test_saved_navigation_does_not_override_startup_lattice_screen(self) -> None:
        app, events = self._stub_app()
        app.sub_tabs_by_main["porous"] = ["Stochastic"]
        state = {
            "version": 7,
            "main_tab_id": "porous",
            "sub_tab_id": "Stochastic",
            "inputs": {},
        }

        app._apply_left_panel_state(state)

        self.assertEqual(app.current_main_tab, "lattice")
        self.assertEqual(app.current_mode, "Normal")
        self.assertEqual(events["tabs"], {"main": "", "sub": ""})

    def test_navigation_is_not_written_to_left_panel_state(self) -> None:
        app, _ = self._stub_app()

        state = app._collect_left_panel_state()

        self.assertNotIn("main_tab_id", state)
        self.assertNotIn("sub_tab_id", state)

    def test_dropdown_selection_does_not_return_to_old_default_after_restart(
        self,
    ) -> None:
        self._qapp()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / LEFT_PANEL_STATE_FILE
            first_app, _ = self._stub_app()
            first_app._left_panel_state_path = lambda: path
            first_app.inputs["Normal_type"] = self._structure_combo("BCC")
            first_app._serialize_widget_value = lambda widget: (
                GitterburgApp._serialize_widget_value(first_app, widget)
            )
            first_app._save_left_panel_state()

            restarted_app, _ = self._stub_app()
            restarted_app._left_panel_state_path = lambda: path
            restarted_app.inputs["Normal_type"] = self._structure_combo("Gyroid")
            restarted_app._apply_widget_value = lambda widget, value: (
                GitterburgApp._apply_widget_value(
                    restarted_app,
                    widget,
                    value,
                )
            )
            restarted_app._restore_left_panel_state()

            self.assertEqual("BCC", restarted_app.inputs["Normal_type"].currentText())

    def test_porous_user_parameters_survive_restart(self) -> None:
        """Porous numeric, choice, and toggle values must survive an app restart."""
        self._qapp()
        with tempfile.TemporaryDirectory() as tmpdir:
            inputs = self._restart_porous_inputs(Path(tmpdir) / LEFT_PANEL_STATE_FILE)
            self._assert_porous_inputs(inputs)

    def _restart_porous_inputs(self, path: Path) -> dict:
        first_app, _ = self._stub_app()
        first_app._left_panel_state_path = lambda: path
        first_app.inputs = self._porous_inputs("48", "Y", True)
        self._use_real_widget_state(first_app)
        first_app._save_left_panel_state()
        restarted_app, _ = self._stub_app()
        restarted_app._left_panel_state_path = lambda: path
        restarted_app.inputs = self._porous_inputs("26", "Z", False)
        self._use_real_widget_state(restarted_app)
        restarted_app._restore_left_panel_state()
        return restarted_app.inputs

    @staticmethod
    def _use_real_widget_state(app) -> None:
        app._serialize_widget_value = lambda widget: (
            GitterburgApp._serialize_widget_value(app, widget)
        )
        app._apply_widget_value = lambda widget, value: (
            GitterburgApp._apply_widget_value(app, widget, value)
        )

    @staticmethod
    def _porous_inputs(grid_size: str, direction: str, connected: bool) -> dict:
        direction_input = QComboBox()
        direction_input.addItems(["X", "Y", "Z"])
        direction_input.setCurrentText(direction)
        connected_input = QCheckBox()
        connected_input.setChecked(connected)
        return {
            "Spinodal / Cahn-Hilliard_grid_size": QLineEdit(grid_size),
            "Spinodal / Cahn-Hilliard_build_direction": direction_input,
            "Spinodal / Cahn-Hilliard_boundary_layers_en": connected_input,
        }

    def _assert_porous_inputs(self, inputs: dict) -> None:
        self.assertEqual("48", inputs["Spinodal / Cahn-Hilliard_grid_size"].text())
        self.assertEqual(
            "Y",
            inputs["Spinodal / Cahn-Hilliard_build_direction"].currentText(),
        )
        self.assertTrue(
            inputs["Spinodal / Cahn-Hilliard_boundary_layers_en"].isChecked()
        )

    @staticmethod
    def _structure_combo(selection: str) -> QComboBox:
        combo = QComboBox()
        combo.addItems(["Gyroid", "BCC", "Diamond"])
        combo.setCurrentText(selection)
        return combo

    def test_unopened_sub_tab_values_are_restored_when_created(self) -> None:
        app, _ = self._stub_app()
        state = {
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Gradient",
            "inputs": {"Normal_lx": "21", "g_cell": "2.5"},
        }
        app.sub_tabs_by_main = {"lattice": ["Normal", "Gradient"]}
        app.all_modes = ["Normal", "Gradient"]

        app._apply_left_panel_state(state)
        app.inputs["Normal_lx"]["value"] = "88"
        app.inputs["g_cell"] = {"value": "1.0"}
        app._apply_pending_left_panel_state_for_mode("Gradient", {"g_cell"})

        self.assertEqual(app.inputs["g_cell"]["value"], "2.5")
        self.assertEqual(app.inputs["Normal_lx"]["value"], "88")

    def test_unopened_sub_tab_values_survive_later_save(self) -> None:
        app, _ = self._stub_app()
        app._remember_left_panel_state(
            {
                "version": 5,
                "main_tab_id": "lattice",
                "sub_tab_id": "Gradient",
                "inputs": {"g_cell": "2.5"},
            }
        )
        app.inputs["Normal_lx"]["value"] = "44"

        state = app._collect_left_panel_state()

        self.assertEqual(state["inputs"]["g_cell"], "2.5")
        self.assertEqual(state["inputs"]["Normal_lx"], "44")

    def test_legacy_spinodal_solver_state_is_reset_without_threshold_fallback(
        self,
    ) -> None:
        app, _ = self._stub_app()
        epsilon_key = f"{SPINODAL_INPUT_PREFIX}epsilon"
        threshold_key = f"{SPINODAL_INPUT_PREFIX}threshold"
        app.inputs[epsilon_key] = {"value": "0"}
        state = {
            "version": 5,
            "inputs": {epsilon_key: 2.0, threshold_key: 1.0},
        }

        app._apply_left_panel_state(state)
        saved_inputs = app._collect_left_panel_state()["inputs"]

        self.assertEqual("0.5", app.inputs[epsilon_key]["value"])
        self.assertNotIn(threshold_key, saved_inputs)

    def test_physical_epsilon_state_migrates_to_voxel_default(self) -> None:
        app, _ = self._stub_app()
        epsilon_key = f"{SPINODAL_INPUT_PREFIX}epsilon"
        app.inputs[epsilon_key] = {"value": "0"}

        app._apply_left_panel_state({"version": 6, "inputs": {epsilon_key: 1.0}})

        self.assertEqual("0.5", app.inputs[epsilon_key]["value"])

    def test_unopened_sequential_state_survives_later_save(self) -> None:
        app, _ = self._stub_app()
        app._remember_left_panel_state(
            {
                "version": 5,
                "main_tab_id": "lattice",
                "sub_tab_id": "Hybrid",
                "inputs": {},
                "sequential_states": {
                    "Hybrid": {"region_count": 4, "regions": [], "merge_regions": []}
                },
            }
        )

        state = app._collect_left_panel_state()

        self.assertEqual(state["sequential_states"]["Hybrid"]["region_count"], 4)

    def test_inspector_width_is_persisted(self) -> None:
        app, _ = self._stub_app()
        app.inspector_width = 410

        state = app._collect_left_panel_state()

        self.assertEqual(state["inspector_width"], 410)
        self.assertNotIn("input_panel_widths_by_mode", state)

    def test_last_generated_product_is_persisted(self) -> None:
        app, _ = self._stub_app()
        app._schedule_left_panel_state_save = lambda: None

        app.record_last_generated_product("Normal")

        self.assertEqual(
            {"main_tab_id": "lattice", "mode_id": "Normal"},
            app._collect_left_panel_state()["last_generated_product"],
        )

    def test_last_generated_product_survives_restart(self) -> None:
        app, _ = self._stub_app()
        app._remember_left_panel_state(
            {
                "last_generated_product": {
                    "main_tab_id": "porous",
                    "mode_id": "Stochastic",
                },
            }
        )

        self.assertEqual(
            {"main_tab_id": "porous", "mode_id": "Stochastic"},
            app._collect_left_panel_state()["last_generated_product"],
        )

    def test_sub_tab_switch_uses_shared_state_save_path(self):
        from unittest.mock import patch

        w = self.window
        select_mode(w, "lattice", "Normal")
        with patch.object(w, "_schedule_left_panel_state_save") as save:
            w.switch_sub_tab("Gradient")
        save.assert_called()
        self.assertEqual("Gradient", w.current_mode)

    def test_legacy_rust_false_state_cannot_disable_native_backend(self) -> None:
        app, _ = self._stub_app()
        set_rust_acceleration_enabled(True)
        state = {
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Normal",
            "inputs": {},
            "rust_acceleration_enabled": False,
        }

        app._apply_left_panel_state(state)

        self.assertTrue(current_acceleration_settings().rust_enabled)
        self.assertNotIn(
            "rust_acceleration_enabled",
            app._collect_left_panel_state(),
        )

    def test_settings_ui_cannot_restore_rust_disable_toggle(self):
        from PySide6.QtWidgets import QCheckBox

        w = self.window
        if w.theme_dialog is None:
            w._build_theme_dialog()
        self.assertFalse(hasattr(w, "rust_acceleration_checkbox"))
        self.assertFalse(
            any(
                "rust" in c.text().lower()
                for c in w.theme_dialog.findChildren(QCheckBox)
            )
        )

    def test_removed_sub_tab_behavior_is_not_persisted_or_restored(self) -> None:
        app, _ = self._stub_app()
        state = app._collect_left_panel_state()
        state["sub_tabs_persistent"] = False
        app._apply_left_panel_state(state)
        self.assertNotIn("sub_tabs_persistent", app._collect_left_panel_state())
        self.assertFalse(hasattr(app, "sub_tabs_persistent"))

    def test_removed_acceleration_state_is_not_restored_or_saved(self) -> None:
        app, _ = self._stub_app()
        state = {
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Normal",
            "inputs": {},
            "gpu_acceleration_enabled": True,
        }

        app._apply_left_panel_state(state)

        self.assertFalse(hasattr(app, "gpu_acceleration_enabled"))
        self.assertNotIn("gpu_acceleration_enabled", app._collect_left_panel_state())

    def test_manual_widths_are_restored_without_tab_switch(self) -> None:
        app, events = self._stub_app()
        state = {
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Normal",
            "inputs": {},
            "inspector_width": 390,
        }

        app._apply_left_panel_state(state)

        self.assertEqual(app.inspector_width, 390)
        self.assertEqual(events["tabs"], {"main": "", "sub": ""})

    def test_old_state_path_is_not_used_when_loading(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            app, _ = self._stub_app()
            app._left_panel_state_path = lambda: tmp / LEFT_PANEL_STATE_FILE
            legacy_path = tmp / "legacy_left_panel_state.json"
            legacy_path.write_text(
                json.dumps(
                    {
                        "version": 5,
                        "main_tab_id": "lattice",
                        "sub_tab_id": "Normal",
                        "inputs": {"Normal_lx": "999"},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            app._restore_left_panel_state()

            self.assertEqual(app.inputs["Normal_lx"]["value"], "0")

    def test_input_change_save_binding_does_not_require_live_preview(self) -> None:
        self._qapp()
        app, _ = self._stub_app()
        input_widget = QLineEdit("11")
        app.inputs = {"Normal_lx": input_widget}
        app._serialize_widget_value = lambda widget: (
            GitterburgApp._serialize_widget_value(app, widget)
        )
        app._schedule_events = []
        app._schedule_left_panel_state_save = lambda: app._schedule_events.append(
            "save"
        )

        app._bind_left_panel_state_save_for_inputs({"Normal_lx"})
        input_widget.setText("42")
        state = app._collect_left_panel_state()

        self.assertEqual(app._schedule_events, ["save"])
        self.assertEqual(state["inputs"]["Normal_lx"], "42")

    def test_core_layer_volume_state_is_restored(self) -> None:
        app, _ = self._stub_app()
        region = {
            CORE_LAYER_CENTER_X_KEY: {"value": "5"},
            CORE_LAYER_LENGTH_X_KEY: {"value": "10"},
            CORE_LAYER_SUBTRACT_ENABLED_KEY: {"value": False},
        }
        state = {
            CORE_LAYER_CENTER_X_KEY: 12.5,
            CORE_LAYER_LENGTH_X_KEY: 18.0,
            CORE_LAYER_SUBTRACT_ENABLED_KEY: True,
        }

        app._apply_left_panel_core_volume_state(region, state)

        self.assertEqual(region[CORE_LAYER_CENTER_X_KEY]["value"], "12.5")
        self.assertEqual(region[CORE_LAYER_LENGTH_X_KEY]["value"], "18.0")
        self.assertEqual(region[CORE_LAYER_SUBTRACT_ENABLED_KEY]["value"], "True")

    def test_core_layer_volume_widgets_are_bound_for_state_save(self) -> None:
        marker = object()
        region = {
            "name": object(),
            CORE_LAYER_CENTER_X_KEY: marker,
            CORE_LAYER_LENGTH_X_KEY: object(),
            CORE_LAYER_SUBTRACT_ENABLED_KEY: object(),
        }

        widgets = GitterburgApp._left_panel_structure_widgets(region)

        self.assertIn(marker, widgets)
        self.assertIn(region[CORE_LAYER_LENGTH_X_KEY], widgets)
        self.assertIn(region[CORE_LAYER_SUBTRACT_ENABLED_KEY], widgets)

    def test_multiple_state_is_saved_without_restoring_old_input_path(self) -> None:
        app, _ = self._stub_app()
        app.current_mode = MULTIPLE_MODE
        app.inputs["Multiple_density"] = {"value": "99"}
        app.inputs[MULTIPLE_SPACING_INPUT_KEY] = _FakeLineEdit("2.75")
        app.multiple_grid_x = 2
        app.multiple_grid_y = 1
        app.multiple_grid_z = 3
        app.multiple_selected_index = 0
        app.multiple_samples = [{"name": "S1", "density": 11}]
        app.page_builder = _FakeMultipleStatePage(app, {"density": 22})

        state = app._collect_left_panel_state()

        self.assertNotIn("Multiple_density", state["inputs"])
        self.assertNotIn(MULTIPLE_SPACING_INPUT_KEY, state["inputs"])
        multiple_state = state["multiple_state"]
        self.assertEqual(2, multiple_state[MULTIPLE_GRID_X_KEY])
        self.assertEqual(3, multiple_state[MULTIPLE_GRID_Z_KEY])
        self.assertEqual(2.75, multiple_state[MULTIPLE_SAMPLE_SPACING_KEY])
        self.assertEqual(22, multiple_state[MULTIPLE_SAMPLE_VALUES_KEY][0]["density"])

    def test_multiple_state_is_restored_from_single_state_source(self) -> None:
        app, _ = self._stub_app()
        app.current_mode = MULTIPLE_MODE
        app.multiple_samples = [{"name": "Default"}]
        app.multiple_grid_x = 1
        app.multiple_grid_y = 1
        app.multiple_grid_z = 1
        app.multiple_selected_index = 0
        app.multiple_grid_x_spin = _FakeSpin()
        app.multiple_grid_y_spin = _FakeSpin()
        app.multiple_grid_z_spin = _FakeSpin()
        app.inputs[MULTIPLE_SPACING_INPUT_KEY] = _FakeLineEdit()
        app.page_builder = _FakeMultipleStatePage(app)
        app._remember_left_panel_state(
            {
                "multiple_state": {
                    MULTIPLE_GRID_X_KEY: 2,
                    MULTIPLE_GRID_Y_KEY: 2,
                    MULTIPLE_GRID_Z_KEY: 3,
                    MULTIPLE_SELECTED_INDEX_KEY: 1,
                    MULTIPLE_SAMPLE_SPACING_KEY: 3.5,
                    MULTIPLE_SAMPLE_VALUES_KEY: [
                        {"name": "A"},
                        {"name": "B", "density": 55},
                    ],
                },
            }
        )

        app._apply_pending_left_panel_state_for_mode(MULTIPLE_MODE, set())

        self.assertEqual("B", app.multiple_samples[1]["name"])
        self.assertEqual(2, app.multiple_grid_x_spin.value)
        self.assertEqual(2, app.multiple_grid_y_spin.value)
        self.assertEqual(3, app.multiple_grid_z_spin.value)
        self.assertEqual("3.5", app.inputs[MULTIPLE_SPACING_INPUT_KEY].text())
        self.assertEqual([1], app.page_builder.loaded_indices)


class _FakeMultipleStatePage:
    def __init__(self, app: Any, update: dict[str, Any] | None = None) -> None:
        self.app = app
        self.update = update or {}
        self.loaded_indices: list[int] = []

    def store_selected_multiple_sample(self) -> None:
        self.app.multiple_samples[self.app.multiple_selected_index].update(self.update)

    def _load_multiple_sample(self, index: int) -> None:
        self.loaded_indices.append(index)


class _FakeSpin:
    def __init__(self) -> None:
        self.value = 0

    def setValue(self, value: int) -> None:
        self.value = int(value)


class _FakeLineEdit:
    def __init__(self, value: str = "") -> None:
        self.value = value

    def text(self) -> str:
        return self.value

    def setText(self, value: str) -> None:
        self.value = str(value)


if __name__ == "__main__":
    unittest.main()
