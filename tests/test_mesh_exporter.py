from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import meshio
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer

from services.mesh_export_constants import (
    MESH_EXPORT_FORMAT_3MF,
    MESH_EXPORT_EXTENSION_BY_FORMAT,
    MESH_EXPORT_FORMAT_ABAQUS,
    MESH_EXPORT_FORMAT_ANSYS,
    MESH_EXPORT_FORMAT_FLUENT,
    MESH_EXPORT_FORMAT_OBJ,
    MESH_EXPORT_FORMAT_PLY,
    MESH_EXPORT_FORMAT_STL,
    MESH_EXPORT_FORMAT_STEP,
    MESH_EXPORT_FORMAT_VTP,
)
from services.mesh_exporter import export_mesh, export_mesh_path
from services.fea_mesh_exporter import (
    export_abaqus_tet4_inp,
    export_abaqus_volume_inp,
    export_ansys_tet4_cdb,
    export_ansys_volume_cdb,
)

ROOT = Path(__file__).resolve().parents[1]


class MeshExporterTest(unittest.TestCase):
    """Regression checks for generated mesh export formats."""

    def setUp(self) -> None:
        self.vertices = np.array(
            [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
            dtype=np.float32,
        )
        self.faces = np.array([[0, 1, 2], [0, 1, 3]], dtype=np.int32)

    def test_export_mesh_writes_supported_files(self) -> None:
        """STL, OBJ, PLY, VTP, and 3MF exports must produce non-empty files."""
        with tempfile.TemporaryDirectory() as tmp:
            for mesh_format in self._supported_formats():
                extension = MESH_EXPORT_EXTENSION_BY_FORMAT[mesh_format]
                path = Path(tmp) / f"mesh{extension}"
                export_mesh(str(path), self.vertices, self.faces, mesh_format)
                self.assertGreater(path.stat().st_size, 0, mesh_format)

    def test_3mf_export_contains_required_model_part(self) -> None:
        """3MF export must be a valid package with a 3D model part."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.3mf"
            export_mesh(str(path), self.vertices, self.faces, MESH_EXPORT_FORMAT_3MF)
            with ZipFile(path) as package:
                self.assertIn("3D/3dmodel.model", package.namelist())

    def test_abaqus_inp_has_nodes_and_s3_elements(self) -> None:
        """Abaqus export must list 1-based nodes and S3 triangle elements."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.inp"
            export_mesh(str(path), self.vertices, self.faces, MESH_EXPORT_FORMAT_ABAQUS)
            text = path.read_text(encoding="ascii")
        self.assertIn("*NODE", text)
        self.assertIn("*ELEMENT, TYPE=S3", text)
        self.assertIn("1, 1, 2, 3", text)

    def test_ansys_cdb_has_nblock_and_eblock(self) -> None:
        """Ansys export must be an APDL archive with node and element blocks."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.cdb"
            export_mesh(str(path), self.vertices, self.faces, MESH_EXPORT_FORMAT_ANSYS)
            text = path.read_text(encoding="ascii")
        self.assertIn("ET,1,181", text)
        self.assertIn("NBLOCK,6,SOLID,4,4", text)
        self.assertIn("EBLOCK,19,SOLID,2,2", text)

    def test_abaqus_solid_export_uses_c3d4_tetrahedra(self) -> None:
        """Abaqus solid export must write volume tetra elements."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "solid.inp"
            export_abaqus_tet4_inp(path, _FakeSolidMesh())
            text = path.read_text(encoding="ascii")
        self.assertIn("*ELEMENT, TYPE=C3D4", text)
        self.assertIn("1, 1, 2, 3, 4", text)

    def test_ansys_solid_export_uses_solid285_tetrahedra(self) -> None:
        """Ansys solid export must write tetrahedral solid elements."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "solid.cdb"
            export_ansys_tet4_cdb(path, _FakeSolidMesh())
            text = path.read_text(encoding="ascii")
        self.assertIn("ET,1,285", text)
        self.assertIn("NBLOCK,6,SOLID,4,4", text)
        self.assertIn("EBLOCK,19,SOLID,1,1", text)

    def test_abaqus_volume_export_uses_c3d8_hexahedra(self) -> None:
        """Abaqus volume export must support Fast Hex meshes."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "solid_hex.inp"
            export_abaqus_volume_inp(path, _FakeHexMesh())
            text = path.read_text(encoding="ascii")
        self.assertIn("*ELEMENT, TYPE=C3D8", text)
        self.assertIn("1, 1, 2, 3, 4, 5, 6, 7, 8", text)

    def test_ansys_volume_export_uses_solid185_hexahedra(self) -> None:
        """Ansys volume export must support Fast Hex meshes."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "solid_hex.cdb"
            export_ansys_volume_cdb(path, _FakeHexMesh())
            text = path.read_text(encoding="ascii")
        self.assertIn("ET,1,185", text)
        self.assertIn("NBLOCK,6,SOLID,8,8", text)
        self.assertIn("EBLOCK,19,SOLID,1,1", text)

    def test_fluent_surface_export_round_trips_as_triangles(self) -> None:
        """Fluent export must remain a readable triangle surface mesh."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "surface.msh"
            export_mesh(str(path), self.vertices, self.faces, MESH_EXPORT_FORMAT_FLUENT)
            imported = meshio.read(path)
            self.assertEqual(len(imported.cells_dict["triangle"]), len(self.faces))

    def test_export_path_replaces_old_extension(self) -> None:
        """Choosing another mesh format must not keep the old STL extension."""
        path = export_mesh_path("Gitterburg_output.stl", MESH_EXPORT_FORMAT_3MF)
        self.assertTrue(path.endswith(".3mf"))

    def test_step_export_keeps_stp_alias(self) -> None:
        """STEP export must preserve the supported short STP extension."""
        path = export_mesh_path("Gitterburg_output.stp", MESH_EXPORT_FORMAT_STEP)
        self.assertTrue(path.endswith(".stp"))

    def test_step_export_round_trips_as_valid_shape(self) -> None:
        """STEP export must round-trip through Open CASCADE with every face."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.step"
            faces = np.array([[0, 1, 2], [0, 1, 3], [1, 2, 3], [2, 0, 3]], dtype=np.int32)
            export_mesh(str(path), self.vertices, faces, MESH_EXPORT_FORMAT_STEP)
            reader = STEPControl_Reader()
            self.assertEqual(reader.ReadFile(str(path)), IFSelect_RetDone)
            reader.TransferRoots()
            shape = reader.OneShape()
            self.assertTrue(BRepCheck_Analyzer(shape).IsValid())
            self.assertEqual(self._shape_face_count(shape), len(faces))
            self.assertNotIn("TRIANGULATED_FACE_SET", path.read_text(encoding="ascii"))

    def test_export_buttons_use_shared_mesh_export_dialog(self) -> None:
        """Main and region export paths should use one shared format picker."""
        paths = (
            ROOT / "ui_components" / "main_window_geometry_project_mixin.py",
            ROOT / "ui_components" / "region_studio_visual_sync_mixin.py",
            ROOT / "ui_components" / "region_designer_preview_mixin.py",
        )
        for path in paths:
            source = path.read_text(encoding="utf-8")
            self.assertIn("select_mesh_export_path", source, str(path))
            self.assertNotIn("STL files (*.stl)", source, str(path))

    @staticmethod
    def _supported_formats() -> tuple[str, ...]:
        return (
            MESH_EXPORT_FORMAT_STL,
            MESH_EXPORT_FORMAT_OBJ,
            MESH_EXPORT_FORMAT_PLY,
            MESH_EXPORT_FORMAT_VTP,
            MESH_EXPORT_FORMAT_3MF,
            MESH_EXPORT_FORMAT_ABAQUS,
            MESH_EXPORT_FORMAT_ANSYS,
            MESH_EXPORT_FORMAT_FLUENT,
            MESH_EXPORT_FORMAT_STEP,
        )

    @staticmethod
    def _shape_face_count(shape) -> int:
        explorer = TopExp_Explorer(shape, TopAbs_FACE)
        count = 0
        while explorer.More():
            count += 1
            explorer.Next()
        return count


class _FakeSolidMesh:
    """Minimal VTK-like tetra mesh for solid FEA export tests."""

    points = np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
        dtype=np.float64,
    )
    cells = np.array([4, 0, 1, 2, 3], dtype=np.int64)
    celltypes = np.array([10], dtype=np.uint8)


class _FakeHexMesh:
    """Minimal VTK-like hexahedral mesh for solid FEA export tests."""

    points = np.array(
        [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]],
        dtype=np.float64,
    )
    cells = np.array([8, 0, 1, 2, 3, 4, 5, 6, 7], dtype=np.int64)
    celltypes = np.array([12], dtype=np.uint8)


if __name__ == "__main__":
    unittest.main()
