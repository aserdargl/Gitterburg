from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from services.core_layer_geometry import apply_core_layer_dimensions
from services.core_layer_z_stack import apply_core_layer_z_stack
from services.model_field_evaluator import FieldEvaluationInput, evaluate_model_field
from services.merge_methods.no_merge_constants import NO_MERGE_KEY
from services.model_service_fields import _build_sequential_merge
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_COORDINATES_ENABLED_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
)
from services.fusion_mode_constants import (
    FUSION_ARRANGEMENT_KEY,
    FUSION_ARRANGEMENT_NESTED,
    FUSION_NESTED_DEFAULT_MERGE_DISPLAY,
    FUSION_NESTED_MERGE_AXIS,
)
from services.merge_methods import get_merge_method


class CoreLayerZStackTest(unittest.TestCase):
    """Regression tests for Coordinate Off automatic Z placement."""

    def test_coordinate_off_stacks_structures_without_overlap(self) -> None:
        """Each structure must start where the previous structure ends on Z."""
        values = apply_core_layer_z_stack(_values(False))

        self.assertEqual([2.0, 7.0], _centers(values, CORE_LAYER_CENTER_Z_KEY))
        self.assertEqual([4.0, 4.0], _centers(values, CORE_LAYER_CENTER_X_KEY))
        self.assertEqual([4.0, 4.0], _centers(values, CORE_LAYER_CENTER_Y_KEY))

    def test_coordinate_off_uses_cumulative_z_bounds_without_intersection(self) -> None:
        """Every structure must begin at the exact top bound of its predecessor."""
        values = _values(False, (4.0, 6.0, 3.0))

        stacked = apply_core_layer_z_stack(values)

        self.assertEqual([(0.0, 4.0), (4.0, 10.0), (10.0, 13.0)], _z_bounds(stacked))

    def test_coordinate_off_does_not_mutate_collected_ui_values(self) -> None:
        """Automatic placement must leave the collected input state reusable."""
        source = _values(False)

        apply_core_layer_z_stack(source)

        self.assertEqual([99.0, 99.0], _centers(source, CORE_LAYER_CENTER_Z_KEY))

    def test_coordinate_on_keeps_explicit_centers(self) -> None:
        """Coordinate On must not be replaced by automatic placement."""
        values = apply_core_layer_z_stack(_values(True))

        self.assertEqual([99.0, 99.0], _centers(values, CORE_LAYER_CENTER_Z_KEY))

    def test_stacked_dimensions_cover_the_full_z_chain(self) -> None:
        """Generation dimensions must include every automatically stacked object."""
        values = apply_core_layer_dimensions(apply_core_layer_z_stack(_values(False)))

        self.assertEqual(10.0, values["height"])

    def test_stacked_dimensions_keep_every_volume_inside_the_xy_grid(self) -> None:
        """Automatic alignment must not clip half of each volume outside the grid."""
        values = apply_core_layer_dimensions(apply_core_layer_z_stack(_values(False)))

        self.assertEqual(8.0, values["length"])
        self.assertEqual(8.0, values["width"])
        self.assertEqual([4.0, 4.0], _centers(values, CORE_LAYER_CENTER_X_KEY))

    def test_automatic_stack_uses_exact_entered_dimensions(self) -> None:
        """Fusion must not enlarge dimensions with a hidden fallback size."""
        values = _values(False, (10.0, 4.0))
        values["structures"][0].update({CORE_LAYER_LENGTH_X_KEY: 8.0, CORE_LAYER_WIDTH_Y_KEY: 6.0})
        values["structures"][1].update({CORE_LAYER_LENGTH_X_KEY: 12.0, CORE_LAYER_WIDTH_Y_KEY: 9.0})

        stacked = apply_core_layer_dimensions(apply_core_layer_z_stack(values))

        self.assertEqual((12.0, 9.0, 14.0), (stacked["length"], stacked["width"], stacked["height"]))
        self.assertEqual([(0.0, 10.0), (10.0, 14.0)], _z_bounds(stacked))

    def test_nested_arrangement_centers_every_structure_without_z_stack(self) -> None:
        """Nested Fusion must place structures in the same volume center."""
        values = _values(False, (10.0, 4.0))
        values[FUSION_ARRANGEMENT_KEY] = FUSION_ARRANGEMENT_NESTED
        values["structures"][0].update({CORE_LAYER_LENGTH_X_KEY: 12.0, CORE_LAYER_WIDTH_Y_KEY: 8.0})
        values["structures"][1].update({CORE_LAYER_LENGTH_X_KEY: 6.0, CORE_LAYER_WIDTH_Y_KEY: 4.0})

        nested = apply_core_layer_dimensions(apply_core_layer_z_stack(values))

        self.assertEqual((18.0, 12.0, 10.0), (nested["length"], nested["width"], nested["height"]))
        self.assertEqual([12.0, 18.0], [item[CORE_LAYER_LENGTH_X_KEY] for item in nested["structures"]])
        self.assertEqual([8.0, 12.0], [item[CORE_LAYER_WIDTH_Y_KEY] for item in nested["structures"]])
        self.assertEqual([10.0, 4.0], [item[CORE_LAYER_HEIGHT_KEY] for item in nested["structures"]])
        self.assertEqual([5.0, 2.0], _centers(nested, CORE_LAYER_CENTER_Z_KEY))
        self.assertEqual([9.0, 9.0], _centers(nested, CORE_LAYER_CENTER_X_KEY))

    def test_nested_sizes_are_incremental_and_final_dimensions_are_summed(self) -> None:
        """A 10 mm core plus a 5 mm layer must produce a 15 mm final volume."""
        values = _values(False, (10.0, 5.0))
        values[FUSION_ARRANGEMENT_KEY] = FUSION_ARRANGEMENT_NESTED
        for structure, size in zip(values["structures"], (10.0, 5.0)):
            structure.update({CORE_LAYER_LENGTH_X_KEY: size, CORE_LAYER_WIDTH_Y_KEY: size})

        nested = apply_core_layer_dimensions(apply_core_layer_z_stack(values))

        self.assertEqual((15.0, 15.0, 10.0), (nested["length"], nested["width"], nested["height"]))
        self.assertEqual([10.0, 15.0], [item[CORE_LAYER_LENGTH_X_KEY] for item in nested["structures"]])

    def test_nested_legacy_sphere_becomes_xy_cylinder(self) -> None:
        """Nested must not restore a sphere that expands through Z."""
        values = _values(False)
        values[FUSION_ARRANGEMENT_KEY] = FUSION_ARRANGEMENT_NESTED
        values["structures"][0][CORE_LAYER_VOLUME_SHAPE_KEY] = CORE_LAYER_VOLUME_SPHERE

        nested = apply_core_layer_z_stack(values)

        self.assertEqual(CORE_LAYER_VOLUME_CYLINDER, nested["structures"][0][CORE_LAYER_VOLUME_SHAPE_KEY])

    def test_model_service_cannot_restore_the_old_overlap_path(self) -> None:
        """Every core-enabled generation must apply stacking before dimensions."""
        from services import model_service
        calls = []
        values = _selected_structures()
        values[CORE_LAYER_ENABLED_KEY] = True
        stop = RuntimeError("context boundary")
        def stacked(data):
            calls.append("stack")
            return apply_core_layer_z_stack(data)
        def dimensions(data):
            self.assertEqual([2.0, 7.0], _centers(data, CORE_LAYER_CENTER_Z_KEY))
            calls.append("dimensions")
            return data
        with patch.object(model_service, "apply_core_layer_z_stack", side_effect=stacked), \
                patch.object(model_service, "apply_core_layer_dimensions", side_effect=dimensions), \
                patch.object(model_service, "_validate_values"), \
                patch.object(model_service, "build_model_generation_context", side_effect=stop):
            with self.assertRaisesRegex(RuntimeError, "context boundary"):
                model_service.generate_model("Fusion", values)
        self.assertEqual(["stack", "dimensions"], calls)

    def test_coordinate_off_uses_each_selected_tpms_only_inside_its_z_volume(self) -> None:
        """Stacked Fusion must assign each selected TPMS field to its own Z interval."""
        structures = apply_core_layer_z_stack(_selected_structures())["structures"]
        phase, real_x, real_y, real_z = _selected_field_grids()
        with patch("services.model_service_fields.tpms_library", side_effect=_selected_field), \
                patch("services.model_service_fields._structure_threshold", return_value=0.5):
            result = _stacked_merge_result(structures, phase, real_x, real_y, real_z)

        np.testing.assert_allclose(result[0].reshape(-1), np.asarray([1.0, 2.0]))

    def test_coordinate_off_applies_selected_merge_at_z_contact(self) -> None:
        """Automatic Z stacking must not bypass the selected Fusion merge method."""
        structures = apply_core_layer_z_stack(_selected_structures())["structures"]
        phase = np.zeros((1, 1, 1), dtype=np.float32)
        real_z = np.full_like(phase, 4.0)
        with patch("services.model_service_fields.tpms_library", side_effect=_selected_field), \
                patch("services.model_service_fields._structure_threshold", return_value=0.5):
            smooth = _stacked_merge_result(structures, phase, phase + 5.0, phase + 5.0, real_z, "smoothstep")
            hard = _stacked_merge_result(structures, phase, phase + 5.0, phase + 5.0, real_z, NO_MERGE_KEY)

        self.assertNotEqual(smooth[0].item(), hard[0].item())

    def test_nested_mode_evaluates_each_selected_structure(self) -> None:
        """Nested must not fall back to the standard single-structure field path."""
        values = _selected_structures()
        values[FUSION_ARRANGEMENT_KEY] = FUSION_ARRANGEMENT_NESTED
        values["merge_regions"] = [{"method": NO_MERGE_KEY}]
        values = apply_core_layer_z_stack(values)
        phase = np.zeros((2, 1, 1), dtype=np.float32)
        real_x = np.asarray([8.0, 14.0], dtype=np.float32).reshape((2, 1, 1))
        real_z = np.full_like(real_x, 2.0)
        input_data = FieldEvaluationInput(
            mode="Nested", values=values, lattice_family="fusion",
            lattice_eval=lambda *_args: phase,
            eval_x_grid=phase, eval_y_grid=phase, eval_z_grid=phase,
            eval_real_x=real_x, eval_real_y=phase + 8.0, eval_real_z=real_z,
            real_x=real_x, real_y=phase + 8.0, real_z=real_z,
            lengths=[16.0, 16.0, 4.0], mask=np.ones_like(phase, dtype=bool),
        )
        with patch("services.model_service_fields.tpms_library", side_effect=_selected_field), \
                patch("services.model_service_fields._structure_threshold", return_value=0.5):
            result = evaluate_model_field(input_data)

        np.testing.assert_allclose(result.field_values.reshape(-1), np.asarray([1.0, 2.0]))

    def test_nested_masking_default_switches_at_inner_volume_boundary(self) -> None:
        """Nested default masking must keep 10 mm inner and 5 mm outer layers separate."""
        values = _selected_structures()
        values[FUSION_ARRANGEMENT_KEY] = FUSION_ARRANGEMENT_NESTED
        values["merge_regions"] = [{"method": get_merge_method(FUSION_NESTED_DEFAULT_MERGE_DISPLAY).key}]
        values = apply_core_layer_z_stack(values)
        phase = np.zeros((2, 1, 1), dtype=np.float32)
        real_x = np.asarray([8.0, 14.0], dtype=np.float32).reshape((2, 1, 1))
        real_z = np.full_like(real_x, 2.0)
        input_data = FieldEvaluationInput(
            mode="Nested", values=values, lattice_family="fusion",
            lattice_eval=lambda *_args: phase,
            eval_x_grid=phase, eval_y_grid=phase, eval_z_grid=phase,
            eval_real_x=real_x, eval_real_y=phase + 8.0, eval_real_z=real_z,
            real_x=real_x, real_y=phase + 8.0, real_z=real_z,
            lengths=[16.0, 16.0, 4.0], mask=np.ones_like(phase, dtype=bool),
        )
        with patch("services.model_service_fields.tpms_library", side_effect=_selected_field), \
                patch("services.model_service_fields._structure_threshold", return_value=0.5):
            result = evaluate_model_field(input_data)

        np.testing.assert_allclose(result.field_values.reshape(-1), np.asarray([1.0, 2.0]))

    def test_nested_height_uses_outer_field_above_shorter_inner_object(self) -> None:
        """Different heights must not restore the inner field outside its Z volume."""
        values = _selected_structures()
        values[FUSION_ARRANGEMENT_KEY] = FUSION_ARRANGEMENT_NESTED
        values["merge_regions"] = [{"method": NO_MERGE_KEY}]
        values = apply_core_layer_z_stack(values)
        phase = np.zeros((1, 1, 1), dtype=np.float32)
        real_x = phase + 8.0
        real_z = phase + 5.0
        input_data = FieldEvaluationInput(
            mode="Nested", values=values, lattice_family="fusion",
            lattice_eval=lambda *_args: phase,
            eval_x_grid=phase, eval_y_grid=phase, eval_z_grid=phase,
            eval_real_x=real_x, eval_real_y=real_x, eval_real_z=real_z,
            real_x=real_x, real_y=real_x, real_z=real_z,
            lengths=[16.0, 16.0, 6.0], mask=np.ones_like(phase, dtype=bool),
        )
        with patch("services.model_service_fields.tpms_library", side_effect=_selected_field), \
                patch("services.model_service_fields._structure_threshold", return_value=0.5):
            result = evaluate_model_field(input_data)

        self.assertEqual(2.0, result.field_values.item())

    def test_nested_applies_selected_merge_at_top_contact(self) -> None:
        """Nested must merge at Z contacts instead of limiting transitions to XY."""
        values = _selected_structures()
        values[FUSION_ARRANGEMENT_KEY] = FUSION_ARRANGEMENT_NESTED
        structures = apply_core_layer_z_stack(values)["structures"]
        phase = np.zeros((1, 1, 1), dtype=np.float32)
        real_x = phase + 8.0
        real_z = phase + 4.0
        with patch("services.model_service_fields.tpms_library", side_effect=_selected_field), \
                patch("services.model_service_fields._structure_threshold", return_value=0.5):
            smooth = _nested_merge_result(structures, phase, real_x, real_z, "smoothstep")
            hard = _nested_merge_result(structures, phase, real_x, real_z, NO_MERGE_KEY)

        self.assertNotEqual(smooth[0].item(), hard[0].item())


def _values(coordinates_enabled: bool, heights: tuple[float, ...] = (4.0, 6.0)) -> dict:
    return {
        CORE_LAYER_COORDINATES_ENABLED_KEY: coordinates_enabled,
        "structures": [_structure(height) for height in heights],
    }


def _structure(height: float) -> dict:
    return {
        CORE_LAYER_CENTER_X_KEY: 8.0,
        CORE_LAYER_CENTER_Y_KEY: 9.0,
        CORE_LAYER_CENTER_Z_KEY: 99.0,
        CORE_LAYER_LENGTH_X_KEY: 8.0,
        CORE_LAYER_WIDTH_Y_KEY: 8.0,
        CORE_LAYER_HEIGHT_KEY: height,
    }


def _selected_structures() -> dict:
    values = _values(False)
    values["structures"][0].update({"name": "First", "family": "tpms", "tpms": "Gyroid", "density": 30})
    values["structures"][1].update({"name": "Second", "family": "tpms", "tpms": "Schwarz P", "density": 30})
    return values


def _selected_field(name: str, x_grid: np.ndarray, _y_grid: np.ndarray, _z_grid: np.ndarray) -> np.ndarray:
    return np.full_like(x_grid, 1.0 if name == "Gyroid" else 2.0)


def _selected_field_grids() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    real_z = np.asarray([1.0, 5.0], dtype=np.float32).reshape((2, 1, 1))
    phase = np.zeros_like(real_z)
    return phase, np.full_like(real_z, 5.0), np.full_like(real_z, 5.0), real_z


def _stacked_merge_result(structures, phase, real_x, real_y, real_z, method: str = "smoothstep"):
    return _build_sequential_merge(
        "Fusion", structures, [{"method": method}], "Z", phase, phase, phase,
        real_x, real_y, real_z, [10.0, 10.0, 10.0], np.ones_like(real_z, dtype=bool), False,
    )


def _nested_merge_result(structures, phase, real_x, real_z, method: str):
    return _build_sequential_merge(
        "Nested", structures, [{"method": method}], FUSION_NESTED_MERGE_AXIS,
        phase, phase, phase, real_x, real_x, real_z, [16.0, 16.0, 6.0],
        np.ones_like(real_z, dtype=bool), False, FUSION_ARRANGEMENT_NESTED,
    )


def _centers(values: dict, key: str) -> list[float]:
    return [structure[key] for structure in values["structures"]]


def _z_bounds(values: dict) -> list[tuple[float, float]]:
    return [
        (item[CORE_LAYER_CENTER_Z_KEY] - item[CORE_LAYER_HEIGHT_KEY] / 2.0,
         item[CORE_LAYER_CENTER_Z_KEY] + item[CORE_LAYER_HEIGHT_KEY] / 2.0)
        for item in values["structures"]
    ]


if __name__ == "__main__":
    unittest.main()
