import unittest

from services.texture.selection import SelectionController


class DummyInteractor:
    """Small VTK interactor double for observer registration tests."""

    def __init__(self):
        self.removed_observers = []
        self.registered_events = []

    def AddObserver(self, event_name, callback):
        """Record observer registration and return a stable observer id."""
        self.registered_events.append(event_name)
        return len(self.registered_events)

    def RemoveObserver(self, observer_id):
        """Record observer cleanup calls."""
        self.removed_observers.append(observer_id)


class DummyPlotter:
    """Plotter double without the removed iren attribute."""

    def __init__(self):
        self.render_count = 0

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
            ["LeftButtonPressEvent", "MouseMoveEvent", "LeftButtonReleaseEvent"],
            interactor.registered_events,
        )
        self.assertEqual([1, 2, 3], interactor.removed_observers)
        self.assertEqual(1, plotter.render_count)


if __name__ == "__main__":
    unittest.main()
