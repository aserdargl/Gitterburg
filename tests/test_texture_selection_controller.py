import unittest

import numpy as np

from services.texture.selection import SelectionController
from services.texture.selection_constants import (
    SELECTION_MODE_PAINT,
    SELECTION_MODE_SINGLE,
    SELECTION_MODE_SURFACE,
    VTK_LEFT_BUTTON_PRESS_EVENT,
    VTK_LEFT_BUTTON_RELEASE_EVENT,
    VTK_MOUSE_MOVE_EVENT,
)


class DummyInteractor:
    """Small VTK interactor double for observer registration tests."""

    def __init__(self):
        self.removed_observers = []
        self.registered_events = []
        self.event_position = (12, 34)
        self.control_key = False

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


class DummyPlotter:
    """Plotter double without the removed iren attribute."""

    def __init__(self):
        self.render_count = 0
        self.renderer = object()

    def render(self):
        """Record render calls."""
        self.render_count += 1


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

    def test_pick_actor_limits_raycast_to_the_editable_mesh(self) -> None:
        """Texture picks must ignore axes, overlays, and other scene actors."""
        controller = _controller_for_pick(SELECTION_MODE_SINGLE)
        actor = object()

        controller.set_pick_actor(actor)

        self.assertTrue(controller.picker.pick_from_list)
        self.assertEqual([actor], controller.picker.pick_list)

    def test_single_mode_left_click_replaces_previous_face_selection(self) -> None:
        """Single Selection must retain only the last clicked face."""
        controller = _controller_for_pick(SELECTION_MODE_SINGLE)
        controller.selected_face_indices = {1}

        controller.on_left_button_press(None, None)

        self.assertEqual({2}, controller.selected_face_indices)

    def test_single_mode_repeat_click_keeps_the_clicked_face_selected(self) -> None:
        """Single Selection must not deselect the clicked face on a repeat click."""
        controller = _controller_for_pick(SELECTION_MODE_SINGLE)
        controller.selected_face_indices = {2}

        controller.on_left_button_press(None, None)

        self.assertEqual({2}, controller.selected_face_indices)

    def test_paint_mode_left_click_does_not_select(self) -> None:
        """Paint Brush must not restore the old left-click selection path."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)

        controller.on_left_button_press(None, None)

        self.assertEqual(set(), controller.selected_face_indices)
        self.assertFalse(controller.is_painting)

    def test_paint_mode_hover_without_ctrl_is_passive(self) -> None:
        """Paint Brush hover must stay inactive when Ctrl is not pressed."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)

        controller.on_mouse_move(None, None)

        self.assertEqual(set(), controller.selected_face_indices)
        self.assertFalse(controller.is_painting)

    def test_paint_mode_ctrl_hover_selects_faces(self) -> None:
        """Paint Brush must select under the cursor only during Ctrl-hover."""
        controller = _controller_for_pick(SELECTION_MODE_PAINT)
        controller.interactor.control_key = True

        controller.on_mouse_move(None, None)

        self.assertEqual({1}, controller.selected_face_indices)
        self.assertTrue(controller.is_painting)

    def test_surface_mode_selects_the_picked_connected_region(self) -> None:
        """Surface selection must select every face in the picked region."""
        controller = _controller_for_pick(SELECTION_MODE_SURFACE)
        controller.mesh = _ConnectedMesh()

        controller.on_left_button_press(None, None)

        self.assertEqual({1, 2}, controller.selected_face_indices)

    def test_clear_selection_renders_the_removed_overlay_immediately(self) -> None:
        """Clear must repaint the viewport after removing the selection overlay."""
        controller = _controller_for_pick(SELECTION_MODE_SINGLE)
        controller.selected_face_indices = {1, 2}
        controller.update_selection_visual = SelectionController.update_selection_visual.__get__(controller)
        render_count = controller.plotter.render_count

        controller.clear_selection()

        self.assertEqual(set(), controller.selected_face_indices)
        self.assertEqual(render_count + 1, controller.plotter.render_count)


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

    bounds = (0.0, 1.0, 0.0, 1.0, 0.0, 1.0)


class _ConnectedMesh(DummyMesh):
    """Mesh double exposing deterministic connected-component ids."""

    def connectivity(self):
        return type("ConnectedMesh", (), {"cell_data": {"RegionId": np.array([3, 7, 7])}})()


if __name__ == "__main__":
    unittest.main()
