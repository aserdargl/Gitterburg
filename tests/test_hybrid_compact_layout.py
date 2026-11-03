from __future__ import annotations

from source_behavior_fixtures import select_mode

import unittest

from ui_components.hybrid_layout_constants import (
    HYBRID_OPACITY_BUTTON_WIDTH,
    HYBRID_OPACITY_COLLAPSED_WIDTH,
)
from ui_components.opacity_control_constants import OPACITY_BORDER_GUTTER


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class HybridCompactLayoutTest(unittest.TestCase):
    """Regression checks for the compact Hybrid settings column."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def test_collapsed_opacity_control_does_not_reserve_slider_width(self):
        from PySide6.QtWidgets import QPushButton
        from source_behavior_fixtures import containing_layout
        from ui_components.hybrid_layout_constants import (
            HYBRID_OPACITY_ROW_TOP_GAP,
            HYBRID_OPACITY_PANEL_WIDTH,
        )

        w = self.window
        select_mode(w, "lattice", "Hybrid")
        page = w.stacked_widget.currentWidget()
        button = next(
            b for b in page.findChildren(QPushButton) if b.text() == "Opacity"
        )
        wrapper = button.parentWidget()
        row = containing_layout(wrapper.parentWidget().layout(), wrapper)
        self.assertEqual(HYBRID_OPACITY_ROW_TOP_GAP, row.contentsMargins().top())
        self.assertFalse(wrapper.autoFillBackground())
        self.assertEqual("", wrapper.styleSheet())
        self.assertEqual(HYBRID_OPACITY_COLLAPSED_WIDTH, wrapper.width())
        button.setChecked(True)
        self.assertEqual(HYBRID_OPACITY_PANEL_WIDTH, wrapper.width())
        self.assertTrue(button.isHidden())
        button.setChecked(False)
        self.assertEqual(HYBRID_OPACITY_COLLAPSED_WIDTH, wrapper.width())

    def test_collapsed_opacity_wrapper_keeps_right_border_visible(self) -> None:
        """The wrapper must leave paint room for the Opacity button border."""
        self.assertEqual(
            HYBRID_OPACITY_COLLAPSED_WIDTH,
            HYBRID_OPACITY_BUTTON_WIDTH + OPACITY_BORDER_GUTTER,
        )
        self.assertGreaterEqual(OPACITY_BORDER_GUTTER, 8)

    def test_old_manual_opacity_wrapper_path_does_not_return(self):
        from PySide6.QtWidgets import QPushButton

        w = self.window
        for family, mode in (("lattice", "Hybrid"), ("regions", "Region Studio")):
            if mode == "Region Studio":
                family = next(
                    key for key, modes in w.sub_tabs_by_main.items() if mode in modes
                )
            select_mode(w, family, mode)
            button = next(
                b
                for b in w.stacked_widget.currentWidget().findChildren(QPushButton)
                if b.text() == "Opacity"
            )
            wrapper = button.parentWidget()
            self.assertEqual(
                OPACITY_BORDER_GUTTER, wrapper.layout().contentsMargins().right()
            )
            self.assertEqual(HYBRID_OPACITY_COLLAPSED_WIDTH, wrapper.width())

    def test_opacity_button_keeps_shared_fixed_size(self):
        from ui_components.opacity_control import make_opacity_button
        from ui_components.opacity_control_constants import (
            OPACITY_BUTTON_WIDTH,
            OPACITY_BUTTON_HEIGHT,
        )
        from ui_components.button_layout import should_keep_button_size

        button = make_opacity_button("")
        self.assertTrue(button.property("_gitterburg_keep_button_size"))
        self.assertTrue(should_keep_button_size(button))
        self.assertEqual(
            (OPACITY_BUTTON_WIDTH, OPACITY_BUTTON_HEIGHT),
            (button.width(), button.height()),
        )
        button.close()
        button.deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent

        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    unittest.main()
