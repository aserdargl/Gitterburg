from __future__ import annotations

from pathlib import Path
import unittest

from ui_components.navigation import (
    SUB_TAB_WIDTH,
)
from mode_catalog import FUSION_METHOD_DEFAULTS, SUB_TABS


class FusionNavigationLayoutTest(unittest.TestCase):
    """Regression checks for the single Fusion workspace."""

    def test_fusion_has_single_workspace_mode(self) -> None:
        """Fusion must not restore method names as visible sub-tabs."""
        self.assertEqual(["Fusion"], SUB_TABS["fusion"])
        for mode in FUSION_METHOD_DEFAULTS:
            self.assertNotIn(mode, SUB_TABS["fusion"])

    def test_fusion_navigation_does_not_restore_method_tab_builders(self) -> None:
        """Fusion method buttons belong in merge cards, not the navigation row."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        self.assertNotIn("_build_fusion_group", source)
        self.assertNotIn("_build_fusion_tab_button", source)
        self.assertNotIn("FUSION_GROUP_TAB_WIDTHS", source)

    def test_fusion_single_sub_tab_budget_is_trivial(self) -> None:
        """A single hidden Fusion workspace must not recreate the old wide tab budget."""
        self.assertLessEqual(len(SUB_TABS["fusion"]) * SUB_TAB_WIDTH, SUB_TAB_WIDTH)

    def test_legacy_fusion_sub_tabs_load_into_workspace(self) -> None:
        """Old saved Fusion method tab ids must not restore visible method tabs."""
        source = Path("ui_components/main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
        self.assertIn('sub_tab_id in FUSION_METHOD_DEFAULTS', source)
        self.assertIn('sub_tab_id = "Fusion"', source)
        self.assertNotIn('sub_tab_id = "Sigmoid"', source)


if __name__ == "__main__":
    unittest.main()
