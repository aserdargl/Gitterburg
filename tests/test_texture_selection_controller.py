import unittest

import numpy as np

from services.texture.selection import SelectionController
from services.texture.selection_constants import (
    SELECTION_MODE_PAINT,
    SELECTION_MODE_SINGLE,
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

    def test_single_mode_left_click_still_toggles_face(self) -> None:
        """Single Selection must keep the normal click-pick behavior."""
        controller = _controller_for_pick(SELECTION_MODE_SINGLE)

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


if __name__ == "__main__":
    unittest.main()
