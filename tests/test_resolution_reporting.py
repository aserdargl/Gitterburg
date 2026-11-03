import unittest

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
        from types import SimpleNamespace
        from unittest.mock import patch
        import pyvista as pv
        from services import region_project_mesh as region
        from services.region_project_domain import RegionRecipe
        from services.mesh_spacing import normalized_mesh_spacing
        recipe = RegionRecipe("R1", "unused.stl", mesh=0.0125)
        geometry = SimpleNamespace(mesh=pv.Cube(), name="cube")
        for preview in (False, True):
            model = SimpleNamespace(vertices=np.zeros((3, 3)), grid_min=(0, 0, 0), grid_max=(1, 1, 1))
            with patch.object(region, "_scaled_imported_geometry", return_value=geometry), patch.object(region, "_generate_model", return_value=model) as generate:
                region.generate_region_model(recipe, preview=preview)
            self.assertEqual(normalized_mesh_spacing(recipe.mesh), generate.call_args.args[1]["mesh"])
            self.assertIsNone(generate.call_args.kwargs["mesh_pts_override"])
            self.assertEqual(recipe.point_budget if preview else None, generate.call_args.kwargs["point_budget"])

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
