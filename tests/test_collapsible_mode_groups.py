from __future__ import annotations

from source_behavior_fixtures import behavior_window  # noqa: F401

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
        from ui_components.parameter_menu_group import create_parameter_menu_group
        from PySide6.QtWidgets import QGroupBox
        host, layout, button = create_parameter_menu_group("Parameters")
        self.assertEqual([], host.findChildren(QGroupBox))
        self.assertTrue(layout.parentWidget().isHidden())
        button.click()
        self.assertFalse(layout.parentWidget().isHidden())
        self.assertNotIn("color:#2F2414", button.styleSheet())



    def test_make_group_has_no_legacy_fixed_layout_path(self) -> None:
        builder = ModePageBuilder(_FakeApp())
        group = builder._make_group("Parameters")
        self.assertIsInstance(group, CollapsibleGroupBox)
        group.setChecked(False)
        self.assertFalse(group.isChecked())
        self.assertNotEqual((8, 11, 8, 8), group.layout().getContentsMargins())


    def test_unit_cell_group_creation_blocks_reentrant_duplicates(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
        page, anchor, group = QWidget(), QWidget(), QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(anchor)
        geometry = {"group": None, "layout": layout, "before": anchor}
        host = ModePageBuilder(SimpleNamespace(page_meta={"Normal": {"unit_cell_geometry": geometry}}))
        def build(*args):
            ModePageFieldsMixin._add_unit_cell_geometry_group(host, "Normal")
            yield
            return group
        with patch("ui_components.unit_cell_geometry_controls.create_unit_cell_geometry_group_steps", side_effect=build) as factory:
            ModePageFieldsMixin._add_unit_cell_geometry_group(host, "Normal")
        factory.assert_called_once_with(host, "Normal", page)
        self.assertIs(group, geometry["group"])
        self.assertEqual(2, layout.count())

    def test_removed_unit_cell_group_hides_before_deferred_delete(self) -> None:
        from types import SimpleNamespace
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
        page, group = QWidget(), QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(group)
        group.show()
        geometry = {"group": group, "layout": layout}
        host = SimpleNamespace(app=SimpleNamespace(page_meta={"Normal": {"unit_cell_geometry": geometry}}, inputs={}, input_meta={}))
        ModePageFieldsMixin._remove_unit_cell_geometry_group(host, "Normal")
        self.assertTrue(group.isHidden())
        self.assertEqual(-1, layout.indexOf(group))
        self.assertIsNone(geometry["group"])

    def test_mode_tab_groups_do_not_restore_direct_group_boxes(self) -> None:
        """Architecture: page factories must use the shared group owner."""
        import ast
        paths = ("advanced_pages.py", "custom_pages.py", "fusion_pages.py", "mode_page_core_mixin.py", "mode_page_equation_mixin.py", "mode_pages.py", "multiple_page.py", "porous_pages.py", "texture_studio_mixin.py")
        for name in paths:
            tree = ast.parse((ROOT / "ui_components" / name).read_text(encoding="utf-8"))
            calls = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
            self.assertFalse(any(isinstance(call, ast.Name) and call.id == "QGroupBox" for call in calls), name)


class _FakeApp:
    pass


if __name__ == "__main__":
    unittest.main()


def test_fusion_does_not_restore_geometry_parameters_group(window):
    window.switch_main_tab("fusion")
    mode = window.current_mode
    assert window.page_meta[mode]["section_titles"]["parameters"] is None
    assert f"{mode}_mesh" in window.inputs
    assert not window.inputs[f"{mode}_mesh"].isVisible()


def test_multiple_geometry_uses_shared_group_factory(window):
    from services.multiple_design_constants import MULTIPLE_MODE
    window.switch_main_tab("lattice")
    window.switch_sub_tab(MULTIPLE_MODE)
    row = window.input_meta["Multiple_lx"]["row"]
    group = row.parentWidget()
    while group is not None and not isinstance(group, CollapsibleGroupBox):
        group = group.parentWidget()
    assert isinstance(group, CollapsibleGroupBox)
    assert "Parameters" in group.title()


def test_unit_cell_geometry_is_a_standalone_parameter_group(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    window.page_builder._add_unit_cell_geometry_group("Normal")
    geometry = window.page_meta["Normal"]["unit_cell_geometry"]
    group = geometry["group"]
    assert isinstance(group, CollapsibleGroupBox)
    assert "Unit Cell Geometry Parameters" in group.title()
    assert geometry["layout"].indexOf(group) >= 0
    parameters = window.page_meta["Normal"]["section_titles"]["parameters"]
    assert not parameters.isAncestorOf(group)
