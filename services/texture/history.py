"""Undo and redo history for committed Texture Studio geometry changes."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TextureGeometryState:
    """A restorable Texture Studio mesh and its selected faces."""

    mesh: Any
    selected_face_indices: frozenset[int]


class TextureGeometryHistory:
    """Stores committed subdivision and displacement states."""

    def __init__(self) -> None:
        self._undo_states: list[TextureGeometryState] = []
        self._redo_states: list[TextureGeometryState] = []

    def record(self, mesh: Any, selected_face_indices: set[int]) -> None:
        """Store a state before a committed geometry mutation."""
        self._undo_states.append(_state(mesh, selected_face_indices))
        self._redo_states.clear()

    def undo(self, mesh: Any, selected_face_indices: set[int]) -> TextureGeometryState | None:
        """Return the preceding state and retain the current one for redo."""
        return _move_state(self._undo_states, self._redo_states, mesh, selected_face_indices)

    def redo(self, mesh: Any, selected_face_indices: set[int]) -> TextureGeometryState | None:
        """Return the following state and retain the current one for undo."""
        return _move_state(self._redo_states, self._undo_states, mesh, selected_face_indices)

    def reset(self) -> None:
        """Discard history when a new STL replaces the active mesh."""
        self._undo_states.clear()
        self._redo_states.clear()

    def can_undo(self) -> bool:
        """Return whether a committed geometry change can be undone."""
        return bool(self._undo_states)

    def can_redo(self) -> bool:
        """Return whether an undone geometry change can be redone."""
        return bool(self._redo_states)


def _move_state(source: list[TextureGeometryState], target: list[TextureGeometryState], mesh: Any, selected: set[int]) -> TextureGeometryState | None:
    if not source:
        return None
    target.append(_state(mesh, selected))
    return source.pop()


def _state(mesh: Any, selected_face_indices: set[int]) -> TextureGeometryState:
    return TextureGeometryState(mesh.copy(deep=True), frozenset(selected_face_indices))
