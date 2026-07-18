from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast

from PySide6.QtWidgets import QApplication, QLineEdit

from main_ui import GitterburgApp, LEFT_PANEL_STATE_FILE
from constants import DEFAULT_RUST_ACCELERATION_ENABLED, RUST_ACCELERATION_STATE_KEY
from services.acceleration_settings import (
    _can_enable_rust_acceleration,
    current_acceleration_settings,
)
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
)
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


class LeftPanelStatePersistenceTests(unittest.TestCase):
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
        app.rust_acceleration_enabled = True

        events: dict[str, Any] = {"tabs": {"main": "", "sub": ""}}
        app.input_events = events
        app._serialize_widget_value = lambda widget: widget["value"]
        app._apply_widget_value = lambda widget, value: widget.__setitem__("value", str(value))
        app.get_val = lambda key: float(app.inputs[key].text()) if hasattr(app.inputs[key], "text") else float(app.inputs[key]["value"])
        app._mesh_percent_to_points_v2 = lambda percent: int(percent)
        app._mesh_percent_to_points = lambda percent: int(percent)
        app.switch_main_tab = lambda main_tab_id: events["tabs"].__setitem__("main", main_tab_id)
        app.switch_sub_tab = lambda mode, refresh_tabs=True: events["tabs"].__setitem__("sub", mode)
        app.update_radius_state = lambda mode: app.input_events.setdefault("radius_modes", []).append(mode)
        app._is_mesh_input_key = lambda key: key.endswith("_mesh")
        app._clamp_input_panel_width = lambda width: max(320, min(720, int(width)))
        app._left_panel_state_path = lambda: Path("")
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
            self.assertEqual(tabs["main"], "lattice")
            self.assertEqual(tabs["sub"], "Normal")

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
        app._remember_left_panel_state({
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Gradient",
            "inputs": {"g_cell": "2.5"},
        })
        app.inputs["Normal_lx"]["value"] = "44"

        state = app._collect_left_panel_state()

        self.assertEqual(state["inputs"]["g_cell"], "2.5")
        self.assertEqual(state["inputs"]["Normal_lx"], "44")

    def test_unopened_sequential_state_survives_later_save(self) -> None:
        app, _ = self._stub_app()
        app._remember_left_panel_state({
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Hybrid",
            "inputs": {},
            "sequential_states": {"Hybrid": {"region_count": 4, "regions": [], "merge_regions": []}},
        })

        state = app._collect_left_panel_state()

        self.assertEqual(state["sequential_states"]["Hybrid"]["region_count"], 4)

    def test_manual_widths_are_persisted_per_mode(self) -> None:
        app, _ = self._stub_app()
        app._manual_input_panel_width_by_mode = {"Normal": 410}
        app.rust_acceleration_enabled = True

        state = app._collect_left_panel_state()

        self.assertEqual(state["input_panel_widths_by_mode"], {"Normal": 410})
        self.assertTrue(state[RUST_ACCELERATION_STATE_KEY])

    def test_missing_rust_acceleration_state_restores_default(self) -> None:
        app, _ = self._stub_app()
        app.rust_acceleration_enabled = False
        state = {"version": 5, "main_tab_id": "lattice", "sub_tab_id": "Normal", "inputs": {}}

        app._apply_left_panel_state(state)

        # Rust acceleration is on by default; the effective setting resolves to
        # enabled only when the native module is actually installed.
        self.assertEqual(app.rust_acceleration_enabled, DEFAULT_RUST_ACCELERATION_ENABLED)
        self.assertEqual(
            current_acceleration_settings().rust_enabled,
            _can_enable_rust_acceleration(DEFAULT_RUST_ACCELERATION_ENABLED),
        )

    def test_saved_rust_acceleration_disabled_state_is_restored(self) -> None:
        app, _ = self._stub_app()
        state = {
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Normal",
            "inputs": {},
            RUST_ACCELERATION_STATE_KEY: False,
        }

        app._apply_left_panel_state(state)

        self.assertFalse(app.rust_acceleration_enabled)
        self.assertFalse(current_acceleration_settings().rust_enabled)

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

    def test_manual_widths_are_restored_before_tab_switch(self) -> None:
        app, events = self._stub_app()
        state = {
            "version": 5,
            "main_tab_id": "lattice",
            "sub_tab_id": "Normal",
            "inputs": {},
            "input_panel_widths_by_mode": {"Normal": 390},
        }

        app._apply_left_panel_state(state)

        self.assertEqual(app._manual_input_panel_width_by_mode, {"Normal": 390})
        self.assertEqual(events["tabs"]["sub"], "Normal")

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
        app._serialize_widget_value = lambda widget: GitterburgApp._serialize_widget_value(app, widget)
        app._schedule_events = []
        app._schedule_left_panel_state_save = lambda: app._schedule_events.append("save")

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
        app._remember_left_panel_state({
            "multiple_state": {
                MULTIPLE_GRID_X_KEY: 2,
                MULTIPLE_GRID_Y_KEY: 2,
                MULTIPLE_GRID_Z_KEY: 3,
                MULTIPLE_SELECTED_INDEX_KEY: 1,
                MULTIPLE_SAMPLE_SPACING_KEY: 3.5,
                MULTIPLE_SAMPLE_VALUES_KEY: [{"name": "A"}, {"name": "B", "density": 55}],
            },
        })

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

    def _store_selected_multiple_sample(self) -> None:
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
