import unittest
from types import SimpleNamespace
from ui_components.sequential_page_state import SequentialPageState

from ui_components.fusion_pages import sequential_equation_text
from ui_components.mode_page_equation_mixin import ModePageEquationMixin


class _TextControl:
    def __init__(self, value: str):
        self.value = value

    def currentText(self) -> str:
        return self.value

    def text(self) -> str:
        return self.value


class _CheckControl:
    def __init__(self, checked: bool):
        self.checked = checked

    def isChecked(self) -> bool:
        return self.checked


class _ValueControl:
    def __init__(self, value: float):
        self._value = value

    def value(self) -> float:
        return self._value


class _PlainTextControl:
    def __init__(self, value: str):
        self.value = value

    def toPlainText(self) -> str:
        return self.value


class _DataControl(_TextControl):
    def currentData(self) -> str:
        return self.value


class _DefinitionsHost(ModePageEquationMixin):
    def __init__(self):
        self.app = SimpleNamespace(
            inputs=_gradient_inputs(),
            _gradient_mode="density",
            _gradient_coord_system="cartesian",
            _gradient_axis_labels={key: _TextControl(label) for key, label in {"x": "X Axis", "y": "Y Axis", "z": "Z Axis"}.items()},
            _is_gradient_parameter_menu_active=lambda: True,
        )

    def _is_fusion_mode(self, _mode: str) -> bool:
        return False

    def _family_for_mode(self, _mode: str) -> str:
        return "lattice"

    def _append_twist_note(self, text: str, _mode: str) -> str:
        return text


class _HybridDefinitionsHost:
    def __init__(self):
        self.app = SimpleNamespace(
            inputs={"hy_axis": _TextControl("X")},
            sequential_pages={"Hybrid": SequentialPageState(
                structures=_hybrid_structures(), merges=[_hybrid_merge()],
            )},
        )

    def _family_key_from_text(self, _text: str) -> str:
        return "tpms"

    def _append_twist_note(self, text: str, _mode: str) -> str:
        return text

    def _selected_merge_display_name(self, combo) -> str:
        return combo.currentData() or combo.currentText()



class DefinitionsEquationDynamicTextTests(unittest.TestCase):
    def test_normal_definitions_include_parameter_explanations(self) -> None:
        """Normal Definitions must not fall back to equation-only text."""
        text = _DefinitionsHost()._mode_equation_text("Normal")
        self.assertIn("Parameter definitions", text)
        self.assertIn("Relative Density: target solid fraction", text)
        self.assertIn("Unit Cell Size: physical period", text)
        self.assertIn("Mesh spacing: smaller values sample the field", text)

    def test_shift_definitions_include_transformation_parameters(self) -> None:
        """Shift Definitions must explain selected transformation controls."""
        text = _DefinitionsHost()._mode_equation_text("Shift")
        self.assertIn("Shift (Shear Transformation)", text)
        self.assertIn("Shift Axis: direction used as the shear-driving coordinate.", text)
        self.assertIn("Shift Angle: converted to k = tan(theta)", text)

    def test_gradient_definitions_include_active_parameters(self) -> None:
        """Gradient Definitions and Equations must describe selected parameters."""
        text = _DefinitionsHost()._mode_equation_text("Gradient")
        self.assertIn("Gradient method", text)
        self.assertIn("Mode: Density gradient", text)
        self.assertIn("T_i(u_i) is linear start-to-middle", text)
        self.assertIn("middle=Auto", text)
        self.assertIn("T(x) = mean_i T_i(u_i) across enabled coordinates.", text)
        self.assertIn("Coordinate system: cartesian", text)
        self.assertIn("- X Axis: on, start=80%, middle=Auto, end=15%", text)
        self.assertIn("Helical modulation: on, turns=2", text)

    def test_hybrid_definitions_include_active_merge_settings(self) -> None:
        """Hybrid Definitions must expose selected merge equations and values."""
        text = sequential_equation_text(_HybridDefinitionsHost(), "Hybrid")
        self.assertIn("Selected merge method: Linear Interpolation (Lerp)", text)
        self.assertIn("Axis: X", text)
        self.assertIn("Interphase: on", text)
        self.assertIn("Thickness: 0.25 mm", text)
        self.assertIn("Equation: t = clamp((x - (x0 + s - W/2)) / W, 0, 1)", text)
        self.assertIn("- Blend Width (blend_width) = 0.22 norm. W -> w:", text)
        self.assertIn("- Center Shift (center_shift) = 0.1 norm. s:", text)

    def test_hybrid_definitions_tolerate_in_progress_decimal_input(self) -> None:
        """Hybrid Definitions must not crash while the user is typing a decimal value."""
        host = _HybridDefinitionsHost()
        host.app.sequential_pages["Hybrid"].merges[0]["param_widgets"]["blend_width"] = _TextControl(".")

        text = sequential_equation_text(host, "Hybrid")

        self.assertIn("Selected merge method: Linear Interpolation (Lerp)", text)
        self.assertIn("- Blend Width (blend_width) =", text)


def _gradient_inputs() -> dict[str, object]:
    return {
        "Gradient_type": _TextControl("BCC"),
        "Normal_type": _TextControl("BCC"),
        "Shift_type": _TextControl("BCC"),
        "g_cell": _TextControl("1"),
        "g_cp_dens": _TextControl("30"),
        "g_helical_en": _CheckControl(True),
        "g_helical_turns": _TextControl("2"),
        "g_helical_soft": _CheckControl(True),
        "g_helical_softness": _TextControl("1.2"),
        "g_x_en": _CheckControl(True),
        "g_x_s": _TextControl("80"),
        "g_x_e": _TextControl("15"),
        "g_y_en": _CheckControl(False),
        "g_y_s": _TextControl("80"),
        "g_y_e": _TextControl("15"),
        "g_z_en": _CheckControl(True),
        "g_z_s": _TextControl("50"),
        "g_z_e": _TextControl("10"),
    }


def _hybrid_structures() -> list[dict[str, object]]:
    return [
        _hybrid_structure("S1", "Gyroid", "30"),
        _hybrid_structure("S2", "Schwarz P", "45"),
    ]


def _hybrid_structure(name: str, structure: str, density: str) -> dict[str, object]:
    return {
        "name": _TextControl(name),
        "family": _TextControl("TPMS"),
        "tpms": _DataControl(structure),
        "custom": _CheckControl(False),
        "eq": _PlainTextControl(""),
        "density": _TextControl(density),
        "cell": None,
    }


def _hybrid_merge() -> dict[str, object]:
    return {
        "method": _DataControl("Linear Interpolation (Lerp)"),
        "boundary_position": None,
        "interphase_enabled": _CheckControl(True),
        "interphase_thickness": _ValueControl(0.25),
        "interphase_family": _TextControl("Solid"),
        "interphase_structure": _DataControl("Solid"),
        "interphase_cell": _ValueControl(1.0),
        "interphase_density": _ValueControl(30.0),
        "param_widgets": {"blend_width": _TextControl("0.22"), "center_shift": _TextControl("0.1")},
    }


if __name__ == "__main__":
    unittest.main()
