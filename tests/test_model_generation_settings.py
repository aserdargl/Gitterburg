from __future__ import annotations

import unittest

from services.model_generation_settings import resolve_generation_resolution


class ModelGenerationSettingsTest(unittest.TestCase):
    """Regression tests for generation mesh and budget resolution."""

    def test_preview_uses_reduced_mesh_and_default_budget(self) -> None:
        """Preview requests must reduce mesh density when no override is provided."""
        settings = resolve_generation_resolution({"mesh": 100}, None, None, True)
        self.assertEqual(55, settings.mesh_points)
        self.assertEqual(350_000, settings.point_budget)

    def test_override_keeps_explicit_mesh_value(self) -> None:
        """Explicit mesh override must not be reduced again for preview."""
        settings = resolve_generation_resolution({"mesh": 100}, 14, 50_000, True)
        self.assertEqual(14, settings.mesh_points)
        self.assertEqual(50_000, settings.point_budget)

    def test_wall_layers_cap_point_budget(self) -> None:
        """Wall layers must cap high point budgets to the memory guard."""
        settings = resolve_generation_resolution({"mesh": 100, "wall_layers_enabled": True}, None, 2_000_000, False)
        self.assertEqual(900_000, settings.point_budget)


if __name__ == "__main__":
    unittest.main()
