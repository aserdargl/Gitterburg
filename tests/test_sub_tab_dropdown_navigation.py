import pytest
from source_behavior_fixtures import clean_widgets as clean_widgets
import unittest

from PySide6.QtWidgets import QApplication, QTabBar

from ui_components.feature_catalog import build_feature_routes
from ui_components.navigation import NavigationBuilder
from ui_components.navigation_styles import C_BTN_BLUE
from ui_components.navigation_constants import MAIN_MODE_TAB_BACKGROUND


class _FeatureCatalogProbe:
    main_tabs = [("lattice", "Truss Lattice"), ("tpms", "TPMS")]
    sub_tabs_by_main = {"lattice": ["Normal", "Gradient"], "tpms": ["Normal"]}
    mode_titles = {"Normal": "Normal", "Gradient": "Gradient", "Custom Field": "Custom Field"}


class _NavigationProbe(_FeatureCatalogProbe):
    sub_tabs_by_main = {"lattice": ["Normal", "Gradient"], "tpms": ["Normal", "Custom Field"]}
    current_main_tab = "lattice"
    current_mode = "Normal"
    feature_workbench = None

    def width(self):
        return 1360

    def __init__(self) -> None:
        self.navigation_builder = NavigationBuilder(self)

    def switch_main_tab(self, main_tab_id: str) -> None:
        self.current_main_tab = main_tab_id
        modes = self.sub_tabs_by_main[main_tab_id]
        self.current_mode = self.current_mode if self.current_mode in modes else modes[0]
        self.navigation_builder.refresh_sub_tabs()

    def switch_sub_tab(self, mode: str) -> None:
        self.current_mode = mode
        self.navigation_builder._apply_tab_styles()


@pytest.mark.usefixtures("clean_widgets")
class FeatureWorkbenchNavigationTest(unittest.TestCase):
    """Regression checks for native two-level mode navigation."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.qt_app = QApplication.instance() or QApplication([])

    def test_navigation_uses_real_main_and_sub_tabs(self) -> None:
        """Both navigation levels must be native tabs, never push buttons."""
        app = _NavigationProbe()
        app.mode_navigation_frame = app.navigation_builder.build()
        self.assertIsInstance(app.main_tab_bar, QTabBar)
        self.assertIsInstance(app.sub_tab_bar, QTabBar)
        self.assertEqual(["Truss Lattice", "TPMS"], self._labels(app.main_tab_bar))

    def test_main_tab_switch_rebuilds_contextual_sub_tabs(self) -> None:
        """Selecting TPMS must replace the lower row from the central catalog."""
        app = _NavigationProbe()
        app.mode_navigation_frame = app.navigation_builder.build()
        app.navigation_builder.refresh_sub_tabs()
        app.switch_main_tab("tpms")
        self.assertEqual(["Normal", "Custom Field"], self._labels(app.sub_tab_bar))

    def test_main_tabs_match_header_command_height(self) -> None:
        """Main mode tabs must align with the icon-only project commands."""
        app = _NavigationProbe()
        main_tabs = app.navigation_builder.build_main_tabs()
        self.assertEqual(35, main_tabs.height())

    @staticmethod
    def _labels(bar: QTabBar) -> list[str]:
        return [bar.tabText(index) for index in range(bar.count())]

    def test_main_tab_widths_stay_equal_after_selection_and_theme_refresh(self) -> None:
        """Short labels must never restore content-sized main tabs."""
        app = _NavigationProbe()
        bar = app.navigation_builder.build_main_tabs()
        self.addCleanup(bar.close)
        for width in (1360, 1120):
            bar.resize(width, bar.height())
            for selected in range(bar.count()):
                bar.setCurrentIndex(selected)
                app.navigation_builder.refresh_theme()
                bar.grab()
                self.assertEqual(1, len({bar.tabRect(i).width() for i in range(bar.count())}))

    def test_main_tab_colors_survive_selection_and_theme_refresh(self) -> None:
        """Selection and theme refresh must preserve framed colors and geometry."""
        app = _NavigationProbe()
        bar = app.navigation_builder.build_main_tabs()
        bar.resize(1120, bar.height())
        self.addCleanup(bar.close)
        bar.ensurePolished()
        bar.resize(1120, bar.height())
        bar.grab()  # Polish the stylesheet before recording native tab geometry.
        original_rects = [bar.tabRect(index) for index in range(bar.count())]
        for selected in (0, 1, 0):
            bar.setCurrentIndex(selected)
            app.navigation_builder.refresh_theme()
            image = bar.grab().toImage()
            for index, rect in enumerate(original_rects):
                expected = C_BTN_BLUE if index == selected else MAIN_MODE_TAB_BACKGROUND
                self.assertEqual(expected.lower(), image.pixelColor(rect.x() + 8, 8).name())
                self.assertEqual(rect, bar.tabRect(index))

    def test_feature_catalog_preserves_duplicate_mode_routes(self) -> None:
        """Family-qualified keys must keep lattice and TPMS Normal independent."""
        routes = build_feature_routes(_FeatureCatalogProbe())
        keys = {route.key for route in routes}
        self.assertEqual(3, len(routes))
        self.assertIn("lattice:Normal", keys)
        self.assertIn("tpms:Normal", keys)

    def test_add_feature_menu_uses_the_edition_filtered_catalog(self) -> None:
        from ui_components.feature_workbench import FeatureWorkbench
        from PySide6.QtWidgets import QWidget
        host = QWidget()
        for name in ("main_tabs", "sub_tabs_by_main", "mode_titles"):
            setattr(host, name, getattr(_FeatureCatalogProbe, name))
        workbench = FeatureWorkbench.__new__(FeatureWorkbench)
        workbench.app = host
        workbench.routes = build_feature_routes(host)
        calls = []
        menu = workbench._build_add_menu(["Normal", "Gradient"], calls.append)
        from PySide6.QtWidgets import QMenu
        categories = {child.title(): child for child in menu.findChildren(QMenu)}
        self.assertEqual(set(route.category_label for route in workbench.routes), set(categories))
        for route in workbench.routes:
            action = next(action for action in categories[route.category_label].actions() if action.text() == route.display_label)
            action.trigger()
        self.assertEqual(list(workbench.routes), calls)

    def test_feature_selection_reuses_central_mode_switching(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock
        from ui_components.feature_workbench import FeatureWorkbench
        route = build_feature_routes(_FeatureCatalogProbe())[-1]
        workbench = FeatureWorkbench.__new__(FeatureWorkbench)
        workbench.app = SimpleNamespace(current_main_tab="other", current_mode="other", switch_main_tab=Mock(), switch_sub_tab=Mock())
        workbench._switch_route_controls(route)
        workbench.app.switch_main_tab.assert_called_once_with(route.main_tab_id)
        workbench.app.switch_sub_tab.assert_called_once_with(route.mode)
        self.assertFalse(workbench._activating_route)

    def test_removed_tab_settings_have_no_source_or_fallback(self) -> None:
        from ui_components.appearance_theme_mixin import AppearanceThemeMixin
        from ui_components.main_window_state import MainWindowInitialState
        self.assertFalse(hasattr(MainWindowInitialState(), "sub_tabs_persistent"))
        self.assertFalse(hasattr(AppearanceThemeMixin, "_on_sub_tabs_persistent_toggled"))
        app = _NavigationProbe()
        app.mode_navigation_frame = app.navigation_builder.build()
        app.navigation_builder.refresh_sub_tabs()
        self.assertFalse(app.sub_tab_bar.isHidden())
        app.switch_main_tab("tpms")
        self.assertFalse(app.sub_tab_bar.isHidden())

    def test_multiple_tools_do_not_restore_the_independent_toolbar(self) -> None:
        from ui_components.main_window_layout import MainWindowLayoutMixin
        self.assertFalse(hasattr(NavigationBuilder, "build_workspace_tools"))
        self.assertFalse(hasattr(MainWindowLayoutMixin, "build_workspace_tools"))
        app = _NavigationProbe()
        frame = app.navigation_builder.build()
        self.assertIsNone(frame.findChild(__import__("PySide6.QtWidgets", fromlist=["QWidget"]).QWidget, "workspace_tools_frame"))


if __name__ == "__main__":
    unittest.main()
