from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from services.import_geometry import load_imported_geometry
from services.mesh_export_constants import MESH_EXPORT_FORMAT_3MF
from services.mesh_exporter import export_mesh
from services.region_project_mesh import create_project_from_stl_paths


class ImportGeometryTest(unittest.TestCase):
    """Regression checks for CAD-region mesh imports."""

    def test_3mf_export_reimports_through_cad_geometry_loader(self) -> None:
        """A 3MF mesh must load through the same CAD import path as STL."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "region.3mf"
            export_mesh(str(path), _tetra_vertices(), _tetra_faces(), MESH_EXPORT_FORMAT_3MF)
            geometry = load_imported_geometry(str(path))
            self.assertEqual(geometry.name, "region.3mf")
            self.assertGreater(geometry.mesh.n_points, 0)
            self.assertGreater(geometry.mesh.n_cells, 0)

    def test_3mf_import_creates_region_project_recipes(self) -> None:
        """Region Designer and Contacts must not fall back to STL-only input."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "region.3mf"
            export_mesh(str(path), _tetra_vertices(), _tetra_faces(), MESH_EXPORT_FORMAT_3MF)
            project = create_project_from_stl_paths([str(path)])
            self.assertEqual(len(project.regions), 1)
            self.assertEqual(Path(project.regions[0].input).suffix.lower(), ".3mf")


def _tetra_vertices() -> np.ndarray:
    return np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
        dtype=np.float32,
    )


def _tetra_faces() -> np.ndarray:
    return np.array(
        [[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]],
        dtype=np.int32,
    )


if __name__ == "__main__":
    unittest.main()
