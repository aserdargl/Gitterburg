from __future__ import annotations

import unittest
from ui_components.sequential_page_state import create_sequential_pages

from ui_components.mode_value_collectors import (
    STRUCTURE_DENSITY_PROPERTY,
    collect_merge_region_values,
    collect_cuboid_base_values,
    collect_core_layer_boundary_base_values,
    collect_dimension_values,
    collect_structure_values,
    family_from_main_tab,
    normalize_family_text,
    safe_float_text,
    structure_density_value,
)
from ui_components.unit_cell_geometry_controls import collect_unit_cell_metric
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE_KEY,
)


class ModeValueCollectorsTest(unittest.TestCase):
    """Regression checks for shared mode value collection helpers."""

    def test_main_ui_uses_shared_merge_collection(self) -> None:
        from unittest.mock import patch, Mock
        from ui_components import main_window_mode_value_mixin as module

        host = module.MainWindowModeValueMixin()
        from services.fusion_mode_constants import is_fusion_mode
        host._is_fusion_mode = is_fusion_mode
        host.current_main_tab = "tpms"
        host.sequential_pages = create_sequential_pages()
        host.sequential_pages["Hybrid"].merges = [{"method": _MethodControl(), "param_widgets": {}}]
        host.inputs = {"hy_axis": _TextControl("Z")}
        host.get_val = lambda key: 2.0
        host._sequential_structure_color = Mock()
        host._collect_merge_parameter_value = lambda control: control.value()
        with patch.object(module, "collect_merge_region_values", wraps=collect_merge_region_values) as merges:
            result = host._collect_hybrid_values("Hybrid")
        merges.assert_called_once_with(host.sequential_pages["Hybrid"].merges, host._collect_merge_parameter_value)
        self.assertEqual("smoothstep", result["merge_regions"][0]["method"])
        with patch.object(module, "collect_boundary_base_values", return_value={"length": 7}) as base:
            self.assertEqual({"length": 7}, host._fusion_base_values("Normal"))
        base.assert_called_once_with("Normal", host.get_val, host.inputs)

    def test_family_normalization_matches_existing_modes(self) -> None:
        """Displayed family text must normalize to generation keys."""
        self.assertEqual("porous", normalize_family_text("Porous"))
        self.assertEqual("lattice", normalize_family_text("Truss Lattice"))
        self.assertEqual("tpms", normalize_family_text("Lattice"))
        self.assertEqual("tpms", normalize_family_text("TPMS"))

    def test_main_tab_family_resolution_matches_existing_behavior(self) -> None:
        """Hybrid tab family fallback must preserve existing main-tab behavior."""
        self.assertEqual("lattice", family_from_main_tab("lattice"))
        self.assertEqual("tpms", family_from_main_tab("tpms"))

    def test_hybrid_lattice_does_not_require_removed_metric_controls(self) -> None:
        """Hybrid must not restore the standalone unit-cell metric input path."""
        self.assertEqual({}, collect_unit_cell_metric(_MetricPage({}), "Hybrid"))

    def test_lattice_page_still_collects_available_metric_controls(self) -> None:
        """Regular lattice pages must keep collecting their shared metric values."""
        controls = {
            "Normal_unit_cell_system": _TextControl("Tetragonal"),
            "Normal_unit_cell_b_over_a": _TextControl("1.25"),
            "Normal_unit_cell_c_over_a": _TextControl("1.5"),
        }
        self.assertEqual(
            {"unit_cell_system": "Tetragonal", "unit_cell_b_over_a": 1.25, "unit_cell_c_over_a": 1.5},
            collect_unit_cell_metric(_MetricPage(controls), "Normal"),
        )

    def test_safe_float_keeps_sequential_fusion_fallback(self) -> None:
        """Sequential fusion invalid density text must keep the old 30 fallback."""
        self.assertEqual(30.0, safe_float_text("not-a-number", 30.0))

    def test_dimension_collection_uses_standard_mode_keys(self) -> None:
        """Base mode dimensions must use the standard widget key convention."""
        values = {"Normal_lx": 1, "Normal_ly": 2, "Normal_lz": 3, "Normal_mesh": 4}
        self.assertEqual(
            {"length": 1, "width": 2, "height": 3, "mesh": 4},
            collect_dimension_values("Normal", values.__getitem__),
        )

    def test_cuboid_base_adds_fixed_boundary_values(self) -> None:
        """Plate-style collectors must keep the old cuboid boundary defaults."""
        values = {"Shell_lx": 1, "Shell_ly": 2, "Shell_lz": 3, "Shell_mesh": 4}
        base = collect_cuboid_base_values("Shell", values.__getitem__)
        self.assertEqual("Cuboid", base["boundary"])
        self.assertEqual(0.0, base["radius"])

    def test_core_layer_base_does_not_require_global_z_height_input(self) -> None:
        """Core Layers base dimensions must not revive the old global Z input."""
        mode = "Core Layers"
        values = {
            f"{mode}_lx": 1,
            f"{mode}_ly": 2,
            f"{mode}_mesh": 4,
            f"{mode}_radius": 0,
        }
        inputs = {f"{mode}_bound": _TextControl("Cuboid")}

        base = collect_core_layer_boundary_base_values(mode, values.__getitem__, inputs)

        self.assertEqual(1.0, base["height"])

    def test_structure_collection_includes_core_parameters(self) -> None:
        """Core structure cards must pass cell and thickness controls to generation."""
        region = _core_structure_region()
        values = collect_structure_values([region], lambda _region: "tpms", lambda _region, _index: "#fff", structure_density_value)
        self.assertEqual(2.5, values[0]["cell"])
        self.assertEqual("thickness", values[0][THICKNESS_CONTROL_MODE_KEY])
        self.assertEqual(0.8, values[0][FIELD_THICKNESS_KEY])
        self.assertEqual(42.0, values[0]["density"])

    def test_structure_collection_includes_physical_core_volume(self) -> None:
        """Core structure cards must pass explicit volume values to generation."""
        region = _core_structure_region()
        _add_volume_controls(region)

        values = collect_structure_values([region], lambda _region: "tpms", lambda _region, _index: "#fff", structure_density_value)

        self.assertEqual(10.0, values[0][CORE_LAYER_CENTER_X_KEY])
        self.assertEqual(20.0, values[0][CORE_LAYER_WIDTH_Y_KEY])
        self.assertTrue(values[0][CORE_LAYER_SUBTRACT_ENABLED_KEY])
        self.assertEqual(4.0, values[0][CORE_LAYER_SUBTRACT_LENGTH_X_KEY])
        self.assertEqual(CORE_LAYER_VOLUME_CYLINDER, values[0][CORE_LAYER_VOLUME_SHAPE_KEY])
        self.assertEqual(CORE_LAYER_VOLUME_SPHERE, values[0][CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY])

    def test_fusion_size_controls_collect_box_with_stack_placeholders(self) -> None:
        """Fusion cards must collect only XYZ size values before automatic stacking."""
        region = _core_structure_region()
        spans = {CORE_LAYER_LENGTH_X_KEY: 10.0, CORE_LAYER_WIDTH_Y_KEY: 6.0, CORE_LAYER_HEIGHT_KEY: 8.0}
        region.update({key: _ValueControl(value) for key, value in spans.items()})

        values = collect_structure_values([region], lambda _region: "tpms", lambda _region, _index: "#fff", structure_density_value)

        self.assertEqual((0.0, 0.0, 0.0), tuple(values[0][key] for key in (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY)))
        self.assertEqual((10.0, 6.0, 8.0), tuple(values[0][key] for key in spans))

    def test_structure_collection_does_not_fallback_to_old_ranges(self) -> None:
        """Core Layers volume collection must not require old From/To fields."""
        region = _core_structure_region()
        _add_volume_controls(region)

        values = collect_structure_values([region], lambda _region: "tpms", lambda _region, _index: "#fff", structure_density_value)

        self.assertNotIn("range_from", values[0])
        self.assertNotIn("range_to", values[0])

    def test_cached_coordinates_do_not_return_when_size_controls_are_active(self) -> None:
        """Inactive cached From/To values must not leak into size-only generation."""
        region = _core_structure_region()
        region["_core_geometry_state"] = {CORE_LAYER_RANGE_FROM_KEY: 2.0, CORE_LAYER_RANGE_TO_KEY: 8.0}
        _add_volume_controls(region)

        values = collect_structure_values([region], lambda _region: "tpms", lambda _region, _index: "#fff", structure_density_value)

        self.assertNotIn(CORE_LAYER_RANGE_FROM_KEY, values[0])
        self.assertNotIn(CORE_LAYER_RANGE_TO_KEY, values[0])

    def test_mode_state_does_not_collect_old_fdm_values(self) -> None:
        from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin

        for name in ("_fdm_values", "_fdm_layer_thickness", "_fdm_nozzle_diameter"):
            self.assertFalse(hasattr(MainWindowModeStateMixin, name), name)

    def test_merge_collection_does_not_return_old_tolerance_path(self) -> None:
        """Fusion merge collection must not revive the removed contact tolerance."""
        values = collect_merge_region_values(
            [{"method": _MethodControl(), "tolerance": _ValueControl(0.4), "param_widgets": {}}],
            lambda control: control.value(),
        )

        self.assertNotIn("contact_tolerance", values[0])

class _TextControl:
    def __init__(self, text: str) -> None:
        self._text = text
        self._properties = {}

    def text(self) -> str:
        return self._text

    def currentText(self) -> str:
        return self._text

    def setProperty(self, key: str, value: object) -> None:
        self._properties[key] = value

    def property(self, key: str) -> object:
        return self._properties.get(key)


class _ToggleControl:
    def __init__(self, checked: bool) -> None:
        self._checked = checked

    def isChecked(self) -> bool:
        return self._checked


class _ValueControl:
    def __init__(self, value: float) -> None:
        self._value = value

    def value(self) -> float:
        return self._value


class _MetricPage:
    def __init__(self, inputs: dict) -> None:
        self.inputs = inputs

    def get_val(self, key: str) -> float:
        return float(self.inputs[key].text())


class _ComboControl:
    def currentData(self) -> None:
        return None

    def currentText(self) -> str:
        return "Gyroid"


class _MethodControl:
    def currentData(self) -> str:
        return "Hermite Interpolation / Smoothstep"

    def currentText(self) -> str:
        return "Smoothstep"


class _EquationControl:
    def toPlainText(self) -> str:
        return ""


def _core_structure_region() -> dict:
    density = _TextControl("0.8")
    density.setProperty(STRUCTURE_DENSITY_PROPERTY, "42")
    density.setProperty(FIELD_THICKNESS_KEY, "0.8")
    return {
        "name": _TextControl("Core"),
        "tpms": _ComboControl(),
        "cell": _TextControl("2.5"),
        "density_mode": _ToggleControl(False),
        "density": density,
        "custom": _ToggleControl(False),
        "eq": _EquationControl(),
    }


def _add_volume_controls(region: dict) -> None:
    for key, value in _volume_values().items():
        if isinstance(value, bool):
            region[key] = _ToggleControl(value)
        elif isinstance(value, str):
            region[key] = _TextControl(value)
        else:
            region[key] = _ValueControl(value)


def _volume_values() -> dict[str, float | bool]:
    return {
        CORE_LAYER_CENTER_X_KEY: 10.0,
        CORE_LAYER_VOLUME_SHAPE_KEY: CORE_LAYER_VOLUME_CYLINDER,
        CORE_LAYER_CENTER_Y_KEY: 10.0,
        CORE_LAYER_CENTER_Z_KEY: 5.0,
        CORE_LAYER_LENGTH_X_KEY: 20.0,
        CORE_LAYER_WIDTH_Y_KEY: 20.0,
        CORE_LAYER_HEIGHT_KEY: 10.0,
        CORE_LAYER_SUBTRACT_ENABLED_KEY: True,
        CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY: CORE_LAYER_VOLUME_SPHERE,
        CORE_LAYER_SUBTRACT_LENGTH_X_KEY: 4.0,
        CORE_LAYER_SUBTRACT_WIDTH_Y_KEY: 4.0,
        CORE_LAYER_SUBTRACT_HEIGHT_KEY: 4.0,
    }


if __name__ == "__main__":
    unittest.main()
