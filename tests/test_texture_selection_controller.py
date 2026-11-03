import unittest

import numpy as np
import pyvista as pv

from services.texture.selection import SelectionController
from services.texture.selection_constants import (
    SELECTION_MODE_CLEAR,
    SELECTION_MODE_OBJECT,
    SELECTION_MODE_PAINT,
    SELECTION_MODE_SURFACE,
    VTK_LEFT_BUTTON_PRESS_EVENT,
    VTK_LEFT_BUTTON_RELEASE_EVENT,
    VTK_MOUSE_MOVE_EVENT,
)
from ui_components.texture_studio_mixin import TextureStudioPageMixin
from ui_components.texture_selection_mixin import TextureSelectionMixin


class DummyInteractor:
    """Small VTK interactor double for observer registration tests."""

    def __init__(self):
        self.removed_observers = []
        self.registered_events = []
        self.event_position = (12, 34)
        self.control_key = False
        self.shift_key = False

    def AddObserver(self, event_name, callback):
        """Record observer registration and return a stable observer id."""
        self.registered_events.append(event_name)
        return len(self.registered_events)

    def RemoveObserver(self, observer_id):
        """Record observer cleanup calls."""
        self.removed_observers.append(observer_id)

    def GetEventPosition(self):
        """Return the configured mouse event position."""
        return self.event_position

    def GetControlKey(self):
        """Return the configured Ctrl-key state."""
        return int(self.control_key)

    def GetShiftKey(self):
        """Return the configured Shift-key state."""
        return int(self.shift_key)


class DummyPlotter:
    """Plotter double without the removed iren attribute."""

    def __init__(self):
        self.render_count = 0
        self.renderer = object()

    def render(self):
        """Record render calls."""
        self.render_count += 1


class _ClearRouteHost(TextureSelectionMixin):
    def __init__(self, mode: str) -> None:
        self.current_mode = mode
        self.face_clear_count = 0
        self.geometry_clear_count = 0

    def clear_faces(self) -> None:
        self.face_clear_count += 1

    def clear_imported_geometry(self) -> None:
        self.geometry_clear_count += 1


class TextureSelectionControllerTest(unittest.TestCase):
    """Regression coverage for Texture Studio picker wiring."""

    def test_controller_uses_injected_interactor_without_iren(self) -> None:
        """Texture Studio must not require a plotter.iren attribute."""
        plotter = DummyPlotter()
        interactor = DummyInteractor()

        controller = SelectionController(plotter, interactor=interactor)
        controller.cleanup()

        self.assertIs(interactor, controller.interactor)
        self.assertEqual(
            [VTK_LEFT_BUTTON_PRESS_EVENT, VTK_MOUSE_MOVE_EVENT, VTK_LEFT_BUTTON_RELEASE_EVENT],
            interactor.registered_events,
        )
        self.assertEqual([1, 2, 3], interactor.removed_observers)
        self.assertEqual(1, plotter.render_count)

    def test_global_clear_routes_to_texture_selection(self) -> None:
        """The header Clear must replace every removed local Texture clear action."""
        host = _ClearRouteHost("Texture Studio")

        host.clear_active_workspace()

        self.assertEqual((1, 0), (host.face_clear_count, host.geometry_clear_count))

    def test_global_clear_keeps_non_texture_geometry_behavior(self) -> None:
        """The shared header action must retain its original behavior elsewhere."""
        host = _ClearRouteHost("Normal")

        host.clear_active_workspace()

        self.assertEqual((0, 1), (host.face_clear_count, host.geometry_clear_count))

    def test_header_clear_uses_the_workspace_router(self) -> None:
        """The global button must own the only remaining Texture clear connection."""
        source = open("ui_components/workbench_toolbar.py", encoding="utf-8").read()

        self.assertIn("IconName.NEW_PROJECT, C_BTN_RED, self.app.clear_active_workspace", source)

    def test_pick_actor_limits_raycast_to_the_editable_mesh(self) -> None:
        """Texture picks must ignore axes, overlays, and other scene actors."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        actor = object()

        controller.set_pick_actor(actor)

        self.assertTrue(controller.picker.pick_from_list)
        self.assertEqual([actor], controller.picker.pick_list)

    def test_paint_mode_left_click_without_ctrl_shows_instruction(self) -> None:
        """Paint Brush must not start without Ctrl."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        messages = []
        controller.on_selection_instruction_cb = messages.append

        controller.on_left_button_press(None, None)

        self.assertEqual(set(), controller.selected_face_indices)
        self.assertFalse(controller.is_painting)
        self.assertEqual(["CTRL+Click"], messages)

    def test_paint_mode_ctrl_click_starts_brush_selection(self) -> None:
        """Paint Brush must select immediately when Ctrl is held."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.interactor.control_key = True

        controller.on_left_button_press(None, None)

        self.assertEqual({1}, controller.selected_face_indices)
        self.assertTrue(controller.is_painting)

    def test_paint_mode_hover_without_drag_is_passive(self) -> None:
        """Paint Brush must stay inactive until its first left click."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)

        controller.on_mouse_move(None, None)

        self.assertEqual(set(), controller.selected_face_indices)
        self.assertFalse(controller.is_painting)

    def test_paint_mode_drag_selects_faces(self) -> None:
        """Paint Brush must select under the cursor while dragging."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.is_painting = True
        controller.interactor.control_key = True

        controller.on_mouse_move(None, None)

        self.assertEqual({1}, controller.selected_face_indices)
        self.assertTrue(controller.is_painting)

    def test_paint_mode_ctrl_shift_click_removes_brush_faces(self) -> None:
        """Ctrl+Shift brush input must remove faces while preserving the Ctrl guard."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.selected_face_indices = {1}
        controller.interactor.control_key = True
        controller.interactor.shift_key = True

        controller.on_left_button_press(None, None)

        self.assertEqual(set(), controller.selected_face_indices)

    def test_controller_binds_when_viewport_is_created_after_texture_page(self) -> None:
        """Lazy preview creation must attach input observers to the new viewport."""
        controller = SelectionController(None)
        interactor = DummyInteractor()

        controller.bind_viewport(DummyPlotter(), interactor)

        self.assertIs(interactor, controller.interactor)
        self.assertEqual(3, len(interactor.registered_events))

    def test_all_selection_modes_require_ctrl_before_modifying_faces(self) -> None:
        """Every Texture Studio face-selection mode must require Ctrl input."""
        for mode in (SELECTION_MODE_PAINT, SELECTION_MODE_SURFACE, SELECTION_MODE_OBJECT):
            with self.subTest(mode=mode):
                controller = _controller_for_pick(mode)
                controller.selected_face_indices = {1}
                messages = []
                controller.on_selection_instruction_cb = messages.append

                controller.on_left_button_press(None, None)

                self.assertEqual({1}, controller.selected_face_indices)
                self.assertFalse(controller.is_painting)
                self.assertEqual(["CTRL+Click"], messages)

    def test_surface_mode_ctrl_click_forwards_the_picked_face(self) -> None:
        """Surface selection must run when its pick is Ctrl-modified."""
        controller = _controller_for_pick(SELECTION_MODE_SURFACE)
        selected_cells = []
        controller.select_surface = lambda cell, remove: selected_cells.append((cell, remove))
        controller.interactor.control_key = True

        controller.on_left_button_press(None, None)

        self.assertEqual([(2, False)], selected_cells)

    def test_surface_mode_shift_click_forwards_remove_intent(self) -> None:
        """Surface selection must receive Ctrl+Shift removal intent."""
        controller = _controller_for_pick(SELECTION_MODE_SURFACE)
        selected_cells = []
        controller.select_surface = lambda cell, remove: selected_cells.append((cell, remove))
        controller.interactor.control_key = True
        controller.interactor.shift_key = True

        controller.on_left_button_press(None, None)

        self.assertEqual([(2, True)], selected_cells)

    def test_object_mode_button_does_not_select_before_viewport_click(self) -> None:
        """Activating Object mode must not eagerly select the mesh."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)

        controller.selection_mode = SELECTION_MODE_OBJECT

        self.assertEqual(set(), controller.selected_face_indices)

    def test_object_mode_plain_click_does_not_select_the_picked_object(self) -> None:
        """Object selection must remain passive unless Ctrl is held."""
        controller = _controller_for_pick(SELECTION_MODE_OBJECT)
        selected_objects = []
        controller.select_object = lambda cell, additive, remove: selected_objects.append((cell, additive, remove))

        controller.on_left_button_press(None, None)

        self.assertEqual([], selected_objects)

    def test_object_mode_ctrl_click_forwards_multi_select_intent(self) -> None:
        """Ctrl-click must preserve existing objects while selecting another."""
        controller = _controller_for_pick(SELECTION_MODE_OBJECT)
        selected_objects = []
        controller.select_object = lambda cell, additive, remove: selected_objects.append((cell, additive, remove))
        controller.interactor.control_key = True

        controller.on_left_button_press(None, None)

        self.assertEqual([(2, True, False)], selected_objects)

    def test_clear_mode_keeps_viewport_clicks_passive(self) -> None:
        """Clear must remain active without selecting material during camera input."""
        controller = _controller_for_pick(SELECTION_MODE_CLEAR)
        controller.interactor.control_key = True

        controller.on_left_button_press(None, None)

        self.assertEqual(set(), controller.selected_face_indices)
        self.assertFalse(controller.is_painting)

    def test_selection_mode_updates_the_persistent_ctrl_instruction(self) -> None:
        """Selection modes show the Ctrl hint while Clear hides it."""
        controller = _controller_for_pick(SELECTION_MODE_CLEAR)
        messages = []
        controller.on_selection_instruction_cb = messages.append

        controller.set_selection_mode(SELECTION_MODE_OBJECT)
        controller.set_selection_mode(SELECTION_MODE_CLEAR)

        self.assertEqual(["CTRL+Click", ""], messages)

    def test_object_mode_click_selects_only_the_clicked_object(self) -> None:
        """A normal click must replace selection with one connected object."""
        controller, first, _second = _object_controller()

        controller.select_object(min(first))

        self.assertEqual(first, controller.selected_face_indices)

    def test_object_mode_ctrl_click_adds_and_toggles_individual_objects(self) -> None:
        """Ctrl clicks must independently add and remove connected objects."""
        controller, first, second = _object_controller()
        controller.select_object(min(first))

        controller.select_object(min(second), additive=True)
        self.assertEqual(first | second, controller.selected_face_indices)

        controller.select_object(min(first), additive=True)
        self.assertEqual(second, controller.selected_face_indices)

    def test_clear_selection_renders_the_removed_overlay_immediately(self) -> None:
        """Clear must repaint the viewport after removing the selection overlay."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.selected_face_indices = {1, 2}
        controller.update_selection_visual = SelectionController.update_selection_visual.__get__(controller)
        render_count = controller.plotter.render_count

        controller.clear_selection()

        self.assertEqual(set(), controller.selected_face_indices)
        self.assertEqual(render_count + 1, controller.plotter.render_count)

    def test_preview_mesh_keeps_the_active_face_selection(self) -> None:
        """Live Texture preview replacement must not clear selected cell ids."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.selected_face_indices = {1}
        controller.update_selection_visual = lambda: None

        controller.set_mesh(DummyMesh(), preserve_selection=True)

        self.assertEqual({1}, controller.selected_face_indices)

    def test_preview_mesh_drops_face_ids_outside_the_source_topology(self) -> None:
        """A stale display-mesh cell id must not survive a preview replacement."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.selected_face_indices = {-1, 1, 3}
        controller.update_selection_visual = lambda: None

        controller.set_mesh(DummyMesh(), preserve_selection=True)

        self.assertEqual({1}, controller.selected_face_indices)

    def test_picker_rejects_face_ids_outside_the_editable_mesh(self) -> None:
        """Subdivided display cells must never enter source-mesh selection state."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)

        controller._update_selected_faces({2, 3}, remove=False)

        self.assertEqual({2}, controller.selected_face_indices)

    def test_existing_brick_shells_cannot_enter_the_face_selection(self) -> None:
        """Post-apply selection must remain on the original source mesh cells."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.mesh = _BrickMesh()

        controller._update_selected_faces({0, 1, 2}, remove=False)

        self.assertEqual({0, 2}, controller.selected_face_indices)

    def test_sub_tabs_sync_their_controls_to_the_shared_selection_mode(self) -> None:
        """A visible sub-tab selection state must match the shared controller."""
        builder = _TexturePageBuilderHarness(SELECTION_MODE_SURFACE)
        synchronized_modes = []

        builder._register_texture_selection_controls(synchronized_modes.append)
        builder.synchronize_texture_selection_controls()

        self.assertEqual([SELECTION_MODE_SURFACE], synchronized_modes)

    def test_texture_page_does_not_restore_its_legacy_selection_builder(self) -> None:
        """Texture and Pattern pages must use the same selection-control source."""
        source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
        texture_page = source.split("def _create_texture_studio_page", 1)[1].split("def _create_pattern_page", 1)[0]
        pattern_page = source.split("def _create_pattern_page", 1)[1].split("def _make_texture_operation_group", 1)[0]
        selection_builder = source.split("def _add_texture_selection_controls", 1)[1].split("def _register_texture_selection_controls", 1)[0]

        self.assertIn("self._add_texture_selection_controls(", texture_page)
        self.assertIn("self._add_texture_selection_controls(selection.layout())", pattern_page)
        self.assertNotIn('"single"', selection_builder)
        self.assertNotIn('"feature"', selection_builder)

    def test_shared_selection_controls_expose_only_requested_actions(self) -> None:
        """The removed Face and legacy Feature paths must not return."""
        source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
        builder = source.split("def _texture_selection_buttons", 1)[1].split("def _connect_texture_selection", 1)[0]

        self.assertIn('{"brush": "Brush", "surface": "Surface", "object": "Object", "clear": "Clear"}', builder)
        self.assertNotIn('"Face"', builder)
        self.assertNotIn('"Feature"', builder)

    def test_local_clear_routes_to_the_shared_selection_command(self) -> None:
        """The Surface Selection Clear button must use the persistent Clear mode."""
        source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
        connection = source.split("def _connect_texture_selection", 1)[1].split("def _set_texture_selection", 1)[0]
        clear = source.split("def _clear_texture_selection", 1)[1].split("def _register_texture_selection_controls", 1)[0]

        self.assertIn('buttons["clear"].clicked.connect(self._clear_texture_selection)', connection)
        self.assertIn("synchronizer(SELECTION_MODE_CLEAR)", clear)
        self.assertIn("self.app.clear_faces()", clear)

    def test_object_button_activates_the_shared_object_selection_mode(self) -> None:
        """Object must be a checkable mode and must not call Select All."""
        source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
        connection = source.split("def _connect_texture_selection", 1)[1].split("def _set_texture_selection", 1)[0]

        self.assertIn('"object": SELECTION_MODE_OBJECT', connection)
        self.assertNotIn("_select_texture_object", source)


def _controller_for_pick(mode: str) -> SelectionController:
    plotter = DummyPlotter()
    interactor = DummyInteractor()
    controller = SelectionController(plotter, interactor=interactor)
    controller.selection_mode = mode
    controller.mesh = DummyMesh()
    controller.cell_centers = np.array([
        [0.9, 0.9, 0.9],
        [0.0, 0.0, 0.0],
        [0.8, 0.8, 0.8],
    ])
    controller.picker = DummyPicker()
    controller.update_selection_visual = lambda: None
    return controller


def _object_controller() -> tuple[SelectionController, set[int], set[int]]:
    first_mesh = pv.Cube(center=(-2.0, 0.0, 0.0)).triangulate()
    second_mesh = pv.Cube(center=(2.0, 0.0, 0.0)).triangulate()
    mesh = first_mesh.merge(second_mesh, merge_points=False)
    controller = _controller_for_pick(SELECTION_MODE_OBJECT)
    controller.mesh = mesh
    controller.update_selection_visual = lambda: None
    first = set(range(first_mesh.n_cells))
    second = set(range(first_mesh.n_cells, mesh.n_cells))
    return controller, first, second


class DummyPicker:
    """Cell picker double for deterministic controller tests."""

    def __init__(self):
        self.pick_position = (0.0, 0.0, 0.0)
        self.pick_from_list = False
        self.pick_list = []

    def InitializePickList(self):
        """Clear the configured pick targets."""
        self.pick_list.clear()

    def PickFromListOn(self):
        """Enable actor-limited picking."""
        self.pick_from_list = True

    def PickFromListOff(self):
        """Disable actor-limited picking."""
        self.pick_from_list = False

    def GetPickFromList(self):
        """Return whether actor-limited picking is currently enabled."""
        return self.pick_from_list

    def AddPickList(self, actor):
        """Register one valid pick actor."""
        self.pick_list.append(actor)

    def Pick(self, x, y, z, renderer):
        """Accept the pick request without touching VTK."""

    def GetCellId(self):
        """Return a stable picked cell id."""
        return 2

    def GetPickPosition(self):
        """Return a stable paint hit point."""
        return self.pick_position


class DummyMesh:
    """Mesh double with enough geometry for brush-radius tests."""

    n_cells = 3
    bounds = (0.0, 1.0, 0.0, 1.0, 0.0, 1.0)

    def cell_centers(self):
        return type("Centers", (), {"points": np.zeros((self.n_cells, 3))})()


class _BrickMesh(DummyMesh):
    """Mesh double carrying source/relief region metadata."""

    cell_data = {"BrickRegion": np.array([0, 1, 0], dtype=np.uint8)}


class _TexturePageBuilderHarness(TextureStudioPageMixin):
    """Minimal Texture page builder double for control synchronization tests."""

    def __init__(self, selection_mode: str) -> None:
        self.app = type("App", (), {"selection_controller": type("Controller", (), {"selection_mode": selection_mode})()})()


if __name__ == "__main__":
    unittest.main()
