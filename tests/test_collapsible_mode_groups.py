from __future__ import annotations

import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication, QLabel

from ui_components.collapsible_group_box import CollapsibleGroupBox
from ui_components.mode_pages import ModePageBuilder


ROOT = Path(__file__).resolve().parents[1]


class CollapsibleModeGroupsTest(unittest.TestCase):
    """Regression checks for shared collapsible mode-page groups."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_make_group_returns_collapsible_group(self) -> None:
        """Mode pages must build parameter clusters through the shared collapsible group."""
        builder = ModePageBuilder(_FakeApp())
        group = builder._make_group("Geometry Parameters")
        child = QLabel("Length")
        group.layout().addWidget(child)

        group.setChecked(False)

        self.assertIsInstance(group, CollapsibleGroupBox)
        self.assertFalse(child.isVisible())
        self.assertTrue(group.title().startswith(">  "))

    def test_shared_collapsible_group_titles_are_black_and_larger(self) -> None:
        """Clickable mode cluster headers must keep black, larger title text."""
        from constants import COLLAPSIBLE_GROUP_INDICATOR_STYLE

        self.assertIn("QGroupBox { color: #18212F", COLLAPSIBLE_GROUP_INDICATOR_STYLE)
        self.assertIn("QGroupBox::title", COLLAPSIBLE_GROUP_INDICATOR_STYLE)
        self.assertIn("color: #18212F", COLLAPSIBLE_GROUP_INDICATOR_STYLE)
        self.assertIn("font-size: 12px", COLLAPSIBLE_GROUP_INDICATOR_STYLE)

    def test_parameter_menu_does_not_own_lined_group_titles(self) -> None:
        """Lined cluster titles must stay on the shared collapsible group owner."""
        source = (ROOT / "ui_components" / "parameter_menu_group.py").read_text(encoding="utf-8")

        self.assertNotIn("_header_style", source)
        self.assertNotIn("title_as_header", source)
        self.assertNotIn("color:#2F2414", source)

    def test_multiple_geometry_uses_shared_group_factory(self) -> None:
        """Multiple geometry parameters must not restore a local non-collapsible group path."""
        source = (ROOT / "ui_components" / "multiple_page.py").read_text(encoding="utf-8")
        geometry_block = source.split("def _add_multiple_structure_group", 1)[1]
        geometry_block = geometry_block.split("def _add_multiple_shared_geometry_toggle", 1)[0]
        self.assertIn("self._make_group(PAGE_TITLES[\"EN\"][\"parameters\"])", geometry_block)
        self.assertNotIn("QGroupBox", geometry_block)

    def test_fusion_does_not_restore_geometry_parameters_group(self) -> None:
        """Fusion must retain mesh state without recreating the empty parameter card."""
        source = (ROOT / "ui_components" / "fusion_pages.py").read_text(encoding="utf-8")
        page_block = source.split("def create_sequential_merge_page", 1)[1]

        self.assertIn("params = None if is_fusion else builder._make_group", page_block)
        self.assertIn("mesh_state_host = QWidget() if is_fusion else None", page_block)
        self.assertIn("if params is not None and mode != ADVANCED_ASSEMBLY_MODE:", page_block)

    def test_make_group_has_no_legacy_fixed_layout_path(self) -> None:
        """The old plain QGroupBox layout path must not return."""
        source = (ROOT / "ui_components" / "mode_page_equation_mixin.py").read_text(encoding="utf-8")
        make_group_block = source.split("def _make_group", 1)[1]
        make_group_block = make_group_block.split("def _create_equation_group", 1)[0]
        self.assertIn("create_collapsible_group_box(title)", make_group_block)
        self.assertNotIn("QGroupBox(title)", make_group_block)
        self.assertNotIn("setContentsMargins(8, 11, 8, 8)", make_group_block)

    def test_unit_cell_geometry_is_a_standalone_parameter_group(self) -> None:
        """Metric inputs must not reintroduce a group nested in Geometry Parameters."""
        controls = (ROOT / "ui_components" / "unit_cell_geometry_controls.py").read_text(encoding="utf-8")
        pages = (ROOT / "ui_components" / "mode_pages.py").read_text(encoding="utf-8")
        fields = (ROOT / "ui_components" / "mode_page_fields_mixin.py").read_text(encoding="utf-8")

        self.assertIn('UNIT_CELL_GROUP_TITLE = "Unit Cell Geometry Parameters"', controls)
        self.assertIn("create_unit_cell_geometry_group(self, mode)", fields)
        self.assertIn("self._sync_unit_cell_geometry_group(mode)", pages)
        self.assertNotIn("create_unit_cell_geometry_group", pages)
        self.assertNotIn("add_unit_cell_geometry_controls", pages)
        self.assertNotIn("layout.addWidget(group)", controls)

    def test_unit_cell_group_creation_blocks_reentrant_duplicates(self) -> None:
        """Selector signals must not create a second metric group while the first builds."""
        fields = (ROOT / "ui_components" / "mode_page_fields_mixin.py").read_text(encoding="utf-8")
        block = fields.split("def _add_unit_cell_geometry_group", 1)[1]
        block = block.split("def _remove_unit_cell_geometry_group", 1)[0]
        self.assertIn('geometry["group"] = _UNIT_CELL_GROUP_BUILDING', block)
        self.assertLess(block.index("_UNIT_CELL_GROUP_BUILDING"), block.index("create_unit_cell_geometry_group"))

    def test_removed_unit_cell_group_hides_before_deferred_delete(self) -> None:
        """A family refresh must not leave the replaced metric group visibly overpainted."""
        fields = (ROOT / "ui_components" / "mode_page_fields_mixin.py").read_text(encoding="utf-8")
        block = fields.split("def _remove_unit_cell_geometry_group", 1)[1]
        block = block.split("def _add_graded_mode_selector", 1)[0]
        self.assertLess(block.index("group.hide()"), block.index("group.deleteLater()"))

    def test_mode_tab_groups_do_not_restore_direct_group_boxes(self) -> None:
        """Mode-tab clusters must stay wired to the shared collapsible group owner."""
        paths = (
            "advanced_pages.py",
            "custom_pages.py",
            "fusion_pages.py",
            "mode_page_core_mixin.py",
            "mode_page_equation_mixin.py",
            "mode_pages.py",
            "multiple_page.py",
            "porous_pages.py",
            "texture_studio_mixin.py",
        )
        for name in paths:
            source = (ROOT / "ui_components" / name).read_text(encoding="utf-8")
            self.assertNotIn("QGroupBox(", source, name)


class _FakeApp:
    pass


if __name__ == "__main__":
    unittest.main()
