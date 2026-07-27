"""Factories for viewport selection controllers."""

from __future__ import annotations

from typing import Callable, Protocol

from services.multiple_viewport_selection import MultipleViewportSelectionController
from services.texture import SelectionController


class SelectionControllerFactoryProtocol(Protocol):
    """Creates viewport selection controllers for the main window."""

    def create_texture(self, plotter, interactor, on_selection_changed: Callable, on_selection_instruction: Callable):
        """Create a Texture Studio selection controller."""

    def create_multiple(self, owner, interactor):
        """Create a Multiple workspace selection controller."""


class SelectionControllerFactory(SelectionControllerFactoryProtocol):
    """Creates the default concrete selection controllers."""

    def create_texture(self, plotter, interactor, on_selection_changed: Callable, on_selection_instruction: Callable):
        """Create a Texture Studio selection controller."""
        return SelectionController(
            plotter,
            interactor=interactor,
            on_selection_changed_cb=on_selection_changed,
            on_selection_instruction_cb=on_selection_instruction,
        )

    def create_multiple(self, owner, interactor):
        """Create a Multiple workspace selection controller."""
        return MultipleViewportSelectionController(owner, interactor=interactor)
