import unittest

from services.texture.history import TextureGeometryHistory


class TextureGeometryHistoryTests(unittest.TestCase):
    """Regression coverage for committed Texture Studio mesh history."""

    def test_undo_then_redo_restores_committed_states(self) -> None:
        """Undo and redo must preserve both mesh state and selected faces."""
        history = TextureGeometryHistory()
        original = _Mesh("original")
        changed = _Mesh("changed")

        history.record(original, {1, 2})
        undone = history.undo(changed, {3})
        redone = history.redo(undone.mesh, set(undone.selected_face_indices))

        self.assertEqual("original", undone.mesh.value)
        self.assertEqual(frozenset({1, 2}), undone.selected_face_indices)
        self.assertEqual("changed", redone.mesh.value)
        self.assertEqual(frozenset({3}), redone.selected_face_indices)

    def test_new_commit_discards_redo_states(self) -> None:
        """A fresh Texture mutation must prevent the obsolete redo path."""
        history = TextureGeometryHistory()
        history.record(_Mesh("original"), set())
        history.undo(_Mesh("changed"), set())
        history.record(_Mesh("replacement"), set())

        self.assertFalse(history.can_redo())

    def test_reset_discards_imported_mesh_history(self) -> None:
        """Importing a replacement STL must not expose the old undo path."""
        history = TextureGeometryHistory()
        history.record(_Mesh("original"), set())
        history.reset()

        self.assertFalse(history.can_undo())


class _Mesh:
    def __init__(self, value: str) -> None:
        self.value = value

    def copy(self, deep: bool) -> "_Mesh":
        return _Mesh(self.value)
