from __future__ import annotations

import unittest
from unittest.mock import patch

from services.model_generation_settings import resolve_generation_resolution
from constants import (
    PREVIEW_STREAMED_GENERATION_SLAB_TARGET_VOXELS,
)
from services.model_service import _requested_streaming, _slab_target_voxels, generate_model
from services.model_service_constants import (
    CORE_LAYER_COORDINATES_ENABLED_KEY,
    PREVIEW_MEMORY_OPTIMIZED_KEY,
    STREAMED_GENERATION_REQUESTED_KEY,
)


class ModelGenerationSettingsTest(unittest.TestCase):
    """Regression tests for generation mesh and budget resolution."""

    def test_preview_uses_preview_spacing_without_default_budget(self) -> None:
        """Preview requests must not add a hidden point-budget cap."""
        settings = resolve_generation_resolution({"mesh": 0.05}, None, None, True)
        self.assertEqual(20, settings.mesh_points)
        self.assertAlmostEqual(0.05 / 0.55, settings.mesh_spacing_mm)
        self.assertIsNone(settings.point_budget)

    def test_manual_one_micron_mesh_stays_unbounded(self) -> None:
        """Manual 0.001 mm mesh must not be silently reduced by a default budget."""
        settings = resolve_generation_resolution({"mesh": 0.001}, None, None, False)
        self.assertEqual(1000, settings.mesh_points)
        self.assertEqual(0.001, settings.mesh_spacing_mm)
        self.assertIsNone(settings.point_budget)

    def test_override_keeps_explicit_mesh_value(self) -> None:
        """Explicit mesh override must not be reduced again for preview."""
        settings = resolve_generation_resolution({"mesh": 0.05}, 14, 50_000, True)
        self.assertEqual(14, settings.mesh_points)
        self.assertIsNone(settings.mesh_spacing_mm)
        self.assertEqual(50_000, settings.point_budget)

    def test_wall_layers_cap_point_budget(self) -> None:
        """Wall layers must cap high point budgets to the memory guard."""
        settings = resolve_generation_resolution({"mesh": 0.05, "wall_layers_enabled": True}, None, 2_000_000, False)
        self.assertEqual(900_000, settings.point_budget)

    def test_no_default_budget_cap_when_user_sets_mesh(self) -> None:
        """User mesh spacing must not be silently reduced by a default budget."""
        settings = resolve_generation_resolution({"mesh": 0.001}, None, None, False)
        self.assertEqual(1000, settings.mesh_points)
        self.assertEqual(0.001, settings.mesh_spacing_mm)
        self.assertIsNone(settings.point_budget)

    def test_removed_preserve_flag_cannot_restore_full_preview_mesh(self) -> None:
        """A stale preserve flag must not restore exact-quality Preview geometry."""
        values = {"mesh": 0.07, "preview_preserve_mesh_spacing": True}
        settings = resolve_generation_resolution(values, None, 350_000, True)
        self.assertAlmostEqual(0.07 / 0.55, settings.mesh_spacing_mm)
        self.assertEqual(350_000, settings.point_budget)

    def test_unsafe_browser_partition_keeps_memory_guard(self) -> None:
        """A request with too many partitions must keep the memory guard."""
        values = _browser_values(100.0, 0.07)
        self.assertTrue(_requested_streaming(values, 0.07, 350_000))
        _assert_lazy_bounded_plan(self, values, 350_000)

    def test_optimized_preview_uses_smaller_streaming_slab_target(self) -> None:
        """Preview slabs must target two million voxels without changing Generate."""
        preview = {PREVIEW_MEMORY_OPTIMIZED_KEY: True}
        self.assertEqual(
            PREVIEW_STREAMED_GENERATION_SLAB_TARGET_VOXELS,
            _slab_target_voxels(preview),
        )
        with patch(
            "services.model_service.current_generation_target_voxels",
            return_value=32_000_000,
        ):
            self.assertEqual(32_000_000, _slab_target_voxels({}))

    def test_preview_does_not_enable_chunked_mode(self) -> None:
        """Preview quality and memory flags must not override the toggle."""
        self.assertFalse(
            _requested_streaming({}, None, None, is_preview=True),
        )
        self.assertFalse(_requested_streaming(
            {PREVIEW_MEMORY_OPTIMIZED_KEY: True}, None, None,
        ))

    def test_small_preview_uses_streamed_generator(self) -> None:
        """A small P request must still enter adaptive XYZ generation."""
        marker = object()
        values = _browser_values(6.0, 0.5)
        with patch("services.model_service.generate_model_streamed", return_value=marker) as streamed:
            result = generate_model("Normal", values, is_preview=True)
        self.assertIs(marker, result)
        streamed.assert_called_once()

    def test_preview_streams_between_preview_and_generate_thresholds(self) -> None:
        """A model above the low-RAM threshold must stream in both UI paths."""
        values = _browser_values(129.0, 1.0)
        preview_target = _slab_target_voxels({PREVIEW_MEMORY_OPTIMIZED_KEY: True})
        generate_target = _slab_target_voxels({})
        self.assertTrue(_requested_streaming(values, 1.0, None, preview_target))
        self.assertTrue(_requested_streaming(values, 1.0, None, generate_target))

    def test_large_generate_does_not_enable_chunked_mode(self) -> None:
        """Large grids must not override the toggle."""
        values = _browser_values(129.0, 1.0)
        values.pop(STREAMED_GENERATION_REQUESTED_KEY)

        self.assertFalse(_requested_streaming(
            values,
            1.0,
            None,
            2_000_000,
        ))

    def test_browser_preview_streams_with_coarse_spacing(self) -> None:
        """The slab route must use centrally coarsened Preview geometry."""
        from services.model_service import _generate_model

        marker = object()
        with patch("services.model_service.generate_model_streamed", return_value=marker) as streamed:
            result = _generate_model(
                "Normal",
                _browser_values(100.0, 0.07),
                point_budget=350_000,
                is_preview=True,
            )
        self.assertIs(marker, result)
        self.assertAlmostEqual(0.07 / 0.55, streamed.call_args.args[3].mesh_spacing_mm)

    def test_browser_unsafe_plane_keeps_memory_guard(self) -> None:
        """An impossible in-plane request must retain the bounded fallback."""
        values = _browser_values(100.0, 0.001)
        self.assertTrue(_requested_streaming(values, 0.001, 350_000))
        _assert_lazy_bounded_plan(self, values, 350_000)

    def test_fusion_final_mesh_spacing_is_not_silently_capped(self) -> None:
        """Automatic Fusion volumes must honor the requested final mesh spacing."""
        values = {
            "mesh": 0.05,
            CORE_LAYER_COORDINATES_ENABLED_KEY: False,
            "structures": [_physical_volume()],
        }
        settings = resolve_generation_resolution(values, None, None, False)

        self.assertIsNone(settings.point_budget)


def _assert_lazy_bounded_plan(case, values, target):
    from math import prod
    from services.model_partition_plan import build_model_partition_plan
    from services.model_generation_context import build_model_generation_context
    from services.model_service_shape_fields import _boundary_layer_padding
    from services.grid_partitioning import GridPartitions
    from services.uniform_grid_axis import UniformGridAxis
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    plan = build_model_partition_plan(values, context, resolution, target)
    case.assertIsInstance(plan.partitions, GridPartitions)
    case.assertTrue(all(isinstance(axis, UniformGridAxis) for axis in (plan.x_mm, plan.y_mm, plan.z_mm)))
    case.assertGreater(len(plan.partitions), 1)
    for index in (0, len(plan.partitions) // 2, len(plan.partitions) - 1):
        bounds = plan.partitions[index].bounds
        halo_points = prod(bounds[i + 1] - bounds[i] + 3 for i in (0, 2, 4))
        case.assertLessEqual(halo_points, target)


def _physical_volume() -> dict[str, float]:
    return {
        "center_x": 5.0, "center_y": 5.0, "center_z": 5.0,
        "length_x": 10.0, "width_y": 10.0, "height": 10.0,
    }


def _browser_values(size: float, mesh: float) -> dict[str, float | bool | str]:
    return {
        "length": size,
        "width": size,
        "height": size,
        "mesh": mesh,
        "boundary": "Cuboid",
        "radius": 0.0,
        "cell": 2.0,
        "density": 30.0,
        "tpms": "Gyroid",
        "lattice_family": "tpms",
        STREAMED_GENERATION_REQUESTED_KEY: True,
    }


if __name__ == "__main__":
    unittest.main()
