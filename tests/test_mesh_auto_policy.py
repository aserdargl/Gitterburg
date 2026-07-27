from __future__ import annotations

import unittest
from unittest.mock import patch

from constants import MESH_AUTO_TARGET_POINTS
from services.mesh_auto_policy import with_auto_mesh_resolution
from services.mesh_auto_spacing import auto_mesh_resolution
from services.mesh_auto_spacing_constants import (
    AUTO_MESH_ACTIVE_KEY,
    AUTO_MESH_CELL_SAMPLE_COUNT,
    AUTO_MESH_ESTIMATED_POINTS_KEY,
    AUTO_MESH_FEATURE_LIMITED_KEY,
    AUTO_MESH_THICKNESS_SAMPLE_COUNT,
)
from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY


class MeshAutoPolicyTest(unittest.TestCase):
    """Regression tests for topology-aware Auto Mesh resolution."""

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

    @patch(
        "services.mesh_auto_policy.current_generation_target_voxels",
        return_value=8_000_000,
    )
    def test_request_above_hardware_target_uses_streaming(self, _target) -> None:
        """Auto Mesh must stream only above the active hardware-safe target."""
        result = with_auto_mesh_resolution(_values(10.0))

        self.assertTrue(result[AUTO_MESH_ACTIVE_KEY])
        self.assertTrue(result[AUTO_MESH_FEATURE_LIMITED_KEY])
        self.assertGreater(result[AUTO_MESH_ESTIMATED_POINTS_KEY], 8_000_000)
        self.assertTrue(result[STREAMED_GENERATION_REQUESTED_KEY])

    @patch(
        "services.mesh_auto_policy.current_generation_target_voxels",
        return_value=32_000_000,
    )
    def test_request_fitting_hardware_uses_full_grid(self, _target) -> None:
        """A hardware-fitting request must keep the faster full-grid path."""
        result = with_auto_mesh_resolution(_values(10.0))

        self.assertLess(result[AUTO_MESH_ESTIMATED_POINTS_KEY], 32_000_000)
        self.assertNotIn(STREAMED_GENERATION_REQUESTED_KEY, result)

    @patch(
        "services.mesh_auto_policy.current_generation_target_voxels",
        return_value=32_000_000,
    )
    def test_retired_fixed_threshold_cannot_restore_streaming(self, _target) -> None:
        """Stale Auto Mesh metadata must not restore the old fixed threshold."""
        values = {
            **_values(10.0),
            STREAMED_GENERATION_REQUESTED_KEY: True,
        }

        result = with_auto_mesh_resolution(values)

        self.assertGreater(result[AUTO_MESH_ESTIMATED_POINTS_KEY], 2_000_000)
        self.assertNotIn(STREAMED_GENERATION_REQUESTED_KEY, result)

def _values(size: float) -> dict[str, float]:
    return {
        "length": size,
        "width": size,
        "height": size,
        "cell": 1.0,
    }


if __name__ == "__main__":
    unittest.main()
