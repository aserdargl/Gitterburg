from __future__ import annotations

from source_behavior_fixtures import select_mode

import unittest

from mode_catalog import FUSION_METHOD_DEFAULTS, SUB_TABS
from services.fusion_mode_constants import (
    FUSION_NESTED_DEFAULT_MERGE_DISPLAY,
    FUSION_NESTED_MODE,
    FUSION_STANDARD_MODE,
    nested_volume_default_size,
)
from services.model_service_constants import (
    FUSION_RESULT_MODES,
    FUSION_SEQUENTIAL_MODES,
)


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class FusionNavigationLayoutTest(unittest.TestCase):
    """Regression checks for the single Fusion workspace."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def test_fusion_has_standard_and_nested_workspace_modes(self) -> None:
        """Fusion must not restore method names as visible sub-tabs."""
        self.assertEqual([FUSION_STANDARD_MODE, FUSION_NESTED_MODE], SUB_TABS["fusion"])
        for mode in FUSION_METHOD_DEFAULTS:
            self.assertNotIn(mode, SUB_TABS["fusion"])

    def test_fusion_navigation_does_not_restore_method_tab_builders(self):
        w = self.window
        w.switch_main_tab("fusion")
        bar = w.sub_tab_bar
        self.assertEqual(
            ["Fusion", "Nested"], [bar.tabData(i) for i in range(bar.count())]
        )
        self.assertFalse(bar.expanding())
        self.assertTrue(bar.usesScrollButtons())

    def test_fusion_sub_tab_budget_stays_compact(self) -> None:
        """Fusion workspaces must not recreate the old wide method-tab budget."""
        self.assertEqual(2, len(SUB_TABS["fusion"]))

    def test_nested_uses_the_multi_structure_generation_path(self) -> None:
        """Nested must never fall back to the single-structure evaluator."""
        self.assertIn(FUSION_NESTED_MODE, FUSION_SEQUENTIAL_MODES)
        self.assertIn(FUSION_NESTED_MODE, FUSION_RESULT_MODES)

    def test_nested_defaults_define_distinct_spatial_volumes(self) -> None:
        """Nested defaults must represent one core and repeated outer layer increments."""
        sizes = [nested_volume_default_size(index) for index in range(3)]
        self.assertEqual([10.0, 5.0, 5.0], sizes)
        self.assertEqual(
            "Masking / Spatial Partitioning", FUSION_NESTED_DEFAULT_MERGE_DISPLAY
        )

    def test_nested_labels_describe_xy_growth_not_z_layers(self):
        from ui_components.fusion_pages import _sequential_axis_debug_label

        w = self.window
        select_mode(w, "fusion", "Nested")
        self.assertIn(
            "each nested object has its own Z height",
            w.page_meta["Nested"]["subtitle"].text(),
        )
        self.assertEqual("XY", w._fusion_merge_axis("Nested"))
        self.assertIn("XY", _sequential_axis_debug_label(w.page_builder, "Nested", "Z"))
        from services.model_service_constants import CORE_LAYER_HEIGHT_KEY

        first, second = w.sequential_pages["Nested"].structures[:2]
        first[CORE_LAYER_HEIGHT_KEY].setText("12")
        second[CORE_LAYER_HEIGHT_KEY].setText("7")
        self.assertEqual("12", first[CORE_LAYER_HEIGHT_KEY].text())
        self.assertEqual("7", second[CORE_LAYER_HEIGHT_KEY].text())

    def test_legacy_fusion_sub_tabs_load_into_workspace(self):
        from unittest.mock import Mock
        from ui_components.main_window_project_restore_mixin import (
            MainWindowProjectRestoreMixin,
        )

        class Host(MainWindowProjectRestoreMixin):
            sub_tabs_by_main = SUB_TABS

        for old in (*FUSION_METHOD_DEFAULTS, "Fusion Studio"):
            host = Host()
            host.switch_main_tab, host.switch_sub_tab = Mock(), Mock()
            MainWindowProjectRestoreMixin._restore_project_navigation(
                host, {"main_tab_id": "fusion", "sub_tab_id": old}
            )
            host.switch_main_tab.assert_called_once_with("fusion")
            host.switch_sub_tab.assert_called_once_with("Fusion")


if __name__ == "__main__":
    unittest.main()
