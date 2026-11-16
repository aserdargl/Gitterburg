from __future__ import annotations

import unittest

from constants import MESH_AUTO_TARGET_POINTS
from services.mesh_auto_policy import with_auto_mesh_resolution
from services.mesh_auto_spacing import auto_mesh_resolution
from services.mesh_auto_spacing_constants import (
    AUTO_MESH_ACTIVE_KEY,
    AUTO_MESH_CELL_SAMPLE_COUNT,
    AUTO_MESH_ESTIMATED_POINTS_KEY,
    AUTO_MESH_FEATURE_LIMITED_KEY,
    AUTO_MESH_THICKNESS_SAMPLE_COUNT,
    AUTO_MESH_QUALITY_KEY,
)
from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY


class MeshAutoPolicyTest(unittest.TestCase):
    """Regression tests for topology-aware Auto Mesh resolution."""

    def test_quality_changes_spacing_and_workload_for_volume_and_features(self) -> None:
        for values in (_values(1.0), _values(10.0), {**_values(10.0), "field_thickness": 0.08}):
            with self.subTest(values=values):
                fine, moderate, coarse = [
                    auto_mesh_resolution(values, quality=quality)
                    for quality in ("fine", "moderate", "coarse")
                ]
                self.assertAlmostEqual(moderate.spacing_mm * 0.75, fine.spacing_mm)
                self.assertAlmostEqual(moderate.spacing_mm * 1.5, coarse.spacing_mm)
                self.assertGreater(fine.estimated_points, moderate.estimated_points)
                self.assertGreater(moderate.estimated_points, coarse.estimated_points)
                self.assertEqual(auto_mesh_resolution(values), moderate)

    def test_quality_metadata_reproduces_resolution_without_selecting_chunked_mode(self) -> None:
        values = _values(10.0)
        result = with_auto_mesh_resolution(values, quality="fine")
        self.assertEqual("fine", result[AUTO_MESH_QUALITY_KEY])
        self.assertEqual(auto_mesh_resolution(result).spacing_mm, result["mesh"])
        self.assertNotIn(AUTO_MESH_QUALITY_KEY, values)
        self.assertNotIn(STREAMED_GENERATION_REQUESTED_KEY, result)

    def test_large_part_keeps_points_per_cell(self) -> None:
        """Part growth must not reduce periodic feature resolution."""
        small = auto_mesh_resolution(_values(1.0))
        large = auto_mesh_resolution(_values(10.0))

        self.assertFalse(small.feature_limited)
        self.assertTrue(large.feature_limited)
        self.assertAlmostEqual(1.0 / AUTO_MESH_CELL_SAMPLE_COUNT, large.spacing_mm)

    def test_old_fixed_point_path_cannot_restore_for_featured_parts(self) -> None:
        """A large featured part must be finer than the old volume-only result."""
        large = auto_mesh_resolution(_values(10.0))
        old_spacing = (1000.0 / MESH_AUTO_TARGET_POINTS) ** (1.0 / 3.0)

        self.assertLess(large.spacing_mm, old_spacing)

    def test_physical_thickness_can_set_the_finer_limit(self) -> None:
        """Explicit thin walls must receive multiple samples across thickness."""
        values = {**_values(10.0), "field_thickness": 0.08}
        resolution = auto_mesh_resolution(values)

        self.assertAlmostEqual(
            0.08 / AUTO_MESH_THICKNESS_SAMPLE_COUNT,
            resolution.spacing_mm,
        )

    def test_nested_structure_features_are_resolved(self) -> None:
        """Fusion structure features must participate in shared Auto Mesh."""
        values = {
            **_values(10.0),
            "structures": [{"cell": 0.6}, {"cell": 1.2}],
        }

        self.assertAlmostEqual(
            0.6 / AUTO_MESH_CELL_SAMPLE_COUNT,
            auto_mesh_resolution(values).spacing_mm,
        )

    def test_large_auto_mesh_does_not_enable_chunked_mode(self) -> None:
        """Auto Mesh changes resolution without selecting chunked generation."""
        result = with_auto_mesh_resolution(_values(10.0))

        self.assertTrue(result[AUTO_MESH_ACTIVE_KEY])
        self.assertTrue(result[AUTO_MESH_FEATURE_LIMITED_KEY])
        self.assertGreater(result[AUTO_MESH_ESTIMATED_POINTS_KEY], 8_000_000)
        self.assertNotIn(STREAMED_GENERATION_REQUESTED_KEY, result)

    def test_request_fitting_hardware_uses_full_grid(self) -> None:
        """A hardware-fitting request must keep the faster full-grid path."""
        result = with_auto_mesh_resolution(_values(10.0))

        self.assertLess(result[AUTO_MESH_ESTIMATED_POINTS_KEY], 32_000_000)
        self.assertNotIn(STREAMED_GENERATION_REQUESTED_KEY, result)

    def test_auto_mesh_preserves_explicit_chunked_selection(self) -> None:
        """Resolution updates must preserve the caller's selected mode."""
        values = {
            **_values(10.0),
            STREAMED_GENERATION_REQUESTED_KEY: True,
        }

        result = with_auto_mesh_resolution(values)

        self.assertGreater(result[AUTO_MESH_ESTIMATED_POINTS_KEY], 2_000_000)
        self.assertTrue(result[STREAMED_GENERATION_REQUESTED_KEY])

def _values(size: float) -> dict[str, float]:
    return {
        "length": size,
        "width": size,
        "height": size,
        "cell": 1.0,
    }


if __name__ == "__main__":
    unittest.main()
