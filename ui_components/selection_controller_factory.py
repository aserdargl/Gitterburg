"""Factories for viewport selection controllers."""

from __future__ import annotations

from typing import Callable, Protocol


SelectionBuilder = Callable[..., object]


class SelectionControllerFactoryProtocol(Protocol):
    """Creates viewport selection controllers for the main window."""

    def create_texture(self, plotter, interactor, on_selection_changed: Callable, on_selection_instruction: Callable):
        """Create a Texture Studio selection controller."""

    def create_multiple(self, owner, interactor):
        """Create a Multiple workspace selection controller."""

    def create_surface(self, plotter, interactor, overlay_renderer, on_selection_changed: Callable):
        """Create the global engineering-surface interaction controller."""

class SelectionControllerFactory(SelectionControllerFactoryProtocol):
    """Creates the default concrete selection controllers."""

    def __init__(
        self,
        texture_builder: SelectionBuilder,
        multiple_builder: SelectionBuilder,
        surface_builder: SelectionBuilder,
    ) -> None:
        self._texture_builder = texture_builder
        self._multiple_builder = multiple_builder
        self._surface_builder = surface_builder

    def create_texture(self, plotter, interactor, on_selection_changed: Callable, on_selection_instruction: Callable):
        """Create a Texture Studio selection controller."""
        return self._texture_builder(
            plotter,
            interactor=interactor,
            on_selection_changed_cb=on_selection_changed,
            on_selection_instruction_cb=on_selection_instruction,
        )

    def create_multiple(self, owner, interactor):
        """Create a Multiple workspace selection controller."""
        return self._multiple_builder(owner, interactor=interactor)

    def create_surface(self, plotter, interactor, overlay_renderer, on_selection_changed: Callable):
        """Create the global engineering-surface interaction controller."""
        return self._surface_builder(plotter, interactor, overlay_renderer, on_selection_changed)
