from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pyvista as pv

from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from services.feature_render_memory import FeatureRenderMemory
from services.solid_primitive_constants import (
    SOLID_BOX,
    SOLID_SURFACE_SELECTED,
    SOLID_SURFACE_XY,
    SOLID_SURFACE_YZ,
)
from services.solid_surface_reference import SolidSurfaceReference
from services.surface_interaction_constants import SURFACE_SELECT_BUTTON_LABEL
from ui_components.feature_workbench import FeatureWorkbench
from ui_components.sequential_page_state import create_sequential_pages


import pytest
from source_behavior_fixtures import clean_widgets  # noqa: F401

pytestmark = pytest.mark.usefixtures("clean_widgets")


class _WorkbenchProbe(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.main_tabs = [("lattice", "Truss Lattice"), ("tpms", "TPMS")]
        self.sub_tabs_by_main = {
            "lattice": ["Normal", "Gradient", "Hybrid"],
            "tpms": ["Normal"],
        }
        self.mode_titles = {
            "Normal": "Normal",
            "Gradient": "Gradient",
            "Hybrid": "Hybrid",
        }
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
        self.inputs = {}
        self.sequential_pages = create_sequential_pages()
        self.generation_requests = []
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

    def run_generator(self, mode: str, preview: bool = False) -> None:
        self.generation_requests.append((mode, preview))

    def _collect_mode_values(self, _mode: str) -> dict[str, object]:
        return {
            "length": 2.0,
            "width": 3.0,
            "height": 4.0,
            "mesh": 0.2,
            "boundary": "Cuboid",
            "radius": 0.0,
        }


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class FeatureWorkbenchUiTest(unittest.TestCase):
    """Interactive regression checks for add, select, remove, and restore."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    @classmethod
    def setUpClass(cls) -> None:
        cls.qt_app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.probe = _WorkbenchProbe()
        self.workbench = FeatureWorkbench(self.probe, lambda owner, layout, rail: None)
        self.workbench.refresh_selection()

    def test_add_feature_selects_central_route(self) -> None:
        """Adding a route must select it through the central mode state."""
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Gradient"
        )
        self.workbench.add_feature(route)
        self.assertEqual("Gradient", self.probe.current_mode)
        self.assertIn(route.key, self.workbench.route_keys())
        self.assertGreater(self.probe.saved, 0)

    def test_selection_refresh_does_not_reenter_an_initialized_route(self) -> None:
        """Refreshing the current feature must preserve its controls and values."""
        from unittest.mock import patch

        self.probe._created_mode_pages = {self.probe.current_mode}
        with (
            patch.object(self.probe, "switch_main_tab") as main,
            patch.object(self.probe, "switch_sub_tab") as sub,
        ):
            self.workbench.refresh_selection()
            main.assert_not_called()
            sub.assert_not_called()
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Gradient"
        )
        self.workbench.add_feature(route)
        self.assertEqual("Gradient", self.probe.current_mode)

    def test_single_add_menu_owns_current_model_transformations(self) -> None:
        """One Add Feature control must own the sequential transformation path."""
        actions = self.workbench.add_button.menu().actions()
        current_model = next(
            action.menu() for action in actions if action.text() == "From Current Model"
        )
        labels = [action.text() for action in current_model.actions()]
        self.assertEqual(["Gradient", "Hybrid"], labels)
        self.assertEqual("From Current Model", actions[0].text())
        self.assertNotIn("Solid", [action.text() for action in actions])
        self.assertFalse(hasattr(self.workbench, "add_new_way_button"))

    def test_remove_feature_removes_only_the_selected_route(self) -> None:
        """Removing an entry must preserve unrelated feature routes."""
        route = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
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
        gradient = next(
            route for route in self.workbench.routes if route.key == "lattice:Gradient"
        )
        tpms = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
        self.workbench.add_feature(gradient)
        self.workbench.add_feature(tpms)
        self.workbench._select_item(self.workbench.groups["lattice"])
        self.workbench.remove_selected_feature()
        self.assertNotIn("lattice", self.workbench.groups)
        self.assertTrue(
            all(not key.startswith("lattice:") for key in self.workbench.route_keys())
        )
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

    def test_auto_mesh_is_appended_below_feature_tree(self) -> None:
        """Auto Mesh must stay in the Feature Tree pane, outside Properties."""
        button = QPushButton("Auto Mesh")

        def build_auto_mesh(owner, layout, rail) -> None:
            # Command-bar builders own the placement of the feature action rail.
            owner.sticky_mesh_auto_btn = button
            layout.addLayout(rail)
            rail.addWidget(button)

        workbench = FeatureWorkbench(self.probe, build_auto_mesh)
        tree_panel = workbench.command_bar
        rail_layout = tree_panel.layout().itemAt(0).layout()
        widgets = [
            rail_layout.itemAt(index).widget() for index in range(rail_layout.count())
        ]
        self.assertIn(button, widgets)
        self.assertIs(button.parentWidget(), tree_panel)
        self.assertIsNot(button.parentWidget(), self.probe.left_panel)
        self.assertIs(button, workbench.auto_mesh_button)
        workbench.panel.deleteLater()

    def test_feature_tree_button_opens_the_operation_window(self) -> None:
        """The removed inline tree must reopen through its vertical rail button."""
        tree_panel = self.workbench.command_bar
        self.assertIsNot(self.workbench.tree.parentWidget(), tree_panel)
        self.workbench.history_button.click()
        QApplication.processEvents()
        self.assertTrue(self.workbench.history_dialog.isVisible())

    def test_vertical_rail_uses_the_requested_action_labels(self) -> None:
        """The old Turkish surface label and prefixed Add label must not return."""
        self.assertEqual("Add Feature", self.workbench.add_button.text())
        self.assertEqual("Select Surface", SURFACE_SELECT_BUTTON_LABEL)

    def test_history_window_remove_uses_the_central_remove_path(self) -> None:
        """Remove must delete the selected model through the shared path."""
        route = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
        self.workbench.add_feature(route)
        self.workbench.history_dialog.remove_button.click()
        self.assertEqual(["lattice:Normal"], self.workbench.route_keys())

    def test_feature_rail_commands_fit_their_labels(self) -> None:
        """Commands must retain enough room for their text and menu indicator."""
        self.workbench.command_bar.resize(900, 50)
        self.workbench.command_bar.show()
        QApplication.processEvents()
        from ui_components.command_bar import command_button_width

        for button in (self.workbench.add_button, self.workbench.remove_button):
            self.assertGreaterEqual(button.width(), command_button_width(button, True))
        self.assertGreater(
            self.workbench.add_button.width(), self.workbench.add_button.height()
        )

    def test_family_folder_is_directly_below_model_root(self) -> None:
        """Truss Lattice and TPMS must not be wrapped in a Material folder."""
        route = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
        self.workbench.add_feature(route)
        self.assertEqual(
            ["Truss Lattice", "TPMS"],
            [self.workbench.root.child(i).text(0) for i in range(2)],
        )
        self.assertNotIn(
            "Material", [self.workbench.root.child(i).text(0) for i in range(2)]
        )

    def test_route_switch_remembers_previous_and_restores_target(self) -> None:
        """Returning to a feature must restore its latest in-memory render."""
        route = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
        self.workbench.add_feature(route)
        lattice = next(
            route for route in self.workbench.routes if route.key == "lattice:Normal"
        )
        self.workbench.add_feature(lattice)
        self.assertIn("lattice:Normal", self.probe.remembered)
        self.assertEqual("lattice:Normal", self.probe.restored[-1])

    def test_removed_viewport_tab_layer_does_not_return(self):
        from pathlib import Path

        self.assertFalse(Path("ui_components/feature_view_tabs.py").exists())
        self.assertFalse(Path("ui_components/feature_workspace_state.py").exists())
        from PySide6.QtWidgets import QTabWidget, QTabBar

        w = self.window
        self.assertFalse(hasattr(w, "feature_view_tab"))
        self.assertEqual([], w.preview_container.findChildren(QTabWidget))
        self.assertEqual([], w.preview_container.findChildren(QTabBar))

    def test_workspace_state_is_a_flat_route_list(self) -> None:
        """Persistence must not retain the removed Material folder schema."""
        route = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
        self.workbench.add_feature(route)
        state = self.workbench.workspace_state()
        self.assertEqual(["lattice:Normal", "tpms:Normal"], state)

    def test_selected_surface_and_dimensions_commit_only_on_apply(self) -> None:
        """A viewport face reference and edited dimensions must commit together."""
        self.workbench.begin_solid(SOLID_BOX)
        reference = SolidSurfaceReference(
            SOLID_SURFACE_SELECTED,
            (7.0, 8.0, 9.0),
            (1.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
        )
        self.workbench.solid_properties.set_surface_reference(reference)
        self.workbench.solid_properties.controls["height"].setValue(12.0)
        self.workbench.solid_properties._apply()
        spec = self.workbench.solid_specs[self.workbench.active_solid_id]
        self.assertEqual(SOLID_SURFACE_SELECTED, spec.surface)
        self.assertEqual((7.0, 8.0, 9.0), spec.support_origin)
        self.assertEqual(12.0, spec.height)

    def test_new_solid_uses_the_persistent_viewport_surface(self) -> None:
        """A selected viewport surface must become the next Solid support automatically."""
        reference = SolidSurfaceReference(
            SOLID_SURFACE_SELECTED,
            (3.0, 4.0, 5.0),
            (0.0, 0.0, 1.0),
            (1.0, 0.0, 0.0),
        )
        self.probe.selected_surface_reference = reference
        self.probe.selected_surface_mesh = pv.Plane(
            center=(3.0, 4.0, 5.0)
        ).triangulate()
        self.probe.selected_surface_actor = object()
        self.workbench.begin_solid(SOLID_BOX)
        self.assertTrue(self.workbench.solid_properties._spec.support_selected)
        self.assertEqual(
            (3.0, 4.0, 5.0), self.workbench.solid_properties._spec.support_origin
        )

    def test_empty_viewport_click_releases_the_solid_surface_draft(self) -> None:
        """Clearing the global selection must make Selected Surface uncommittable again."""
        self.workbench.begin_solid(SOLID_BOX)
        reference = SolidSurfaceReference(
            SOLID_SURFACE_SELECTED,
            (3.0, 4.0, 5.0),
            (0.0, 0.0, 1.0),
            (1.0, 0.0, 0.0),
        )
        self.workbench.on_viewport_surface_changed(reference, object(), object())
        self.workbench.on_viewport_surface_changed(None, None, None)
        self.assertFalse(self.workbench.solid_properties._spec.support_selected)

    def test_every_committed_solid_remains_in_the_shared_viewport(self) -> None:
        """Rendering one active Solid must retain every sibling as a selectable actor."""
        first = self.workbench._new_solid_spec(SOLID_BOX, SOLID_SURFACE_XY)
        second = self.workbench._new_solid_spec(SOLID_BOX, SOLID_SURFACE_XY)
        self.workbench.solid_specs = {
            first.identifier: first,
            second.identifier: second,
        }
        self.probe.plotter = _PlotterProbe()
        self.probe.current_color = "#3B5323"
        self.probe.current_region_vedo_meshes = []
        self.probe.current_region_mesh_actors = []
        self.probe._sync_surface_interaction_targets = lambda: None
        self.workbench._add_inactive_solid_actors(first.identifier, reset_camera=False)
        self.assertEqual(1, len(self.probe.current_region_mesh_actors))
        self.assertEqual(1, len(self.probe.plotter.actors))

    def test_solid_add_and_edit_preserve_classic_feature_route(self) -> None:
        """A primitive experiment must not replace the existing lattice route."""
        self.workbench.add_solid(SOLID_BOX, SOLID_SURFACE_XY)
        identifier = self.workbench.active_solid_id
        self.assertEqual(["lattice:Normal"], self.workbench.route_keys())
        self.assertEqual("Solids", self.workbench.solid_group.text(0))
        self.workbench.update_active_solid(
            {"height": 32.0, "surface": SOLID_SURFACE_YZ}
        )
        self.assertEqual(
            (-16.0, 16.0),
            (
                self.probe.current_model.grid_min[0],
                self.probe.current_model.grid_max[0],
            ),
        )
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Normal"
        )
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
        self.probe.current_model = type(
            "Model",
            (),
            {
                "title": "Gradient Product",
                "field_view_field": np.ones(shape),
                "thickness_field": np.full(shape, 0.4),
                "solid_signed_field": np.full(shape, -0.2),
            },
        )()
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Hybrid"
        )
        self.workbench.add_feature_new_way(route)
        source = self.workbench.active_feature_source()
        self.assertIsNotNone(source)
        self.assertEqual("Gradient Product", source.name)
        self.assertEqual("Hybrid", self.probe.current_mode)
        self.assertEqual(0, self.probe.cleared)

    def test_new_way_gradient_owns_the_generated_predecessor(self) -> None:
        """New Way Gradient must inherit from the generated Normal feature."""
        self._set_generated_model()
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Gradient"
        )
        self.workbench.add_feature_new_way(route)
        self.assertIsNotNone(self.workbench.active_feature_source())
        self.assertEqual("Gradient", self.probe.current_mode)

    def test_post_mesh_twist_cannot_silently_feed_hybrid(self) -> None:
        """A deformed mesh must not masquerade as its undeformed implicit field."""
        self._set_generated_model()
        self.probe._collect_mode_values = lambda _mode: {
            "length": 2.0,
            "width": 3.0,
            "height": 4.0,
            "mesh": 0.2,
            "boundary": "Cuboid",
            "radius": 0.0,
            "twist_after_generated": True,
        }
        self.assertFalse(self.workbench.add_feature_from_current("Hybrid"))
        self.assertIn("field-space Twist", self.probe.status.text())

    def test_normal_gradient_field_twist_hybrid_chain(self) -> None:
        """The requested staged field chain must preserve its Twist settings."""
        self._set_generated_model()
        self.assertTrue(self.workbench.add_feature_from_current("Gradient"))
        self._set_generated_model()
        self.probe._collect_mode_values = lambda _mode: {
            "length": 2.0,
            "width": 3.0,
            "height": 4.0,
            "mesh": 0.2,
            "boundary": "Cuboid",
            "radius": 0.0,
            "twist_enabled": True,
            "twist_after_generated": False,
        }
        self.assertTrue(self.workbench.add_feature_from_current("Hybrid"))
        self.assertTrue(
            self.workbench.active_feature_source().base_values["twist_enabled"]
        )

    def test_classic_hybrid_remains_independently_selectable(self) -> None:
        """Classic Add Feature must preserve the original direct Hybrid route."""
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Hybrid"
        )
        self.workbench.add_feature(route)
        self.assertIn(route.key, self.workbench.route_keys())
        self.assertIsNone(self.workbench.active_feature_source())
        self.workbench.restore_route_keys(["lattice:Normal", route.key])
        self.assertIn(route.key, self.workbench.route_keys())

    def test_new_way_without_generated_source_is_rejected(self) -> None:
        """New Way must not silently fall back to independent generation."""
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Hybrid"
        )
        self.workbench.add_feature_new_way(route)
        self.assertNotIn(route.key, self.workbench.route_keys())
        self.assertIn("Add Feature New Way", self.probe.status.text())

    def test_classic_add_clears_a_previous_new_way_binding(self) -> None:
        """Selecting the old path again must remove the predecessor conversion source."""
        self._set_generated_model()
        route = next(
            route for route in self.workbench.routes if route.key == "lattice:Hybrid"
        )
        self.workbench.add_feature_new_way(route)
        self.workbench.add_feature(route)
        self.assertIsNone(self.workbench.active_feature_source())

    def test_search_matches_families_and_preserves_active_model(self) -> None:
        tpms = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
        self.workbench.add_feature(tpms)
        self.workbench.history_dialog.search.setText("truss")
        self.assertTrue(self.workbench.groups["tpms"].isHidden())
        self.assertFalse(self.workbench.items["lattice:Normal"].isHidden())
        self.assertEqual("tpms:Normal", self.workbench.active_route_key)
        self.assertFalse(self.workbench.history_dialog.remove_button.isEnabled())
        self.workbench.history_dialog.active_button.click()
        self.assertEqual("", self.workbench.history_dialog.search.text())
        self.assertIs(self.workbench.tree.currentItem(), self.workbench.items[tpms.key])

    def test_active_marker_updates_when_a_model_is_selected(self) -> None:
        route = next(
            route for route in self.workbench.routes if route.key == "tpms:Normal"
        )
        self.workbench.add_feature(route)
        self.workbench.tree.setCurrentItem(self.workbench.items["lattice:Normal"])
        self.assertEqual("Active", self.workbench.items["lattice:Normal"].text(1))
        self.assertEqual("", self.workbench.items[route.key].text(1))
        self.assertEqual("Normal", self.probe.current_mode)
        self.assertEqual("lattice", self.probe.current_main_tab)

    def test_navigator_shows_captured_source_and_can_search_it(self) -> None:
        self._set_generated_model()
        self.workbench.add_feature_from_current("Hybrid")
        self.assertEqual(
            "Normal Product", self.workbench.items["lattice:Hybrid"].text(2)
        )
        self.workbench.history_dialog.search.setText("Normal Product")
        self.assertFalse(self.workbench.items["lattice:Hybrid"].isHidden())
        self.assertTrue(self.workbench.items["lattice:Normal"].isHidden())

    def test_removing_active_solid_selects_remaining_solid(self) -> None:
        self.workbench.add_solid(SOLID_BOX, SOLID_SURFACE_XY)
        first = self.workbench.active_solid_id
        self.workbench.add_solid(SOLID_BOX, SOLID_SURFACE_XY)
        self.workbench.history_dialog.remove_button.click()
        self.assertEqual(first, self.workbench.active_solid_id)
        self.assertEqual("Active", self.workbench.solid_items[first].text(1))

    def test_empty_restore_clears_stale_actions_and_viewport(self) -> None:
        self.workbench.restore_route_keys([])
        self.assertIsNone(self.workbench.active_route_key)
        self.assertFalse(self.workbench.history_dialog.active_button.isEnabled())
        self.assertFalse(self.workbench.history_dialog.remove_button.isEnabled())
        self.assertEqual("Models (0)", self.workbench.history_dialog.summary.text())
        self.assertGreater(self.probe.cleared, 0)

    def test_navigator_add_uses_existing_generation_route(self) -> None:
        menu = self.workbench.history_dialog.add_button.menu()
        actions = menu.actions()
        family = next(action.menu() for action in actions if action.text() == "TPMS")
        family.actions()[0].trigger()
        self.assertEqual("tpms:Normal", self.workbench.active_route_key)
        self.assertGreater(self.probe.saved, 0)

    def _set_generated_model(self) -> None:
        shape = (8, 8, 8)
        self.probe.current_model = type(
            "Model",
            (),
            {
                "title": "Normal Product",
                "field_view_field": np.ones(shape),
                "thickness_field": np.full(shape, 0.4),
                "solid_signed_field": np.full(shape, -0.2),
            },
        )()


class _PlotterProbe:
    def __init__(self) -> None:
        self.actors = []

    def add(self, actor) -> None:
        self.actors.append(actor)

    def render(self) -> None:
        return None


if __name__ == "__main__":
    unittest.main()
