from __future__ import annotations

from typing import Any, cast
import unittest

from main_ui import GitterburgApp
from services.unit_cell_metric import (
    UNIT_CELL_B_OVER_A_KEY,
    UNIT_CELL_C_OVER_A_KEY,
    UNIT_CELL_CUBIC,
    UNIT_CELL_SYSTEM_KEY,
)


class _Text:
    def __init__(self, value: str) -> None:
        self.value = value

    def property(self, _name: str):
        """Match unset Qt widget properties used by density collection."""
        return None

    def text(self) -> str:
        return self.value


class _PlainText(_Text):
    def toPlainText(self) -> str:
        return self.value


class _Check:
    def __init__(self, checked: bool) -> None:
        self.checked = checked

    def isChecked(self) -> bool:
        return self.checked


class _Combo:
    def __init__(self, text: str) -> None:
        self.text_value = text

    def currentText(self) -> str:
        return self.text_value


class _PageBuilder:
    @staticmethod
    def _coordinate_system_for_mode(_mode: str) -> str:
        return "cartesian"

    @staticmethod
    def _twist_axes_for_system(_system: str) -> list[tuple[str, str]]:
        return [("x", "Twist X"), ("y", "Twist Y"), ("z", "Twist Z")]


class ParameterMenuActivationTests(unittest.TestCase):
    def test_closed_twist_group_ignores_stale_checked_inputs(self) -> None:
        app = self._app_with_normal_inputs()
        app.inputs["Normal_twist_enabled"] = _Check(True)
        app.inputs["Normal_twist_after_generated"] = _Check(True)
        app.inputs["Normal_twist_0"] = _Text("12")
        app.inputs["Normal_twist_1"] = _Text("8")
        app.inputs["Normal_twist_2"] = _Text("4")
        app.twist_controls = {"Normal": {"group": _Check(False)}}

        values = app._collect_mode_values("Normal")

        self.assertNotIn("twist_enabled", values)
        self.assertNotIn("twist_after_generated", values)
        self.assertNotIn("twist_components", values)
        self.assertFalse(values["wall_layers_enabled"])

    def test_open_twist_group_allows_checked_inputs(self) -> None:
        app = self._app_with_normal_inputs()
        app.inputs["Normal_twist_enabled"] = _Check(True)
        app.inputs["Normal_twist_after_generated"] = _Check(False)
        app.inputs["Normal_twist_0"] = _Text("12")
        app.inputs["Normal_twist_1"] = _Text("8")
        app.inputs["Normal_twist_2"] = _Text("4")
        app.twist_controls = {"Normal": {"group": _Check(True)}}

        values = app._collect_mode_values("Normal")

        self.assertTrue(values["twist_enabled"])
        self.assertEqual({"x": 12.0, "y": 8.0, "z": 4.0}, values["twist_components"])

    def test_closed_gradient_menu_ignores_stale_gradient_options(self) -> None:
        app = self._app_with_gradient_inputs()
        app._gradient_mode = "cell_pitch"
        app._gradient_parameter_button = _Check(False)

        values = app._collect_mode_values("Gradient")

        self.assertEqual("density", values["gradient_mode"])
        self.assertFalse(values["gradient_helical_enabled"])
        self.assertFalse(values["gradient_helical_soft"])
        self.assertFalse(values["grad_x"])
        self.assertFalse(values["grad_y"])
        self.assertFalse(values["grad_z"])

    def test_wall_layers_collects_lattice_without_removed_custom_toggle(self) -> None:
        app = self._app_with_wall_layer_inputs("Octet Truss")

        values = app._collect_mode_values("Wall Layers")

        self.assertEqual("lattice", values["lattice_family"])
        self.assertEqual("Octet Truss", values["tpms"])
        self.assertFalse(values["custom_enabled"])

    def test_wall_layers_collects_equation_from_shared_selector(self) -> None:
        app = self._app_with_wall_layer_inputs("Equation")
        app.current_main_tab = "tpms"
        app.tpms_morphology = "sheet"
        app.tpms_solid_phase = "negative"
        app.inputs["Wall Layers_custom_eq"] = _PlainText("cos(x) + cos(y)")

        values = app._collect_mode_values("Wall Layers")

        self.assertEqual("tpms", values["lattice_family"])
        self.assertTrue(values["custom_enabled"])
        self.assertEqual("cos(x) + cos(y)", values["custom_equation"])

    @staticmethod
    def _app_base() -> Any:
        app = cast(Any, GitterburgApp.__new__(GitterburgApp))
        app.current_main_tab = "lattice"
        app.inputs = {}
        app.input_meta = {}
        app.page_builder = _PageBuilder()
        return app

    @classmethod
    def _app_with_normal_inputs(cls) -> Any:
        app = cls._app_base()
        app.inputs.update(cls._base_inputs("Normal"))
        app.inputs.update({
            "Normal_type": _Combo("Gyroid"),
            "Normal_cell": _Text("1"),
            "Normal_dens": _Text("30"),
            "Normal_custom_enabled": _Check(False),
            "Normal_custom_eq": _PlainText(""),
        })
        return app

    @classmethod
    def _app_with_gradient_inputs(cls) -> Any:
        app = cls._app_base()
        app.inputs.update(cls._base_inputs("Gradient"))
        app._gradient_coord_system = "cartesian"
        app.inputs.update({
            "g_cell": _Text("1"),
            "g_helical_en": _Check(True),
            "g_helical_turns": _Text("2"),
            "g_helical_soft": _Check(True),
            "g_helical_softness": _Text("1.2"),
            "g_cp_dens": _Text("35"),
        })
        for axis in ("x", "y", "z"):
            app.inputs[f"g_{axis}_en"] = _Check(True)
            app.inputs[f"g_{axis}_s"] = _Text("80")
            app.inputs[f"g_{axis}_e"] = _Text("15")
        return app

    @classmethod
    def _app_with_wall_layer_inputs(cls, structure: str) -> Any:
        app = cls._app_base()
        app.inputs.update(cls._base_inputs("Wall Layers"))
        app.inputs.update({
            "Wall Layers_type": _Combo(structure),
            "Wall Layers_cell": _Text("1"),
            "Wall Layers_dens": _Text("30"),
            "Wall Layers_custom_eq": _PlainText(""),
            "Wall Layers_center_gap": _Text("0.2"),
        })
        return app

    @staticmethod
    def _base_inputs(mode: str) -> dict[str, object]:
        return {
            f"{mode}_lx": _Text("10"),
            f"{mode}_ly": _Text("10"),
            f"{mode}_lz": _Text("10"),
            f"{mode}_mesh": _Text("0.5"),
            f"{mode}_bound": _Combo("Cuboid"),
            f"{mode}_radius": _Text("5"),
            f"{mode}_{UNIT_CELL_SYSTEM_KEY}": _Combo(UNIT_CELL_CUBIC),
            f"{mode}_{UNIT_CELL_B_OVER_A_KEY}": _Text("1"),
            f"{mode}_{UNIT_CELL_C_OVER_A_KEY}": _Text("1"),
        }


if __name__ == "__main__":
    unittest.main()
