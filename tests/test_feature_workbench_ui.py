from __future__ import annotations

import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from PySide6.QtWidgets import QApplication, QFrame, QGroupBox, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget

from services.feature_render_memory import FeatureRenderMemory
from services.solid_primitive_constants import SOLID_BOX, SOLID_Z_NEGATIVE
from ui_components.feature_workbench import FeatureWorkbench
from ui_components.solid_primitive_toolbar import SolidPrimitiveToolbar
from ui_components.workbench_styles import workbench_stylesheet


class _WorkbenchProbe(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.main_tabs = [("lattice", "Truss Lattice"), ("tpms", "TPMS")]
        self.sub_tabs_by_main = {"lattice": ["Normal", "Gradient", "Hybrid"], "tpms": ["Normal"]}
        self.mode_titles = {"Normal": "Normal", "Gradient": "Gradient", "Hybrid": "Hybrid"}
        self.current_main_tab = "lattice"
        self.current_mode = "Normal"
        self.saved = 0
        self.feature_render_memory = FeatureRenderMemory()
        self.remembered: list[str] = []
        self.restored: list[str] = []
        self.cleared = 0
        self.current_model = None
        self.current_model_is_visual_preview = False
        self.current_product_cache_key = None
        self.status = QLabel()
        self.left_panel = QFrame()
        QVBoxLayout(self.left_panel).addWidget(QWidget())

    def switch_main_tab(self, main_tab_id: str) -> None:
        self.current_main_tab = main_tab_id

    def switch_sub_tab(self, mode: str) -> None:
        self.current_mode = mode

    def _schedule_left_panel_state_save(self) -> None:
        self.saved += 1

    def remember_feature_render(self, route_key: str) -> None:
        self.remembered.append(route_key)

    def restore_feature_render(self, route_key: str, _mode: str) -> bool:
        self.restored.append(route_key)
        return route_key == "lattice:Normal"

    def clear_feature_render(self) -> None:
        self.cleared += 1

    def _collect_mode_values(self, _mode: str) -> dict[str, object]:
        return {
            "length": 2.0, "width": 3.0, "height": 4.0,
            "mesh": 0.2, "boundary": "Cuboid", "radius": 0.0,
        }


class FeatureWorkbenchUiTest(unittest.TestCase):
    """Interactive regression checks for add, select, remove, and restore."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.qt_app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.probe = _WorkbenchProbe()
        self.workbench = FeatureWorkbench(self.probe, lambda owner, layout: None)
        self.workbench.refresh_selection()

    def test_add_feature_selects_central_route(self) -> None:
        """Adding a route must select it through the central mode state."""
        route = next(route for route in self.workbench.routes if route.key == "lattice:Gradient")
        self.workbench.add_feature(route)
        self.assertEqual("Gradient", self.probe.current_mode)
        self.assertIn(route.key, self.workbench.route_keys())
        self.assertGreater(self.probe.saved, 0)

    def test_new_way_menu_only_exposes_sequential_transformations(self) -> None:
        """The New Way command must not duplicate independent Normal generation."""
        labels = []
        for category_action in self.workbench.add_new_way_button.menu().actions():
            labels.extend(action.text() for action in category_action.menu().actions())
        self.assertEqual(["Gradient", "Hybrid"], labels)

    def test_remove_feature_removes_only_the_selected_route(self) -> None:
        """Removing an entry must preserve unrelated feature routes."""
        route = next(route for route in self.workbench.routes if route.key == "tpms:Normal")
        self.workbench.add_feature(route)
        self.workbench.remove_selected_feature()
        self.assertEqual(["lattice:Normal"], self.workbench.route_keys())

    def test_remove_last_feature_keeps_the_tree_empty(self) -> None:
        """The final feature must not be protected or recreated by synchronization."""
        self.workbench.remove_selected_feature()
        self.workbench.refresh_selection()
        self.assertEqual([], self.workbench.route_keys())
        self.assertEqual(0, self.workbench.root.childCount())

    def test_remove_selected_family_folder_removes_all_children(self) -> None:
        """Remove must delete a selected family folder and every route beneath it."""
        gradient = next(route for route in self.workbench.routes if route.key == "lattice:Gradient")
        tpms = next(route for route in self.workbench.routes if route.key == "tpms:Normal")
        self.workbench.add_feature(gradient)
        self.workbench.add_feature(tpms)
        self.workbench._select_item(self.workbench.groups["lattice"])
        self.workbench.remove_selected_feature()
        self.assertNotIn("lattice", self.workbench.groups)
        self.assertTrue(all(not key.startswith("lattice:") for key in self.workbench.route_keys()))
        self.assertEqual(["tpms:Normal"], self.workbench.route_keys())

    def test_model_root_cannot_be_removed(self) -> None:
        """The fixed Model root must remain when Remove is pressed on it."""
        self.workbench._select_item(self.workbench.root)
        self.workbench.remove_selected_feature()
        self.assertEqual(["lattice:Normal"], self.workbench.route_keys())

    def test_folder_context_action_uses_remove_folder_label(self) -> None:
        """Family folders must expose an explicit Remove Folder action."""
        self.workbench._select_item(self.workbench.groups["lattice"])
        self.assertEqual("Remove Folder", self.workbench._selected_remove_label())
        self.assertEqual("Remove Folder", self.workbench.remove_button.text())

    def test_root_selection_disables_remove_button(self) -> None:
        """The fixed project root must not present a misleading enabled Remove action."""
        self.workbench._select_item(self.workbench.root)
        self.assertFalse(self.workbench.remove_button.isEnabled())

    def test_restore_ignores_unknown_legacy_keys(self) -> None:
        """Unknown persisted keys must not create fallback features."""
        self.workbench.restore_route_keys(["tpms:Normal", "removed:Legacy"])
        self.assertIn("tpms:Normal", self.workbench.route_keys())
        self.assertNotIn("removed:Legacy", self.workbench.route_keys())

    def test_auto_mesh_is_appended_to_properties_bottom(self) -> None:
        """Auto Mesh must not return to the Feature Tree controls."""
        button = QPushButton("Auto Mesh")

        def build_auto_mesh(owner, _layout) -> None:
            owner.sticky_mesh_auto_btn = button

        workbench = FeatureWorkbench(self.probe, build_auto_mesh)
        properties_layout = self.probe.left_panel.layout()
        self.assertIs(properties_layout.itemAt(properties_layout.count() - 1).widget(), button)
        self.assertIs(button.parentWidget(), self.probe.left_panel)
        workbench.panel.deleteLater()

    def test_family_folder_is_directly_below_model_root(self) -> None:
        """Truss Lattice and TPMS must not be wrapped in a Material folder."""
        route = next(route for route in self.workbench.routes if route.key == "tpms:Normal")
        self.workbench.add_feature(route)
        self.assertEqual(["Truss Lattice", "TPMS"], [self.workbench.root.child(i).text(0) for i in range(2)])
        self.assertNotIn("Material", [self.workbench.root.child(i).text(0) for i in range(2)])

    def test_route_switch_remembers_previous_and_restores_target(self) -> None:
        """Returning to a feature must restore its latest in-memory render."""
        route = next(route for route in self.workbench.routes if route.key == "tpms:Normal")
        self.workbench.add_feature(route)
        lattice = next(route for route in self.workbench.routes if route.key == "lattice:Normal")
        self.workbench.add_feature(lattice)
        self.assertIn("lattice:Normal", self.probe.remembered)
        self.assertEqual("lattice:Normal", self.probe.restored[-1])

    def test_removed_viewport_tab_layer_does_not_return(self) -> None:
        """The right panel must stay free of the removed material tab layer."""
        root = Path(__file__).resolve().parents[1]
        layout_source = (root / "ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertNotIn("feature_view_tab", layout_source)
        self.assertFalse((root / "ui_components/feature_view_tabs.py").exists())
        self.assertFalse((root / "ui_components/feature_workspace_state.py").exists())

    def test_workspace_state_is_a_flat_route_list(self) -> None:
        """Persistence must not retain the removed Material folder schema."""
        route = next(route for route in self.workbench.routes if route.key == "tpms:Normal")
        self.workbench.add_feature(route)
        state = self.workbench.workspace_state()
        self.assertEqual(["lattice:Normal", "tpms:Normal"], state)

    def test_solid_buttons_are_fixed_icon_commands(self) -> None:
        """The experimental primitive palette must keep three stable 35 px commands."""
        self.probe.feature_workbench = self.workbench
        toolbar = SolidPrimitiveToolbar(self.probe).build()
        solid_buttons = toolbar.findChildren(QToolButton)
        groups = toolbar.findChildren(QGroupBox)
        self.assertEqual(3, len([button for button in solid_buttons if button.objectName() == "SolidPrimitiveCommand"]))
        self.assertTrue(all(button.width() == 35 and button.height() == 35 for button in solid_buttons))
        self.assertEqual(["Solid"], [group.title() for group in groups])
        self.assertNotIn("Add Solid", [label.text() for label in toolbar.findChildren(QLabel)])

    def test_command_groups_receive_one_separator_between_neighbors(self) -> None:
        """Future command families must be separated by one vertical rule."""
        toolbar = SolidPrimitiveToolbar(self.probe)
        frame = QFrame()
        layout = QHBoxLayout(frame)
        toolbar._add_groups(layout, (QGroupBox("Solid"), QGroupBox("Next")))
        separators = [item for item in frame.findChildren(QFrame) if item.objectName() == "WorkbenchGroupSeparator"]
        self.assertEqual(1, len(separators))

    def test_solid_group_title_has_gray_background(self) -> None:
        """The command-group caption must remain visibly gray over its border."""
        stylesheet = workbench_stylesheet()
        title_rule = stylesheet.split("QGroupBox#WorkbenchCommandGroup::title", 1)[1].split("}", 1)[0]
        self.assertIn("background: #D9D9D9;", title_rule)

    def test_solid_add_and_edit_preserve_classic_feature_route(self) -> None:
        """A primitive experiment must not replace the existing lattice route."""
        self.workbench.add_solid(SOLID_BOX)
        identifier = self.workbench.active_solid_id
        self.assertEqual(["lattice:Normal"], self.workbench.route_keys())
        self.assertEqual("Solids", self.workbench.solid_group.text(0))
        self.workbench.update_active_solid({"height": 32.0, "z_mode": SOLID_Z_NEGATIVE})
        self.assertEqual((-32.0, 0.0), tuple(self.probe.current_model.grid_min[2:]) + tuple(self.probe.current_model.grid_max[2:]))
        route = next(route for route in self.workbench.routes if route.key == "lattice:Normal")
        self.workbench.add_feature(route)
        self.assertEqual("lattice:Normal", self.workbench.active_route_key)
        self.assertIsNone(self.workbench.active_solid_id)
        self.assertIn(identifier, self.workbench.solid_specs)

    def test_obsolete_material_folder_state_is_not_restored(self) -> None:
        """The removed material-* settings path must not recreate old folders."""
        self.workbench.restore_route_keys({"active": "material-1", "workspaces": []})
        self.assertEqual(["lattice:Normal"], self.workbench.route_keys())

    def test_restored_empty_tree_does_not_recreate_the_current_route(self) -> None:
        """An explicitly emptied tree must survive later navigation synchronization."""
        self.workbench.restore_route_keys([])
        self.workbench.refresh_selection()
        self.assertEqual([], self.workbench.route_keys())

    def test_new_way_hybrid_captures_the_generated_predecessor(self) -> None:
        """New Way Hybrid must own the generated predecessor before route activation."""
        shape = (8, 8, 8)
        self.probe.current_model = type("Model", (), {
            "title": "Gradient Product",
            "field_view_field": np.ones(shape),
            "thickness_field": np.full(shape, 0.4),
            "solid_signed_field": np.full(shape, -0.2),
        })()
        route = next(route for route in self.workbench.routes if route.key == "lattice:Hybrid")
        self.workbench.add_feature_new_way(route)
        source = self.workbench.active_feature_source()
        self.assertIsNotNone(source)
        self.assertEqual("Gradient Product", source.name)
        self.assertEqual("Hybrid", self.probe.current_mode)
        self.assertEqual(0, self.probe.cleared)

    def test_new_way_gradient_owns_the_generated_predecessor(self) -> None:
        """New Way Gradient must inherit from the generated Normal feature."""
        self._set_generated_model()
        route = next(route for route in self.workbench.routes if route.key == "lattice:Gradient")
        self.workbench.add_feature_new_way(route)
        self.assertIsNotNone(self.workbench.active_feature_source())
        self.assertEqual("Gradient", self.probe.current_mode)

    def test_classic_hybrid_remains_independently_selectable(self) -> None:
        """Classic Add Feature must preserve the original direct Hybrid route."""
        route = next(route for route in self.workbench.routes if route.key == "lattice:Hybrid")
        self.workbench.add_feature(route)
        self.assertIn(route.key, self.workbench.route_keys())
        self.assertIsNone(self.workbench.active_feature_source())
        self.workbench.restore_route_keys(["lattice:Normal", route.key])
        self.assertIn(route.key, self.workbench.route_keys())

    def test_new_way_without_generated_source_is_rejected(self) -> None:
        """New Way must not silently fall back to independent generation."""
        route = next(route for route in self.workbench.routes if route.key == "lattice:Hybrid")
        self.workbench.add_feature_new_way(route)
        self.assertNotIn(route.key, self.workbench.route_keys())
        self.assertIn("Add Feature New Way", self.probe.status.text())

    def test_classic_add_clears_a_previous_new_way_binding(self) -> None:
        """Selecting the old path again must remove the predecessor conversion source."""
        self._set_generated_model()
        route = next(route for route in self.workbench.routes if route.key == "lattice:Hybrid")
        self.workbench.add_feature_new_way(route)
        self.workbench.add_feature(route)
        self.assertIsNone(self.workbench.active_feature_source())

    def _set_generated_model(self) -> None:
        shape = (8, 8, 8)
        self.probe.current_model = type("Model", (), {
            "title": "Normal Product", "field_view_field": np.ones(shape),
            "thickness_field": np.full(shape, 0.4),
            "solid_signed_field": np.full(shape, -0.2),
        })()


if __name__ == "__main__":
    unittest.main()
