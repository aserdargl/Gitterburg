from __future__ import annotations

from pathlib import Path
import unittest


class RegionStudioMappingControlsTests(unittest.TestCase):
    """Source-shape tests for Region Studio CAD wall controls."""

    def test_region_cards_keep_wall_control_without_cylindrical_mapping(self) -> None:
        """Region Studio cards must not restore cylindrical mapping controls."""
        source = Path("ui_components/region_studio_contacts_mixin.py").read_text(encoding="utf-8")

        self.assertIn('"preserve_shell_thickness": wall["input"]', source)
        self.assertNotIn("_region_studio_mapping_combo", source)
        self.assertNotIn("_region_studio_axis_combo", source)
        self.assertNotIn('"shell_thickness": shell["input"]', source)
        self.assertNotIn("Cyl Shell", source)

    def test_region_sync_writes_only_preserved_wall_to_recipe(self) -> None:
        """Generate/Live sync must not write removed mapping controls."""
        source = Path("ui_components/region_studio_visual_sync_mixin.py").read_text(encoding="utf-8")

        self.assertIn("recipe.preserve_shell_thickness = self._region_studio_control_preserved_shell_thickness(control)", source)
        self.assertNotIn("recipe.mapping =", source)
        self.assertNotIn("recipe.mapping_axis =", source)
        self.assertNotIn("recipe.shell_thickness =", source)


if __name__ == "__main__":
    unittest.main()
