from __future__ import annotations

import unittest
from pathlib import Path

from mode_catalog import MODE_TITLES, SUB_TABS
from services.cad_sketch_mode import CAD_SKETCH_MODE
from services.cad_structure_modes import CAD_STRUCTURE_MODES


ROOT = Path(__file__).resolve().parents[1]


class CadNavigationLayoutTest(unittest.TestCase):
    """Regression checks for CAD sub-tab navigation layout."""

    def test_cad_sub_tabs_use_standard_navigation_path(self) -> None:
        """CAD sub-tabs must use the shared temporary horizontal strip."""
        source = (ROOT / "ui_components" / "navigation.py").read_text(encoding="utf-8")
        self.assertNotIn("CADSubTabGroup", source)
        self.assertNotIn("CAD Settings", source)
        self.assertNotIn("CAD_SUB_TAB_HEIGHT", source)
        self.assertNotIn('current_main_tab == "regions"', source)
        self.assertIn("button = self._build_sub_tab_button(mode)", source)
        self.assertIn("self.app.sub_tab_buttons[mode] = button", source)
        self.assertNotIn("QComboBox", source)

    def test_cad_catalog_keeps_expected_sub_tabs(self) -> None:
        """CAD must keep Region Studio and Contacts while sharing the standard row."""
        self.assertEqual(["Region Studio", CAD_SKETCH_MODE, *CAD_STRUCTURE_MODES, "Contacts"], SUB_TABS["regions"])

    def test_region_studio_uses_compact_display_name(self) -> None:
        """CAD navigation must display the Region Studio mode as Studio."""
        self.assertEqual("Studio", MODE_TITLES["Region Studio"])


if __name__ == "__main__":
    unittest.main()
