from __future__ import annotations

import unittest
from pathlib import Path

from ui_components.hybrid_layout_constants import HYBRID_OPACITY_BUTTON_WIDTH, HYBRID_OPACITY_COLLAPSED_WIDTH
from ui_components.opacity_control_constants import OPACITY_BORDER_GUTTER


class HybridCompactLayoutTest(unittest.TestCase):
    """Regression checks for the compact Hybrid settings column."""

    def test_collapsed_opacity_control_does_not_reserve_slider_width(self) -> None:
        """The Opacity control must stay off the group-title divider line."""
        source = _source("ui_components/fusion_pages.py")
        self.assertIn("opacity_row = QHBoxLayout()", source)
        self.assertIn("opacity_row.setContentsMargins(0, HYBRID_OPACITY_ROW_TOP_GAP, 0, 0)", source)
        self.assertIn("region_layout.addLayout(opacity_row)", source)
        self.assertNotIn("opacity_wrap.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)", source)
        self.assertIn("opacity_wrap.setFixedWidth(HYBRID_OPACITY_PANEL_WIDTH)", source)
        self.assertIn("opacity_wrap = make_opacity_wrap(opacity_btn, opacity_panel)", source)
        self.assertNotIn("count_row.addWidget(opacity_wrap)", source)

    def test_collapsed_opacity_wrapper_keeps_right_border_visible(self) -> None:
        """The wrapper must leave paint room for the Opacity button border."""
        self.assertEqual(HYBRID_OPACITY_COLLAPSED_WIDTH, HYBRID_OPACITY_BUTTON_WIDTH + OPACITY_BORDER_GUTTER)
        self.assertGreaterEqual(OPACITY_BORDER_GUTTER, 8)

    def test_old_manual_opacity_wrapper_path_does_not_return(self) -> None:
        """Opacity controls must use the shared wrapper instead of local layout copies."""
        combined = _source("ui_components/fusion_pages.py") + _source("ui_components/region_studio_mixin.py")
        self.assertNotIn("opacity_wrap_layout = QHBoxLayout(opacity_wrap)", combined)
        self.assertGreaterEqual(combined.count("make_opacity_wrap(opacity_btn, opacity_panel)"), 2)

    def test_opacity_button_keeps_shared_fixed_size(self) -> None:
        """Global button normalization must not resize the shared Opacity button."""
        source = _source("ui_components/opacity_control.py")
        self.assertIn('button.setProperty("_gitterburg_keep_button_size", True)', source)
        self.assertIn("button.setFixedSize(OPACITY_BUTTON_WIDTH, OPACITY_BUTTON_HEIGHT)", source)


def _source(relative_path: str) -> str:
    return (Path(__file__).resolve().parents[1] / relative_path).read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
