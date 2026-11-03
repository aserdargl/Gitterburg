from __future__ import annotations

from source_behavior_fixtures import behavior_window  # noqa: F401

from dataclasses import replace
import unittest

import numpy as np

from mode_catalog import FUSION_METHOD_DEFAULTS, SUB_TABS
from services.fusion_mode_constants import FUSION_ARRANGEMENT_KEY, FUSION_NESTED_MERGE_AXIS, FUSION_NESTED_MODE
from services.merge_coordinate import build_merge_coordinate
from services.merge_methods import get_merge_method, merge_method_options
from services.merge_methods.advanced_blend_constants import WENDLAND_BLEND_DISPLAY_NAME
from services.merge_methods.no_merge_constants import NO_MERGE_DISPLAY_NAME, NO_MERGE_KEY
from services.core_layer_geometry import apply_core_layer_dimensions, core_layer_volume_coordinate
from services.model_field_evaluator import FieldEvaluationInput, evaluate_model_field
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_constants import (
    CORE_LAYER_BOX_SHELL,
    CORE_LAYER_CARTESIAN,
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_COORDINATES,
    CORE_LAYER_CYLINDRICAL,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_PHYSICAL_POINT_BUDGET,
    CORE_LAYER_SPHERICAL,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYERS_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.model_service_fields import _evaluate_merge_structure, _sequential_boundaries
from services.model_value_validator import validate_model_values


CORE_LAYER_BASE_VALUES = {
    "length": 10,
    "width": 10,
    "height": 10,
    "mesh": 10,
    "cell": 5,
    "density": 30,
    "boundary": "Cuboid",
    "radius": 0,
    "sandwich_enabled": False,
    "wall_layers_enabled": False,
    "boundary_layers_enabled": False,
}
CORE_LAYER_TEST_STRUCTURES = [{"density": 30}, {"density": 35}, {"density": 40}]


class CoreLayersTest(unittest.TestCase):
    """Regression tests for core-to-shell layered fusion."""

    def test_box_shell_coordinate_maps_center_to_zero_and_shell_to_one(self) -> None:
        """Box shell layers must grow across XY from the center to the outer XY boundary."""
        coordinate = build_merge_coordinate(
            CORE_LAYER_CARTESIAN,
            np.asarray([5.0, 7.5, 10.0]),
            np.asarray([5.0, 5.0, 5.0]),
            np.asarray([5.0, 5.0, 5.0]),
            [10.0, 10.0, 10.0],
        )
        np.testing.assert_allclose(coordinate.values, np.asarray([0.0, 0.5, 1.0]))
        self.assertEqual(CORE_LAYER_CARTESIAN, coordinate.label)

    def test_box_shell_coordinate_ignores_z_height_for_nested_core(self) -> None:
        """Core Layers must not recreate the old 3D center-only box path."""
        coordinate = build_merge_coordinate(
            CORE_LAYER_CARTESIAN,
            np.asarray([7.5, 7.5, 7.5]),
            np.asarray([5.0, 5.0, 5.0]),
            np.asarray([0.0, 5.0, 10.0]),
            [10.0, 10.0, 10.0],
        )
        np.testing.assert_allclose(coordinate.values, np.asarray([0.5, 0.5, 0.5]))

    def test_nested_xy_axis_fallback_cannot_normalize_back_to_z(self) -> None:
        """The collected Nested axis must stay planar even outside the volume path."""
        coordinate = build_merge_coordinate(
            FUSION_NESTED_MERGE_AXIS,
            np.asarray([7.5, 7.5, 7.5]),
            np.asarray([5.0, 5.0, 5.0]),
            np.asarray([0.0, 5.0, 10.0]),
            [10.0, 10.0, 10.0],
        )

        np.testing.assert_allclose(coordinate.values, np.asarray([0.5, 0.5, 0.5]))
        self.assertEqual(FUSION_NESTED_MERGE_AXIS, coordinate.label)

    def test_nested_volume_coordinate_reaches_every_touching_face(self) -> None:
        """Nested merge weighting must include side and top contact faces."""
        structure = {
            CORE_LAYER_CENTER_X_KEY: 5.0, CORE_LAYER_CENTER_Y_KEY: 5.0,
            CORE_LAYER_CENTER_Z_KEY: 2.0,
            CORE_LAYER_LENGTH_X_KEY: 10.0, CORE_LAYER_WIDTH_Y_KEY: 10.0,
            CORE_LAYER_HEIGHT_KEY: 4.0,
        }
        coordinate = core_layer_volume_coordinate(
            np.asarray([7.5, 7.5, 10.0]),
            np.asarray([5.0, 5.0, 5.0]),
            np.asarray([2.0, 4.0, 2.0]),
            structure,
        )

        np.testing.assert_allclose(coordinate, np.asarray([0.5, 1.0, 1.0]))

    def test_nested_xy_only_coordinate_path_stays_removed(self) -> None:
        """The former XY-only fallback must not bypass Z contact merging again."""
        from services import core_layer_geometry

        self.assertFalse(hasattr(core_layer_geometry, "core_layer_volume_xy_coordinate"))

    def test_core_layer_coordinate_options_are_modern_names_only(self) -> None:
        """Core Layer shape choices must not restore old Box Shell or Radial Sphere labels."""
        self.assertEqual((CORE_LAYER_CARTESIAN, CORE_LAYER_CYLINDRICAL, CORE_LAYER_SPHERICAL), CORE_LAYER_COORDINATES)
        self.assertNotIn(CORE_LAYER_BOX_SHELL, CORE_LAYER_COORDINATES)

    def test_core_layer_coordinate_aliases_keep_saved_old_projects(self) -> None:
        """Old saved Core Layer shape labels must normalize to the new display labels."""
        self.assertEqual(CORE_LAYER_CARTESIAN, build_merge_coordinate(CORE_LAYER_BOX_SHELL, *_alias_grids()).label)
        self.assertEqual(CORE_LAYER_SPHERICAL, build_merge_coordinate("Radial Sphere", *_alias_grids()).label)

    def test_cylindrical_coordinate_uses_xy_radius_without_z(self) -> None:
        """Cylindrical Core Layers must keep the same radius across different Z heights."""
        coordinate = build_merge_coordinate(
            CORE_LAYER_CYLINDRICAL,
            np.asarray([5.0, 10.0, 10.0]),
            np.asarray([5.0, 5.0, 5.0]),
            np.asarray([0.0, 5.0, 10.0]),
            [10.0, 10.0, 10.0],
        )
        np.testing.assert_allclose(coordinate.values[1:], np.asarray([1.0, 1.0]) / np.sqrt(2.0))

    def test_old_sequential_boundary_fallback_stays_evenly_spaced(self) -> None:
        """Sequential fusion without explicit boundaries must keep the old fallback."""
        boundaries = _sequential_boundaries([], 2)
        np.testing.assert_allclose(boundaries, np.asarray([1.0 / 3.0, 2.0 / 3.0], dtype=np.float32))

    def test_core_layer_boundaries_override_fallback(self) -> None:
        """Core Layers must use user-entered boundary positions."""
        regions = [{"boundary_position": 0.25}, {"boundary_position": 0.72}]
        boundaries = _sequential_boundaries(regions, 2)
        np.testing.assert_allclose(boundaries, np.asarray([0.25, 0.72], dtype=np.float32))

    def test_core_layer_validator_rejects_unsorted_boundaries(self) -> None:
        """Core layer boundaries must increase from core to shell."""
        values = _core_layer_values([0.7, 0.4])
        with self.assertRaisesRegex(ValueError, "must increase"):
            validate_model_values(CORE_LAYERS_MODE, values)

    def test_core_layers_evaluate_through_sequential_field_path(self) -> None:
        """Core Layers must generate a scalar field through the sequential evaluator."""
        result = evaluate_model_field(_field_input())
        self.assertEqual((2, 2, 2), result.field_values.shape)
        self.assertEqual("Fusion Merge", result.visualization_label)

    def test_physical_core_layers_keep_manual_volume_structure(self) -> None:
        """Physical Core Layers must use explicit box volumes per structure."""
        result = evaluate_model_field(_physical_field_input())
        values = result.field_values.reshape(-1)

        np.testing.assert_allclose(values, np.asarray([1.0, 2.0, 0.0, 0.0], dtype=np.float32))

    def test_physical_core_layers_inner_volume_overrides_outer_volume(self) -> None:
        """Inner Core Layer volumes must not be overwritten by later outer boxes."""
        result = evaluate_model_field(_overlap_field_input())
        values = result.field_values.reshape(-1)

        np.testing.assert_allclose(values, np.asarray([1.0, 2.0], dtype=np.float32))

    def test_nested_mode_uses_the_physical_sequential_field_path(self) -> None:
        """Nested Fusion must evaluate every selected volume, not the fallback lattice field."""
        result = evaluate_model_field(replace(_physical_field_input(), mode=FUSION_NESTED_MODE))

        self.assertEqual("Fusion Merge", result.visualization_label)
        self.assertEqual((4, 1, 1), result.field_values.shape)

    def test_physical_core_layers_apply_selected_merge_method(self) -> None:
        """Nested physical volumes must route their boundary through the selected merge method."""
        smooth_value = evaluate_model_field(_nested_transition_field_input("smoothstep")).field_values.item()
        hard_value = evaluate_model_field(_nested_transition_field_input(NO_MERGE_KEY)).field_values.item()

        self.assertGreater(smooth_value, hard_value)
        self.assertLess(smooth_value, 2.0)
        self.assertEqual(1.0, hard_value)

    def test_physical_core_layers_generate_nested_cylinder_and_sphere(self) -> None:
        """Core Layers must support cylindrical and spherical physical volumes."""
        result = evaluate_model_field(_round_volume_field_input())
        values = result.field_values.reshape(-1)

        np.testing.assert_allclose(values, np.asarray([1.0, 2.0, 0.0], dtype=np.float32))

    def test_physical_core_layer_dimensions_use_volume_bounds(self) -> None:
        """Physical Core Layers must not derive dimensions with the old To times two path."""
        values = apply_core_layer_dimensions({"length": 1, "width": 1, "height": 1, "structures": _physical_structures()})

        self.assertEqual(30.0, values["length"])
        self.assertEqual(10.0, values["width"])
        self.assertEqual(10.0, values["height"])

    def test_physical_core_layer_final_generation_uses_point_budget(self) -> None:
        """Physical Core Layers must not return to the unbounded final grid path."""
        values = {**CORE_LAYER_BASE_VALUES, "structures": _physical_structures()}
        settings = resolve_generation_resolution(values, None, None, False)

        self.assertEqual(CORE_LAYER_PHYSICAL_POINT_BUDGET, settings.point_budget)

    def test_legacy_core_layers_keep_final_grid_without_new_budget(self) -> None:
        """Legacy Core Layer boundaries must keep the old final resolution path."""
        values = {**CORE_LAYER_BASE_VALUES, "structures": CORE_LAYER_TEST_STRUCTURES}
        settings = resolve_generation_resolution(values, None, None, False)

        self.assertIsNone(settings.point_budget)

    def test_core_layers_exposes_nothing_merge_method(self) -> None:
        """Core Layers must expose the no-blend merge method."""
        self.assertIn(NO_MERGE_DISPLAY_NAME, merge_method_options())

    def test_merge_options_keep_nothing_last(self) -> None:
        """No-merge must stay below real merge methods in shared selectors."""
        options = merge_method_options()

        self.assertEqual(NO_MERGE_DISPLAY_NAME, options[-1])
        self.assertLess(options.index(WENDLAND_BLEND_DISPLAY_NAME), options.index(NO_MERGE_DISPLAY_NAME))
        self.assertEqual(1, options.count(NO_MERGE_DISPLAY_NAME))

    def test_core_layers_nothing_merge_uses_hard_boundary(self) -> None:
        """Nothing merge must avoid interpolation across the core boundary."""
        result = evaluate_model_field(_nothing_field_input())
        expected = np.asarray([0.0, (2.0 * np.pi) + 10.0], dtype=np.float32).reshape((2, 1, 1))
        np.testing.assert_allclose(result.field_values, expected, rtol=1e-6)

    def test_unknown_merge_method_keeps_smoothstep_fallback(self) -> None:
        """Unknown saved methods must keep the old Smoothstep fallback."""
        self.assertEqual("smoothstep", get_merge_method("old_missing_method").key)

    def test_core_layer_structure_rejects_non_positive_cell(self) -> None:
        """Core layer structures must validate their own unit cell size."""
        values = _field_values()
        values["structures"][0]["cell"] = 0.0
        with self.assertRaisesRegex(ValueError, "Structure 1 cell"):
            validate_model_values(CORE_LAYERS_MODE, values)

    def test_core_layer_structure_thickness_mode_sets_threshold(self) -> None:
        """Structure thickness mode must set a physical threshold per structure."""
        state = _evaluate_merge_structure(
            _thickness_structure(),
            *_regular_field_grids(),
            [1.0, 1.0, 1.0],
            np.ones((3, 3, 3), dtype=bool),
        )
        np.testing.assert_allclose(state.threshold, np.full((3, 3, 3), np.pi, dtype=np.float32), rtol=1e-5)

    def test_core_layers_lives_under_tpms_not_fusion_methods(self) -> None:
        """Core Layers must be a TPMS sub-tab, not a Fusion merge method."""
        self.assertIn(CORE_LAYERS_MODE, SUB_TABS["tpms"])
        self.assertNotIn(CORE_LAYERS_MODE, SUB_TABS["fusion"])
        self.assertNotIn(CORE_LAYERS_MODE, FUSION_METHOD_DEFAULTS)





    def test_core_layers_volume_controls_label_axes_and_size_fields(self) -> None:
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        from ui_components.core_layer_volume_controls import attach_core_structure_volume_controls
        card = QWidget()
        structure = {"layout": QVBoxLayout(card)}
        attach_core_structure_volume_controls([structure])
        grid = structure["layout"].itemAt(0).widget().layout()
        for row, labels, keys in (
            (1, ("X", "Y", "Z"), (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY)),
            (2, ("Length", "Width", "Height"), (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)),
        ):
            for index, (label, key) in enumerate(zip(labels, keys)):
                self.assertEqual(label, grid.itemAtPosition(row, 1 + index * 2).widget().text())
                self.assertIs(structure[key], grid.itemAtPosition(row, 2 + index * 2).widget())

    def test_core_layers_subtract_controls_are_collapsible(self) -> None:
        from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget
        from ui_components.core_layer_volume_controls import attach_core_structure_volume_controls
        card = QWidget()
        structure = {"layout": QVBoxLayout(card)}
        attach_core_structure_volume_controls([structure])
        toggle = structure[CORE_LAYER_SUBTRACT_ENABLED_KEY]
        self.assertIsInstance(toggle, QPushButton)
        self.assertTrue(toggle.isCheckable())
        keys = (CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY, CORE_LAYER_SUBTRACT_CENTER_X_KEY, CORE_LAYER_SUBTRACT_CENTER_Y_KEY, CORE_LAYER_SUBTRACT_CENTER_Z_KEY, CORE_LAYER_SUBTRACT_LENGTH_X_KEY, CORE_LAYER_SUBTRACT_WIDTH_Y_KEY, CORE_LAYER_SUBTRACT_HEIGHT_KEY)
        for checked in (False, True, False):
            toggle.setChecked(checked)
            for key in keys:
                self.assertEqual(not checked, structure[key].isHidden(), key)

    def test_tooltip_style_uses_readable_light_background(self) -> None:
        from PySide6.QtGui import QPalette
        from tooltip_style import apply_tooltip_palette, merge_tooltip_stylesheet, tooltip_popup_stylesheet
        palette = apply_tooltip_palette(QPalette())
        for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
            self.assertEqual("#ffffff", palette.color(group, QPalette.ToolTipBase).name())
            self.assertEqual("#000000", palette.color(group, QPalette.ToolTipText).name())
        for previous in ("QWidget { color: red; }", "QWidget { color: red; } QToolTip { background: black; }"):
            style = merge_tooltip_stylesheet(previous)
            self.assertEqual(1, style.count("QToolTip"))
            self.assertIn("QWidget { color: red; }", style)
            self.assertIn("background-color: #FFFFFF", style)
            self.assertIn("color: #000000", style)
            self.assertNotIn("background: black", style)
        popup = tooltip_popup_stylesheet()
        self.assertIn("QLabel", popup)
        self.assertIn("background-color: #FFFFFF", popup)
        self.assertIn("color: #000000", popup)


    def test_fusion_volume_path_reuses_core_boundary_validation(self) -> None:
        """Fusion physical volumes must retain core boundary validation."""
        values = _core_layer_values([0.8, 0.3])
        values[CORE_LAYER_ENABLED_KEY] = True
        with self.assertRaisesRegex(ValueError, "must increase"):
            validate_model_values("Linear", values)



    def test_fusion_core_ranges_use_the_physical_core_field_path(self) -> None:
        """Fusion Core must evaluate its millimeter ranges without axis fallback."""
        values = _field_values()
        values["structures"] = [
            {"name": "Core", "density": 30, "cell": 5, "range_from": 0.0, "range_to": 4.0, "height_z": 4.0},
            {"name": "Shell", "density": 35, "cell": 5, "range_from": 4.0, "range_to": 10.0, "height_z": 10.0},
        ]
        result = evaluate_model_field(replace(_field_input(), mode="Fusion", values=values))

        self.assertEqual("Fusion Merge", result.visualization_label)


def _core_layer_values(boundaries: list[float]) -> dict[str, object]:
    return {
        **CORE_LAYER_BASE_VALUES,
        "structures": CORE_LAYER_TEST_STRUCTURES,
        "merge_regions": [{"method": "smoothstep", "boundary_position": value} for value in boundaries],
    }


def _field_input() -> FieldEvaluationInput:
    grid = _field_grid()
    return FieldEvaluationInput(**_field_input_kwargs(grid))


def _nothing_field_input() -> FieldEvaluationInput:
    grid = np.asarray([0.0, 1.0], dtype=np.float32).reshape((2, 1, 1))
    return FieldEvaluationInput(**_nothing_field_input_kwargs(grid))


def _nothing_field_input_kwargs(grid: np.ndarray) -> dict[str, object]:
    kwargs = _field_input_kwargs(grid)
    kwargs["values"] = _nothing_field_values()
    return kwargs


def _physical_field_input() -> FieldEvaluationInput:
    real_x = np.asarray([2.0, 25.0, 5.0, 35.0], dtype=np.float32).reshape((4, 1, 1))
    real_y = np.full_like(real_x, 5.0)
    real_z = np.full_like(real_x, 5.0)
    phase = np.zeros_like(real_x)
    return FieldEvaluationInput(
        mode=CORE_LAYERS_MODE,
        values={**_field_values(), "structures": _physical_structures()},
        lattice_family="fusion",
        lattice_eval=lambda name, x, _y, _z: x,
        eval_x_grid=phase,
        eval_y_grid=phase,
        eval_z_grid=phase,
        eval_real_x=real_x,
        eval_real_y=real_y,
        eval_real_z=real_z,
        real_x=real_x,
        real_y=real_y,
        real_z=real_z,
        lengths=[40.0, 20.0, 10.0],
        mask=np.ones(real_x.shape, dtype=bool),
    )


def _overlap_field_input() -> FieldEvaluationInput:
    real_x = np.asarray([0.0, 4.5], dtype=np.float32).reshape((2, 1, 1))
    real_y = np.zeros_like(real_x)
    real_z = np.zeros_like(real_x)
    phase = np.zeros_like(real_x)
    return FieldEvaluationInput(
        mode=CORE_LAYERS_MODE,
        values={**_field_values(), "structures": _overlap_structures()},
        lattice_family="fusion",
        lattice_eval=lambda name, x, _y, _z: x,
        eval_x_grid=phase,
        eval_y_grid=phase,
        eval_z_grid=phase,
        eval_real_x=real_x,
        eval_real_y=real_y,
        eval_real_z=real_z,
        real_x=real_x,
        real_y=real_y,
        real_z=real_z,
        lengths=[10.0, 10.0, 10.0],
        mask=np.ones(real_x.shape, dtype=bool),
    )


def _nested_transition_field_input(method: str) -> FieldEvaluationInput:
    base = _overlap_field_input()
    point = np.asarray([2.3], dtype=np.float32).reshape((1, 1, 1))
    values = {**base.values, "merge_regions": [{"method": method}]}
    return replace(
        base, values=values, eval_real_x=point, real_x=point,
        eval_real_y=np.zeros_like(point), real_y=np.zeros_like(point),
        eval_real_z=np.zeros_like(point), real_z=np.zeros_like(point),
        eval_x_grid=np.zeros_like(point), eval_y_grid=np.zeros_like(point), eval_z_grid=np.zeros_like(point),
        mask=np.ones_like(point, dtype=bool),
    )


def _round_volume_field_input() -> FieldEvaluationInput:
    real_x = np.asarray([0.0, 3.0, 6.0], dtype=np.float32).reshape((3, 1, 1))
    real_y = np.zeros_like(real_x)
    real_z = np.zeros_like(real_x)
    phase = np.zeros_like(real_x)
    return FieldEvaluationInput(
        mode=CORE_LAYERS_MODE,
        values={**_field_values(), "structures": _round_volume_structures()},
        lattice_family="fusion",
        lattice_eval=lambda name, x, _y, _z: x,
        eval_x_grid=phase,
        eval_y_grid=phase,
        eval_z_grid=phase,
        eval_real_x=real_x,
        eval_real_y=real_y,
        eval_real_z=real_z,
        real_x=real_x,
        real_y=real_y,
        real_z=real_z,
        lengths=[12.0, 12.0, 12.0],
        mask=np.ones(real_x.shape, dtype=bool),
    )


def _field_input_kwargs(grid: np.ndarray) -> dict[str, object]:
    return {
        "mode": CORE_LAYERS_MODE,
        "values": _field_values(),
        "lattice_family": "fusion",
        "lattice_eval": lambda name, x, _y, _z: x,
        "lengths": [1.0, 1.0, 1.0],
        "mask": np.ones(grid.shape, dtype=bool),
        **_field_grid_kwargs(grid),
    }


def _field_grid_kwargs(grid: np.ndarray) -> dict[str, np.ndarray]:
    return {
        key: grid
        for key in (
            "eval_x_grid", "eval_y_grid", "eval_z_grid",
            "eval_real_x", "eval_real_y", "eval_real_z",
            "real_x", "real_y", "real_z",
        )
    }


def _field_grid() -> np.ndarray:
    return np.linspace(0.0, 1.0, 8, dtype=np.float32).reshape((2, 2, 2))


def _alias_grids() -> tuple[np.ndarray, np.ndarray, np.ndarray, list[float]]:
    grid = np.asarray([5.0], dtype=np.float32)
    return grid, grid, grid, [10.0, 10.0, 10.0]


def _field_values() -> dict[str, object]:
    return {
        **_core_layer_values([0.4]),
        "tpms": CORE_LAYERS_MODE,
        "merge_axis": CORE_LAYER_BOX_SHELL,
        "structures": [
            {"name": "Core", "family": "tpms", "tpms": "Gyroid", "density": 30, "cell": 1.0},
            {"name": "Shell", "family": "tpms", "tpms": "Schwarz P", "density": 35, "cell": 1.0},
        ],
        "merge_regions": [{"method": "smoothstep", "boundary_position": 0.4}],
    }


def _nothing_field_values() -> dict[str, object]:
    values = _field_values()
    values["merge_axis"] = "X"
    values["structures"] = _nothing_structures()
    values["merge_regions"] = [{"method": NO_MERGE_KEY, "boundary_position": 0.5}]
    return values


def _nothing_structures() -> list[dict[str, object]]:
    return [
        {"name": "Core", "family": "tpms", "density": 30, "cell": 1.0, "custom_enabled": True, "custom_equation": "x"},
        {"name": "Shell", "family": "tpms", "density": 30, "cell": 1.0, "custom_enabled": True, "custom_equation": "x + 10"},
    ]


def _physical_structures() -> list[dict[str, object]]:
    return [
        _physical_structure("Core", "x * 0 + 1", 5.0, 5.0, 5.0, 10.0, 10.0, 10.0),
        _physical_structure("Shell", "x * 0 + 2", 20.0, 5.0, 5.0, 20.0, 10.0, 10.0),
    ]


def _overlap_structures() -> list[dict[str, object]]:
    return [
        _physical_structure("Inner", "x * 0 + 1", 0.0, 0.0, 0.0, 5.0, 5.0, 10.0),
        _physical_structure("Outer", "x * 0 + 2", 0.0, 0.0, 0.0, 10.0, 10.0, 10.0),
    ]


def _round_volume_structures() -> list[dict[str, object]]:
    outer = _physical_structure("Cylinder", "x * 0 + 2", 0.0, 0.0, 0.0, 10.0, 10.0, 8.0)
    inner = _physical_structure("Sphere", "x * 0 + 1", 0.0, 0.0, 0.0, 4.0, 4.0, 4.0)
    outer[CORE_LAYER_VOLUME_SHAPE_KEY] = CORE_LAYER_VOLUME_CYLINDER
    inner[CORE_LAYER_VOLUME_SHAPE_KEY] = CORE_LAYER_VOLUME_SPHERE
    inner[CORE_LAYER_SUBTRACT_ENABLED_KEY] = False
    return [inner, outer]


def _physical_structure(name: str, equation: str, cx: float, cy: float, cz: float, lx: float, ly: float, lz: float) -> dict[str, object]:
    return {
        "name": name,
        "family": "tpms",
        "density": 30,
        "cell": 1.0,
        "custom_enabled": True,
        "custom_equation": equation,
        CORE_LAYER_CENTER_X_KEY: cx,
        CORE_LAYER_CENTER_Y_KEY: cy,
        CORE_LAYER_CENTER_Z_KEY: cz,
        CORE_LAYER_LENGTH_X_KEY: lx,
        CORE_LAYER_WIDTH_Y_KEY: ly,
        CORE_LAYER_HEIGHT_KEY: lz,
        CORE_LAYER_VOLUME_SHAPE_KEY: "Box",
        CORE_LAYER_SUBTRACT_ENABLED_KEY: name == "Core",
        CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY: "Box",
        CORE_LAYER_SUBTRACT_CENTER_X_KEY: 5.0,
        CORE_LAYER_SUBTRACT_CENTER_Y_KEY: 5.0,
        CORE_LAYER_SUBTRACT_CENTER_Z_KEY: 5.0,
        CORE_LAYER_SUBTRACT_LENGTH_X_KEY: 2.0,
        CORE_LAYER_SUBTRACT_WIDTH_Y_KEY: 2.0,
        CORE_LAYER_SUBTRACT_HEIGHT_KEY: 2.0,
    }


def _regular_field_grids() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    axis = np.linspace(0.0, 1.0, 3, dtype=np.float32)
    real_x, real_y, real_z = np.meshgrid(axis, axis, axis, indexing="ij")
    return real_x, real_y, real_z, real_x, real_y, real_z


def _thickness_structure() -> dict[str, object]:
    return {
        "name": "Core",
        "family": "tpms",
        "cell": 1.0,
        THICKNESS_CONTROL_MODE_KEY: THICKNESS_CONTROL_MODE,
        FIELD_THICKNESS_KEY: 1.0,
        "custom_enabled": True,
        "custom_equation": "x",
    }


if __name__ == "__main__":
    unittest.main()


def test_core_layers_page_does_not_create_top_cell_input(window):
    window.switch_main_tab("fusion")
    window.switch_sub_tab(CORE_LAYERS_MODE)
    assert f"{CORE_LAYERS_MODE}_cell" not in window.inputs
    state = window._sequential_mode_state(CORE_LAYERS_MODE)
    structures = getattr(window, state["structure_widgets_attr"])
    assert structures
    assert all(CORE_LAYER_HEIGHT_KEY in structure for structure in structures)
    values = window._collect_mode_values(CORE_LAYERS_MODE)
    assert values["cell"] > 0
    assert len(values["structures"]) == len(structures)


def test_core_layers_live_preview_does_not_require_old_cell_input(window):
    window.switch_main_tab("fusion")
    window.switch_sub_tab(CORE_LAYERS_MODE)
    assert f"{CORE_LAYERS_MODE}_cell" not in window.inputs
    state = window._sequential_mode_state(CORE_LAYERS_MODE)
    structures = getattr(window, state["structure_widgets_attr"])
    assert structures
    assert all(CORE_LAYER_HEIGHT_KEY in structure for structure in structures)
    values = window._collect_mode_values(CORE_LAYERS_MODE)
    assert values["cell"] > 0
    assert len(values["structures"]) == len(structures)


def test_core_layers_page_uses_volume_controls_not_global_z(window):
    window.switch_main_tab("fusion")
    window.switch_sub_tab(CORE_LAYERS_MODE)
    assert f"{CORE_LAYERS_MODE}_cell" not in window.inputs
    state = window._sequential_mode_state(CORE_LAYERS_MODE)
    structures = getattr(window, state["structure_widgets_attr"])
    assert structures
    assert all(CORE_LAYER_HEIGHT_KEY in structure for structure in structures)
    values = window._collect_mode_values(CORE_LAYERS_MODE)
    assert values["cell"] > 0
    assert len(values["structures"]) == len(structures)


def test_core_layers_state_does_not_read_old_cell_input(window):
    from services.core_layer_cell_size import core_layer_grid_cell_size
    window.switch_main_tab("fusion")
    window.switch_sub_tab(CORE_LAYERS_MODE)
    state = window._sequential_mode_state(CORE_LAYERS_MODE)
    structures = getattr(window, state["structure_widgets_attr"])
    for index, structure in enumerate(structures):
        structure["cell"].setText(str(index + 2))
        structure[CORE_LAYER_HEIGHT_KEY].setText(str(4 + index))
    values = window._collect_mode_values(CORE_LAYERS_MODE)
    assert values["cell"] == core_layer_grid_cell_size(values["structures"])
    assert [item[CORE_LAYER_HEIGHT_KEY] for item in values["structures"]] == [4 + index for index in range(len(structures))]


def test_core_layers_state_does_not_apply_global_z_height(window):
    from services.core_layer_cell_size import core_layer_grid_cell_size
    window.switch_main_tab("fusion")
    window.switch_sub_tab(CORE_LAYERS_MODE)
    state = window._sequential_mode_state(CORE_LAYERS_MODE)
    structures = getattr(window, state["structure_widgets_attr"])
    for index, structure in enumerate(structures):
        structure["cell"].setText(str(index + 2))
        structure[CORE_LAYER_HEIGHT_KEY].setText(str(4 + index))
    values = window._collect_mode_values(CORE_LAYERS_MODE)
    assert values["cell"] == core_layer_grid_cell_size(values["structures"])
    assert [item[CORE_LAYER_HEIGHT_KEY] for item in values["structures"]] == [4 + index for index in range(len(structures))]


def test_fusion_collection_always_selects_automatic_z_stack(window):
    from services.model_service_constants import CORE_LAYER_COORDINATES_ENABLED_KEY
    window.switch_main_tab("fusion")
    mode = window.current_mode
    assert window._collect_mode_values(mode)[CORE_LAYER_COORDINATES_ENABLED_KEY] is False
    window.switch_sub_tab(CORE_LAYERS_MODE)
    assert window._collect_mode_values(CORE_LAYERS_MODE)[CORE_LAYER_COORDINATES_ENABLED_KEY] is True


def test_nested_fusion_collection_marks_nested_arrangement(window):
    from services.fusion_mode_constants import FUSION_NESTED_MODE, FUSION_ARRANGEMENT_NESTED
    window.switch_main_tab("fusion")
    window.switch_sub_tab(FUSION_NESTED_MODE)
    assert window._collect_mode_values(FUSION_NESTED_MODE)[FUSION_ARRANGEMENT_KEY] == FUSION_ARRANGEMENT_NESTED
