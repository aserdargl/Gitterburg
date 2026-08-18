import unittest
from pathlib import Path

from services.result import Result
from services.texture.history import TextureGeometryHistory
from services.texture.history_state import TextureGeometryState, TextureHistoryReference


class TextureGeometryHistoryTests(unittest.TestCase):
    """Regression coverage for bounded Texture Studio mesh history."""

    def test_undo_then_redo_restores_committed_states(self) -> None:
        """Undo and redo must preserve both mesh state and selected faces."""
        history = _history()
        history.record(_Mesh("original"), {1, 2})
        undone = history.undo(_Mesh("changed"), {3}).value
        redone = history.redo(undone.mesh, set(undone.selected_face_indices)).value

        self.assertEqual("original", undone.mesh.value)
        self.assertEqual(frozenset({1, 2}), undone.selected_face_indices)
        self.assertEqual("changed", redone.mesh.value)
        self.assertEqual(frozenset({3}), redone.selected_face_indices)

    def test_new_commit_discards_redo_states(self) -> None:
        """A fresh Texture mutation must prevent the obsolete redo path."""
        history = _history()
        history.record(_Mesh("original"), set())
        history.undo(_Mesh("changed"), set())
        history.record(_Mesh("replacement"), set())

        self.assertFalse(history.can_redo())

    def test_discard_redo_removes_abandoned_branch_files(self) -> None:
        """Deleting a tree branch must physically remove its redo snapshots."""
        repository, session = _Repository(), _Session()
        history = TextureGeometryHistory(repository, session, 20, 1000)
        history.record(_Mesh("original"), set())
        history.undo(_Mesh("changed"), set())

        history.discard_redo()

        self.assertFalse(history.can_redo())
        self.assertEqual({}, repository.states)

    def test_reset_discards_imported_mesh_history(self) -> None:
        """Importing a replacement STL must not expose the old undo path."""
        history = _history()
        history.record(_Mesh("original"), set())
        history.reset()

        self.assertFalse(history.can_undo())

    def test_capacity_prunes_oldest_state(self) -> None:
        """The oldest disk state must not return after the history limit."""
        history = _history(max_states=2)
        for value in ("first", "second", "third"):
            history.record(_Mesh(value), set())

        self.assertEqual("third", history.undo(_Mesh("current"), set()).value.mesh.value)
        self.assertEqual("second", history.undo(_Mesh("third"), set()).value.mesh.value)
        self.assertIsNone(history.undo(_Mesh("second"), set()).value)

    def test_byte_limit_prunes_oldest_state(self) -> None:
        """The byte budget must retain only the newest restorable state."""
        history = _history(max_bytes=1)
        history.record(_Mesh("first"), set())
        history.record(_Mesh("second"), set())

        self.assertEqual("second", history.undo(_Mesh("current"), set()).value.mesh.value)
        self.assertIsNone(history.undo(_Mesh("second"), set()).value)

    def test_close_removes_session_after_clearing_states(self) -> None:
        """Application shutdown must clear states and close its session."""
        repository, session = _Repository(), _Session()
        history = TextureGeometryHistory(repository, session, 20, 1000)
        history.record(_Mesh("original"), set())

        history.close()

        self.assertTrue(session.closed)
        self.assertEqual({}, repository.states)


def _history(max_states: int = 20, max_bytes: int = 1000) -> TextureGeometryHistory:
    return TextureGeometryHistory(_Repository(), _Session(), max_states, max_bytes)


class _Repository:
    def __init__(self) -> None:
        self.states: dict[Path, TextureGeometryState] = {}
        self._counter = 0

    def save(self, mesh, selected_faces: set[int]) -> Result[TextureHistoryReference]:
        self._counter += 1
        path = Path(str(self._counter))
        self.states[path] = TextureGeometryState(mesh.copy(deep=True), frozenset(selected_faces))
        return Result.ok(TextureHistoryReference(path, path, 1))

    def load(self, reference: TextureHistoryReference) -> Result[TextureGeometryState]:
        return Result.ok(self.states[reference.mesh_path])

    def delete(self, reference: TextureHistoryReference) -> Result[None]:
        self.states.pop(reference.mesh_path, None)
        return Result.ok(None)


class _Session:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> Result[None]:
        self.closed = True
        return Result.ok(None)


class _Mesh:
    def __init__(self, value: str) -> None:
        self.value = value

    def copy(self, deep: bool) -> "_Mesh":
        return _Mesh(self.value)
