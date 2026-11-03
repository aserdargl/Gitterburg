from __future__ import annotations

import unittest

from services.advanced_porous_resolution_profile import build_advanced_porous_resolution_profile


class AdvancedPorousResolutionProfileTests(unittest.TestCase):
    """Regression tests for advanced porous resolution profile extraction."""

    def test_generator_delegates_resolution_profile_to_service(self) -> None:
        """Model dependencies expose the shared profile's full result."""
        from services.advanced_porous_generators import _binary_model_dependencies

        dependency = _binary_model_dependencies().resolution_profile
        self.assertIs(dependency, build_advanced_porous_resolution_profile)
        self.assertEqual(dependency({"grid_size": 40}, (20, 30, 50), None),
                         build_advanced_porous_resolution_profile({"grid_size": 40}, (20, 30, 50), None))

    def test_profile_reports_shape_and_requested_mesh(self) -> None:
        """Profile must keep the existing advanced porous resolution fields."""
        profile = build_advanced_porous_resolution_profile({"grid_size": 40}, (20, 30, 50), None)

        self.assertEqual(40.0, profile["resolution_requested_mesh"])
        self.assertEqual(20.0, profile["resolution_applied_mesh"])
        self.assertEqual(20.0, profile["resolution_requested_x"])
        self.assertEqual(30.0, profile["resolution_requested_y"])
        self.assertEqual(50.0, profile["resolution_requested_z"])
        self.assertEqual(30000.0, profile["resolution_requested_points"])
        self.assertEqual(0.0, profile["resolution_budget_limited"])


if __name__ == "__main__":
    unittest.main()

