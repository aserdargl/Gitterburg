from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from services.import_geometry import load_imported_geometry
from services.region_project_mesh import create_project_from_stl_paths
from services.step_mesh_exporter import export_step_solid


class StepGeometryImportTest(unittest.TestCase):
    """STEP files must load through the shared CAD import path."""

    def test_step_export_reimports_through_cad_geometry_loader(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "region.step"
            export_step_solid(path, _box_vertices(), _box_faces())
            geometry = load_imported_geometry(str(path))
            self.assertEqual(geometry.name, "region.step")
            self.assertGreater(geometry.mesh.n_points, 0)
            self.assertGreater(geometry.mesh.n_cells, 0)

    def test_stp_import_creates_region_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "region.stp"
            export_step_solid(path, _box_vertices(), _box_faces())
            project = create_project_from_stl_paths([str(path)])
            self.assertEqual(len(project.regions), 1)
            self.assertEqual(Path(project.regions[0].input).suffix.lower(), ".stp")


def _box_vertices() -> np.ndarray:
    return np.array(
        [
            [0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0],
            [0, 0, 10], [10, 0, 10], [10, 10, 10], [0, 10, 10],
        ],
        dtype=np.float32,
    )


def _box_faces() -> np.ndarray:
    return np.array(
        [
            [0, 1, 2], [0, 2, 3],
            [4, 6, 5], [4, 7, 6],
            [0, 4, 5], [0, 5, 1],
            [1, 5, 6], [1, 6, 2],
            [2, 6, 7], [2, 7, 3],
            [3, 7, 4], [3, 4, 0],
        ],
        dtype=np.int32,
    )


if __name__ == "__main__":
    unittest.main()
