from __future__ import annotations

import unittest
from pathlib import Path

from mode_catalog import MODE_TITLES, SUB_TABS


ROOT = Path(__file__).resolve().parents[1]


class CadNavigationLayoutTest(unittest.TestCase):
    """Regression checks for CAD sub-tab navigation layout."""

    def test_cad_sub_tabs_use_standard_navigation_path(self) -> None:
        """CAD sub-tabs must use the shared horizontal strip."""
        source = (ROOT / "ui_components" / "navigation.py").read_text(encoding="utf-8")
        self.assertNotIn("CADSubTabGroup", source)
        self.assertNotIn("CAD Settings", source)
        self.assertNotIn("CAD_SUB_TAB_HEIGHT", source)
        self.assertNotIn('current_main_tab == "regions"', source)
        self.assertIn("button = self._build_sub_tab_button(mode)", source)
        self.assertIn("self.app.sub_tab_buttons[mode] = button", source)
        self.assertNotIn("QComboBox", source)
        self.assertIn("widget.hide()", source)

    def test_cad_catalog_keeps_expected_sub_tabs(self) -> None:
        """CAD must expose only Studio and Contacts."""
        self.assertEqual(["Region Studio", "Contacts"], SUB_TABS["regions"])

    def test_region_studio_uses_compact_display_name(self) -> None:
        """CAD navigation must display the Region Studio mode as Studio."""
        self.assertEqual("Studio", MODE_TITLES["Region Studio"])

    def test_removed_cad_sub_tabs_have_no_registry_or_page_fallback(self) -> None:
        """Removed CAD modes must not return through a hidden route."""
        registry = (ROOT / "ui_components" / "mode_page_registry.py").read_text(encoding="utf-8")
        pages = (ROOT / "ui_components" / "mode_pages.py").read_text(encoding="utf-8")
        self.assertNotIn("CAD_STRUCTURE", registry + pages)
        self.assertNotIn("_create_cad_structure_page", registry + pages)
        self.assertNotIn("_create_cad_sketch_page", registry + pages)

    def test_region_family_selection_uses_one_dropdown_path(self) -> None:
        """Studio family selection must not restore the duplicate quick buttons."""
        source = (ROOT / "ui_components" / "region_studio_contacts_mixin.py").read_text(encoding="utf-8")
        self.assertIn("family = _LightPopupComboBox()", source)
        self.assertIn("family.addItem(label, key)", source)
        self.assertNotIn("quick_buttons", source)
        self.assertNotIn("quick_btn", source)


if __name__ == "__main__":
    unittest.main()
