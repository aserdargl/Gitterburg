from __future__ import annotations

from pathlib import Path
import unittest

from ui_components.navigation import (
    SUB_TAB_WIDTH,
)
from mode_catalog import FUSION_METHOD_DEFAULTS, SUB_TABS
from services.fusion_mode_constants import (
    FUSION_NESTED_DEFAULT_MERGE_DISPLAY,
    FUSION_NESTED_MERGE_AXIS,
    FUSION_NESTED_MODE,
    FUSION_STANDARD_MODE,
    nested_volume_default_size,
)
from services.model_service_constants import FUSION_RESULT_MODES, FUSION_SEQUENTIAL_MODES


class FusionNavigationLayoutTest(unittest.TestCase):
    """Regression checks for the single Fusion workspace."""

    def test_fusion_has_standard_and_nested_workspace_modes(self) -> None:
        """Fusion must not restore method names as visible sub-tabs."""
        self.assertEqual([FUSION_STANDARD_MODE, FUSION_NESTED_MODE], SUB_TABS["fusion"])
        for mode in FUSION_METHOD_DEFAULTS:
            self.assertNotIn(mode, SUB_TABS["fusion"])

    def test_fusion_navigation_does_not_restore_method_tab_builders(self) -> None:
        """Fusion method buttons belong in merge cards, not the navigation row."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        self.assertNotIn("_build_fusion_group", source)
        self.assertNotIn("_build_fusion_tab_button", source)
        self.assertNotIn("FUSION_GROUP_TAB_WIDTHS", source)
        self.assertNotIn('current_main_tab == "fusion"', source)

    def test_fusion_sub_tab_budget_stays_compact(self) -> None:
        """Fusion workspaces must not recreate the old wide method-tab budget."""
        self.assertLessEqual(len(SUB_TABS["fusion"]) * SUB_TAB_WIDTH, SUB_TAB_WIDTH * 2)

    def test_nested_uses_the_multi_structure_generation_path(self) -> None:
        """Nested must never fall back to the single-structure evaluator."""
        self.assertIn(FUSION_NESTED_MODE, FUSION_SEQUENTIAL_MODES)
        self.assertIn(FUSION_NESTED_MODE, FUSION_RESULT_MODES)

    def test_nested_defaults_define_distinct_spatial_volumes(self) -> None:
        """Nested defaults must represent one core and repeated outer layer increments."""
        sizes = [nested_volume_default_size(index) for index in range(3)]
        self.assertEqual([10.0, 5.0, 5.0], sizes)
        self.assertEqual("Masking / Spatial Partitioning", FUSION_NESTED_DEFAULT_MERGE_DISPLAY)

    def test_nested_labels_describe_xy_growth_not_z_layers(self) -> None:
        """Nested UI text must not restore cumulative Z growth."""
        localization = Path("localization.py").read_text(encoding="utf-8")
        page_source = Path("ui_components/fusion_pages.py").read_text(encoding="utf-8")
        collector_source = Path("ui_components/main_window_mode_value_mixin.py").read_text(encoding="utf-8")
        controls_source = Path("ui_components/core_layer_volume_controls.py").read_text(encoding="utf-8")

        self.assertIn("each nested object has its own Z height", localization)
        self.assertNotIn("final X, Y, and Z dimensions are the sums", localization)
        self.assertIn('return f"{prefix}={FUSION_NESTED_MERGE_AXIS}"', page_source)
        self.assertIn("return FUSION_NESTED_MERGE_AXIS", collector_source)
        self.assertNotIn("shared_height", controls_source)
        self.assertEqual("XY", FUSION_NESTED_MERGE_AXIS)

    def test_legacy_fusion_sub_tabs_load_into_workspace(self) -> None:
        """Old saved Fusion method tab ids must not restore visible method tabs."""
        source = Path("ui_components/main_window_project_restore_mixin.py").read_text(encoding="utf-8")
        self.assertIn("sub_tab in FUSION_METHOD_DEFAULTS", source)
        self.assertIn('sub_tab = "Fusion"', source)
        self.assertNotIn('sub_tab = "Sigmoid"', source)


if __name__ == "__main__":
    unittest.main()
