from __future__ import annotations

import unittest
from pathlib import Path

from ui_components.feature_workbench_constants import WORKBENCH_MIN_WIDTH
from ui_components.main_window_startup_constants import MAIN_WINDOW_LAYOUT_MARGIN, MAIN_WINDOW_MIN_WIDTH


RIGHT_PANEL_MIN_WIDTH = 480
OUTER_SPLITTER_HANDLE_WIDTH = 8


class MainNavigationLayoutTest(unittest.TestCase):
    """Regression checks for the classic Windows workbench shell."""

    def test_workbench_budget_fits_minimum_window(self) -> None:
        """Feature tree, properties, and viewport must fit at minimum width."""
        required = WORKBENCH_MIN_WIDTH + RIGHT_PANEL_MIN_WIDTH + OUTER_SPLITTER_HANDLE_WIDTH
        available = MAIN_WINDOW_MIN_WIDTH - (2 * MAIN_WINDOW_LAYOUT_MARGIN)
        self.assertLessEqual(required, available)

    def test_command_toolbar_precedes_workspace(self) -> None:
        """The stable command bar must be built before the main content."""
        source = Path("main_ui.py").read_text(encoding="utf-8")
        header_index = source.index("self.build_header()")
        content_index = source.index("self.build_content()")
        self.assertLess(header_index, content_index)

    def test_main_tabs_are_built_into_command_toolbar(self) -> None:
        """The main mode row must not return below the project commands."""
        layout = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        toolbar = Path("ui_components/workbench_toolbar.py").read_text(encoding="utf-8")
        self.assertIn("self.navigation_builder.build_main_tabs()", layout)
        self.assertIn("layout.addWidget(self.app.main_tab_bar)", toolbar)
        self.assertIn("build_sub_navigation()", layout)

    def test_decorative_header_source_is_removed(self) -> None:
        """The old ornamental header must not survive as a fallback."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertNotIn("_GothicHeaderFrame", source)
        self.assertNotIn("Background1.jpg", source)
        self.assertNotIn("qlineargradient", source.split("def build_header", 1)[1].split("def build_content", 1)[0])


if __name__ == "__main__":
    unittest.main()
