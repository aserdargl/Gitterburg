from pathlib import Path
import unittest

from ui_components.feature_catalog import build_feature_routes


class _FeatureCatalogProbe:
    main_tabs = [("lattice", "Truss Lattice"), ("tpms", "TPMS")]
    sub_tabs_by_main = {"lattice": ["Normal", "Gradient"], "tpms": ["Normal"]}
    mode_titles = {"Normal": "Normal", "Gradient": "Gradient"}


class FeatureWorkbenchNavigationTest(unittest.TestCase):
    """Regression checks for the feature-tree navigation replacement."""

    def test_old_tab_builders_are_removed(self) -> None:
        """Retired tab rows must not return through a hidden builder path."""
        layout = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        navigation = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        self.assertNotIn("build_main_tabs", layout + navigation)
        self.assertNotIn("build_sub_tabs", layout + navigation)
        self.assertNotIn("sub_tabs_frame", layout + navigation)

    def test_feature_catalog_preserves_duplicate_mode_routes(self) -> None:
        """Family-qualified keys must keep lattice and TPMS Normal independent."""
        routes = build_feature_routes(_FeatureCatalogProbe())
        keys = {route.key for route in routes}
        self.assertEqual(3, len(routes))
        self.assertIn("lattice:Normal", keys)
        self.assertIn("tpms:Normal", keys)

    def test_add_feature_menu_uses_the_edition_filtered_catalog(self) -> None:
        """All available modes must come from one feature-catalog route."""
        source = Path("ui_components/feature_workbench.py").read_text(encoding="utf-8")
        self.assertIn("self.routes = build_feature_routes(app)", source)
        self.assertIn("self._add_category_actions(menu.addMenu(category)", source)
        self.assertIn("handler = callback or self.add_feature", source)

    def test_feature_selection_reuses_central_mode_switching(self) -> None:
        """The workbench must not fork generation or page-selection behavior."""
        source = Path("ui_components/feature_workbench.py").read_text(encoding="utf-8")
        self.assertIn("self.app.switch_main_tab(route.main_tab_id)", source)
        self.assertIn("self.app.switch_sub_tab(route.mode)", source)
        self.assertNotIn("create_mode_page(", source)

    def test_removed_tab_settings_have_no_source_or_fallback(self) -> None:
        """Persistence and appearance settings for the retired strip must stay gone."""
        paths = ("constants.py", "ui_components/appearance_theme_mixin.py", "ui_components/left_panel_state_mixin.py")
        source = "".join(Path(path).read_text(encoding="utf-8") for path in paths)
        self.assertNotIn("SUB_TABS_PERSISTENT", source)
        self.assertNotIn("sub_tabs_persistent", source)

    def test_multiple_tools_do_not_restore_the_independent_toolbar(self) -> None:
        """Multiple controls must remain inside the Properties page."""
        navigation = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        layout = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertNotIn("build_workspace_tools", navigation + layout)
        self.assertNotIn("workspace_tools_frame", navigation + layout)


if __name__ == "__main__":
    unittest.main()
