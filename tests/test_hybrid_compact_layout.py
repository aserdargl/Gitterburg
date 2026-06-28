from __future__ import annotations

import unittest
from pathlib import Path


class HybridCompactLayoutTest(unittest.TestCase):
    """Regression checks for the compact Hybrid settings column."""

    def test_collapsed_opacity_control_does_not_reserve_slider_width(self) -> None:
        """The collapsed Opacity button must reserve only its visible button width."""
        source = _source("ui_components/fusion_pages.py")
        self.assertIn("opacity_wrap.setFixedSize(HYBRID_OPACITY_COLLAPSED_WIDTH, 25)", source)
        self.assertIn("opacity_wrap.setFixedWidth(HYBRID_OPACITY_PANEL_WIDTH)", source)
        self.assertIn("count_row.addSpacing(HYBRID_REGION_ACTION_GAP)", source)


def _source(relative_path: str) -> str:
    return (Path(__file__).resolve().parents[1] / relative_path).read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
