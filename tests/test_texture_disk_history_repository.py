import tempfile
import unittest
from pathlib import Path

import pyvista as pv

from services.texture.disk_history_repository import DiskTextureHistoryRepository
from services.texture.history_mesh_serializer import PyVistaTextureHistoryMeshSerializer


class DiskTextureHistoryRepositoryTests(unittest.TestCase):
    """Integration coverage for binary disk history states."""

    def test_save_load_and_delete_round_trip(self) -> None:
        """A mesh and selected faces must round-trip without temporary remnants."""
        with tempfile.TemporaryDirectory() as directory:
            repository = _repository(Path(directory))
            saved = repository.save(_triangle(), {1, 4})
            loaded = repository.load(saved.value)

            self.assertTrue(saved.is_success)
            self.assertTrue(loaded.is_success)
            self.assertEqual(frozenset({1, 4}), loaded.value.selected_face_indices)
            self.assertEqual(3, loaded.value.mesh.n_points)
            self.assertFalse(any(".tmp" in path.name for path in Path(directory).iterdir()))
            repository.delete(saved.value)
            self.assertEqual([], list(Path(directory).iterdir()))


def _repository(path: Path) -> DiskTextureHistoryRepository:
    return DiskTextureHistoryRepository(path, PyVistaTextureHistoryMeshSerializer(), lambda: "state")


def _triangle() -> pv.PolyData:
    return pv.PolyData(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        [3, 0, 1, 2],
    )

