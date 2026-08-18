"""Undo and redo coordination for Texture Studio geometry changes."""

from __future__ import annotations

from typing import Any

from services.result import Result

from .history_lifecycle import TextureHistoryLifecycle
from .history_repository import TextureHistoryRepository
from .history_state import TextureGeometryState, TextureHistoryReference


class TextureGeometryHistory:
    """Coordinates bounded disk-backed Texture Studio geometry history."""

    def __init__(
        self,
        repository: TextureHistoryRepository,
        session: TextureHistoryLifecycle,
        max_states: int,
        max_bytes: int,
    ) -> None:
        self._repository = repository
        self._session = session
        self._max_states = max_states
        self._max_bytes = max_bytes
        self._undo_states: list[TextureHistoryReference] = []
        self._redo_states: list[TextureHistoryReference] = []

    def record(self, mesh: Any, selected_face_indices: set[int]) -> Result[None]:
        """Persist a state before a committed geometry mutation."""
        saved = self._repository.save(mesh, selected_face_indices)
        if not saved.is_success or saved.value is None:
            return Result.fail(saved.error or "Texture history state could not be stored.")
        self._delete_all(self._redo_states)
        self._undo_states.append(saved.value)
        self._prune()
        return Result.ok(None)

    def undo(self, mesh: Any, selected_face_indices: set[int]) -> Result[TextureGeometryState | None]:
        """Restore the preceding state and retain the current state for redo."""
        return self._move_state(self._undo_states, self._redo_states, mesh, selected_face_indices)

    def redo(self, mesh: Any, selected_face_indices: set[int]) -> Result[TextureGeometryState | None]:
        """Restore the following state and retain the current state for undo."""
        return self._move_state(self._redo_states, self._undo_states, mesh, selected_face_indices)

    def reset(self) -> Result[None]:
        """Discard all history when a replacement mesh becomes active."""
        self._delete_all(self._undo_states)
        self._delete_all(self._redo_states)
        return Result.ok(None)

    def close(self) -> Result[None]:
        """Delete all states and remove the current session directory."""
        self.reset()
        return self._session.close()

    def can_undo(self) -> bool:
        """Return whether a committed geometry change can be undone."""
        return bool(self._undo_states)

    def can_redo(self) -> bool:
        """Return whether an undone geometry change can be redone."""
        return bool(self._redo_states)

    def discard_redo(self) -> None:
        """Delete every state that belongs to an abandoned descendant branch."""
        self._delete_all(self._redo_states)

    def _move_state(
        self,
        source: list[TextureHistoryReference],
        target: list[TextureHistoryReference],
        mesh: Any,
        selected_faces: set[int],
    ) -> Result[TextureGeometryState | None]:
        if not source:
            return Result.ok(None)
        current = self._repository.save(mesh, selected_faces)
        if not current.is_success or current.value is None:
            return Result.fail(current.error or "Texture history state could not be stored.")
        return self._restore_saved_state(source, target, current.value)

    def _restore_saved_state(
        self,
        source: list[TextureHistoryReference],
        target: list[TextureHistoryReference],
        current: TextureHistoryReference,
    ) -> Result[TextureGeometryState | None]:
        restored = self._repository.load(source[-1])
        if not restored.is_success:
            self._repository.delete(current)
            return Result.fail(restored.error or "Texture history state could not be restored.")
        target.append(current)
        self._repository.delete(source.pop())
        self._prune()
        return restored

    def _delete_all(self, references: list[TextureHistoryReference]) -> None:
        for reference in references:
            self._repository.delete(reference)
        references.clear()

    def _prune(self) -> None:
        while self._should_prune():
            reference = self._oldest_prunable_reference()
            if reference is None:
                return
            self._repository.delete(reference)

    def _should_prune(self) -> bool:
        references = self._all_references()
        return len(references) > self._max_states or sum(item.byte_count for item in references) > self._max_bytes

    def _oldest_prunable_reference(self) -> TextureHistoryReference | None:
        if len(self._all_references()) <= 1:
            return None
        if self._undo_states:
            return self._undo_states.pop(0)
        if self._redo_states:
            return self._redo_states.pop(0)
        return None

    def _all_references(self) -> list[TextureHistoryReference]:
        return [*self._undo_states, *self._redo_states]
