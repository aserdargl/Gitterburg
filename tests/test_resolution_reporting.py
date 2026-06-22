import unittest
from pathlib import Path

import numpy as np

from services.model_service_fields import _resolution_profile


class ResolutionReportingTests(unittest.TestCase):
    def test_resolution_profile_reports_budget_limited_grid(self):
        profile = _resolution_profile(
            requested_mesh=100,
            dims=np.asarray([2.0, 1.0, 1.0]),
            point_counts=np.asarray([80, 40, 40]),
            point_budget=128_000,
        )

        self.assertEqual(profile["resolution_requested_mesh"], 100.0)
        self.assertEqual(profile["resolution_applied_mesh"], 40.0)
        self.assertEqual(profile["resolution_requested_points"], 2_000_000.0)
        self.assertEqual(profile["resolution_applied_points"], 128_000.0)
        self.assertEqual(profile["resolution_budget_limited"], 1.0)

    def test_region_merge_final_mesh_is_not_capped_at_96(self):
        source = Path("services/region_project_mesh.py").read_text(encoding="utf-8")

        self.assertNotIn("34 if preview else 96", source)
        self.assertIn('"mesh": normalized_mesh_spacing(recipe.mesh)', source)

    def test_resolution_profile_reports_spacing_mm(self):
        profile = _resolution_profile(
            requested_mesh=20,
            requested_spacing_mm=0.05,
            grid_lengths=np.asarray([1.0, 1.0, 1.0]),
            dims=np.asarray([1.0, 1.0, 1.0]),
            point_counts=np.asarray([20, 20, 20]),
            point_budget=None,
        )

        self.assertEqual(profile["resolution_requested_spacing_mm"], 0.05)
        self.assertEqual(profile["resolution_applied_spacing_mm"], 0.05)


if __name__ == "__main__":
    unittest.main()
