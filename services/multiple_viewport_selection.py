from __future__ import annotations

import vtk

from services.multiple_design_constants import (
    MULTIPLE_PICK_LEFT_BUTTON_PRESS_EVENT,
    MULTIPLE_PICK_LEFT_BUTTON_RELEASE_EVENT,
    MULTIPLE_PICK_MOVE_TOLERANCE_PX,
)
from services.multiple_sample_selection import multiple_sample_index_for_face


class MultipleViewportSelectionController:
    """Connect Multiple sample selection to mouse clicks in the preview viewport."""

    def __init__(self, owner, interactor=None) -> None:
        self.owner = owner
        self.interactor = interactor
        self.observers = []
        self.press_position = None
        self.picker = vtk.vtkCellPicker()
        self._setup_observers()

    def cleanup(self) -> None:
        """Remove registered VTK observers."""
        if self.interactor is None:
            return
        for observer_id in self.observers:
            self.interactor.RemoveObserver(observer_id)
        self.observers.clear()

    def on_left_button_press(self, _obj, _event) -> None:
        """Record the mouse-down position for click-versus-drag filtering."""
        self.press_position = self._event_position()

    def on_left_button_release(self, _obj, _event) -> None:
        """Select the clicked Multiple sample when the pointer did not drag."""
        release_position = self._event_position()
        if not self._is_click(release_position):
            return
        self._pick_sample(release_position)

    def _setup_observers(self) -> None:
        if self.interactor is None:
            return
        self.observers.append(self.interactor.AddObserver(MULTIPLE_PICK_LEFT_BUTTON_PRESS_EVENT, self.on_left_button_press))
        self.observers.append(self.interactor.AddObserver(MULTIPLE_PICK_LEFT_BUTTON_RELEASE_EVENT, self.on_left_button_release))

    def _event_position(self) -> tuple[int, int] | None:
        if self.interactor is None:
            return None
        return tuple(int(value) for value in self.interactor.GetEventPosition())

    def _is_click(self, release_position: tuple[int, int] | None) -> bool:
        if self.press_position is None or release_position is None:
            return False
        dx = abs(self.press_position[0] - release_position[0])
        dy = abs(self.press_position[1] - release_position[1])
        return max(dx, dy) <= MULTIPLE_PICK_MOVE_TOLERANCE_PX

    def _pick_sample(self, position: tuple[int, int]) -> None:
        if not self._can_pick():
            return
        self.picker.Pick(position[0], position[1], 0, self.owner.plotter.renderer)
        index = self._sample_index_from_pick()
        if index is not None:
            self.owner.select_multiple_sample_from_viewport(index)

    def _can_pick(self) -> bool:
        return bool(self.owner.is_multiple_viewport_selection_active())

    def _sample_index_from_pick(self) -> int | None:
        actor_index = self._sample_index_from_actor(self.picker.GetActor())
        if actor_index is not None:
            return actor_index
        overlay = getattr(getattr(self.owner, "current_model", None), "overlay_info", None)
        return multiple_sample_index_for_face(overlay, int(self.picker.GetCellId()))

    def _sample_index_from_actor(self, actor) -> int | None:
        actors = list(getattr(self.owner, "current_region_mesh_actors", []) or [])
        return actors.index(actor) if actor in actors else None

