from __future__ import annotations

import unittest

from constants import MESH_POINT_CAP
from services.mesh_guard_settings import set_mesh_point_cap_enabled
from services.model_generation_settings import resolve_generation_resolution


class ModelGenerationSettingsTest(unittest.TestCase):
    """Regression tests for generation mesh and budget resolution."""

    def tearDown(self) -> None:
        set_mesh_point_cap_enabled(True)

    def test_preview_uses_preview_spacing_without_default_budget(self) -> None:
        """Preview requests must not add a hidden point-budget cap when the guard is off."""
        set_mesh_point_cap_enabled(False)
        settings = resolve_generation_resolution({"mesh": 0.05}, None, None, True)
        self.assertEqual(20, settings.mesh_points)
        self.assertAlmostEqual(0.05 / 0.55, settings.mesh_spacing_mm)
        self.assertIsNone(settings.point_budget)

    def test_mesh_point_cap_guards_unbounded_budget(self) -> None:
        """With the guard on, an unbounded request must be capped to MESH_POINT_CAP."""
        set_mesh_point_cap_enabled(True)
        settings = resolve_generation_resolution({"mesh": 0.001}, None, None, False)
        self.assertEqual(MESH_POINT_CAP, settings.point_budget)

    def test_mesh_point_cap_disabled_allows_unbounded_budget(self) -> None:
        """With the guard off, no point-budget cap is applied."""
        set_mesh_point_cap_enabled(False)
        settings = resolve_generation_resolution({"mesh": 0.001}, None, None, False)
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
        """With the guard off, user mesh spacing must not be silently reduced by a default budget."""
        set_mesh_point_cap_enabled(False)
        settings = resolve_generation_resolution({"mesh": 0.001}, None, None, False)
        self.assertEqual(1000, settings.mesh_points)
        self.assertEqual(0.001, settings.mesh_spacing_mm)
        self.assertIsNone(settings.point_budget)


if __name__ == "__main__":
    unittest.main()
