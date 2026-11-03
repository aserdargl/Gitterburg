from __future__ import annotations

import unittest

from ui_components.feature_workbench_constants import WORKBENCH_MIN_WIDTH
from ui_components.main_window_startup_constants import (
    MAIN_WINDOW_LAYOUT_MARGIN,
    MAIN_WINDOW_MIN_WIDTH,
)


RIGHT_PANEL_MIN_WIDTH = 480
OUTER_SPLITTER_HANDLE_WIDTH = 8


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class MainNavigationLayoutTest(unittest.TestCase):
    """Regression checks for the classic Windows workbench shell."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def test_workbench_budget_fits_minimum_window(self) -> None:
        """Feature tree, properties, and viewport must fit at minimum width."""
        required = (
            WORKBENCH_MIN_WIDTH + RIGHT_PANEL_MIN_WIDTH + OUTER_SPLITTER_HANDLE_WIDTH
        )
        available = MAIN_WINDOW_MIN_WIDTH - (2 * MAIN_WINDOW_LAYOUT_MARGIN)
        self.assertLessEqual(required, available)

    def test_command_toolbar_precedes_workspace(self):
        from main_ui import GitterburgApp
        from types import SimpleNamespace

        calls = []
        host = SimpleNamespace(
            **{
                name: lambda name=name: calls.append(name)
                for name in ("build_header", "build_content", "build_status_bar")
            }
        )
        GitterburgApp._build_main_content(host)
        self.assertEqual(["build_header", "build_content", "build_status_bar"], calls)

    def test_main_tabs_are_built_into_command_toolbar(self):
        from source_behavior_fixtures import containing_layout

        w = self.window
        self.assertIsNotNone(containing_layout(w.header_frame.layout(), w.main_tab_bar))
        self.assertIsNotNone(w.sub_tab_bar.parentWidget())
        self.assertNotEqual(w.main_tab_bar.parentWidget(), w.sub_tab_bar.parentWidget())

    def test_decorative_header_source_is_removed(self):
        w = self.window
        self.assertNotEqual("_GothicHeaderFrame", type(w.header_frame).__name__)
        self.assertNotIn("qlineargradient", w.header_frame.styleSheet())
        self.assertNotIn("Background1.jpg", w.header_frame.styleSheet())


if __name__ == "__main__":
    unittest.main()
