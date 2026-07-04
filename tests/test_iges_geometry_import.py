from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.IGESControl import IGESControl_Writer

from services.import_geometry import load_imported_geometry
from services.region_project_mesh import create_project_from_stl_paths


class IgesGeometryImportTest(unittest.TestCase):
    """IGES files must load through the shared CAD import path."""

    def test_iges_reimports_through_cad_geometry_loader(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "region.iges"
            _write_box_iges(path)
            geometry = load_imported_geometry(str(path))
            self.assertEqual(geometry.name, "region.iges")
            self.assertGreater(geometry.mesh.n_points, 0)
            self.assertGreater(geometry.mesh.n_cells, 0)

    def test_igs_import_creates_region_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "region.igs"
            _write_box_iges(path)
            project = create_project_from_stl_paths([str(path)])
            self.assertEqual(len(project.regions), 1)
            self.assertEqual(Path(project.regions[0].input).suffix.lower(), ".igs")


def _write_box_iges(path: Path) -> None:
    shape = BRepPrimAPI_MakeBox(10.0, 10.0, 10.0).Shape()
    writer = IGESControl_Writer()
    writer.AddShape(shape)
    writer.ComputeModel()
    if not writer.Write(str(path)):
        raise RuntimeError("Could not write test IGES file.")


if __name__ == "__main__":
    unittest.main()
