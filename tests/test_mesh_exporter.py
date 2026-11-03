from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer

from services.mesh_export_constants import (
    MESH_EXPORT_FORMAT_3MF,
    MESH_EXPORT_EXTENSION_BY_FORMAT,
    MESH_EXPORT_FORMAT_OBJ,
    MESH_EXPORT_FORMAT_PLY,
    MESH_EXPORT_FORMAT_STL,
    MESH_EXPORT_FORMAT_VTP,
)
from services.mesh_exporter import export_mesh, export_mesh_path
from services.step_mesh_exporter import export_step_solid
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

    def test_3mf_package_declares_relationship_content_type(self) -> None:
        """The OPC package must declare its relationships part for external readers."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.3mf"
            export_mesh(str(path), self.vertices, self.faces, MESH_EXPORT_FORMAT_3MF)
            with ZipFile(path) as package:
                root = ElementTree.fromstring(package.read("[Content_Types].xml"))
        declarations = {
            (item.attrib.get("Extension"), item.attrib["ContentType"]) for item in root
        }
        self.assertIn(
            ("rels", "application/vnd.openxmlformats-package.relationships+xml"),
            declarations,
        )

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

    def test_export_path_replaces_old_extension(self) -> None:
        """Choosing another mesh format must not keep the old STL extension."""
        path = export_mesh_path("Gitterburg_output.stl", MESH_EXPORT_FORMAT_3MF)
        self.assertTrue(path.endswith(".3mf"))

    def test_step_solid_export_round_trips_as_valid_brep_solid(self) -> None:
        """STEP solid export must round-trip as a closed Open CASCADE solid."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.step"
            faces = np.array(
                [[0, 1, 2], [0, 1, 3], [1, 2, 3], [2, 0, 3]], dtype=np.int32
            )
            export_step_solid(path, self.vertices, faces)
            reader = STEPControl_Reader()
            self.assertEqual(reader.ReadFile(str(path)), IFSelect_RetDone)
            reader.TransferRoots()
            shape = reader.OneShape()
            self.assertTrue(BRepCheck_Analyzer(shape).IsValid())
            self.assertEqual(TopAbs_SOLID, shape.ShapeType())
            self.assertEqual(self._shape_face_count(shape), len(faces))
            self.assertNotIn("TRIANGULATED_FACE_SET", path.read_text(encoding="ascii"))

    def test_step_solid_export_rejects_open_surface(self) -> None:
        """An open triangle surface must never be exported as a STEP solid."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "open.step"
            with self.assertRaisesRegex(ValueError, "closed"):
                export_step_solid(path, self.vertices, self.faces)

    def test_export_buttons_use_shared_mesh_export_dialog(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from ui_components import main_window_geometry_project_mixin as main
        from ui_components import region_studio_visual_sync_mixin as studio
        from ui_components import region_designer_preview_mixin as designer

        host = main.MainWindowGeometryProjectMixin()
        host.current_mode = "Normal"
        host._lattice_export_filename = Mock(return_value="part.stl")
        host.ensure_product_for_action = Mock(side_effect=lambda action: action())
        host._start_surface_mesh_export = Mock()
        with patch.object(
            main, "select_mesh_export_path", return_value=("obj", "chosen.obj")
        ) as picker:
            host.save_current_surface_mesh()
        picker.assert_called_once_with(host, "part.stl", mesh_format=None)
        host._start_surface_mesh_export.assert_called_once_with("chosen.obj", "obj")
        region = studio.RegionStudioVisualSyncMixin()
        region.app = SimpleNamespace(
            region_studio_project=SimpleNamespace(regions=[object()])
        )
        region._region_studio_sync_project = Mock()
        region._start_region_studio_mesh_export = Mock()
        with patch.object(
            studio, "select_mesh_export_path", return_value=("ply", "chosen.ply")
        ) as picker:
            region._region_studio_export()
        picker.assert_called_once_with(
            region.app, "region_studio_output.stl", mesh_format=None
        )
        region._start_region_studio_mesh_export.assert_called_once_with(
            "chosen.ply", "ply"
        )
        window = designer.RegionDesignerPreviewMixin()
        window.project = SimpleNamespace(output="part.stl")
        window._sync_project_from_table = Mock()
        window.app_window = SimpleNamespace(_start_background_task=Mock())
        window._start_region_export = Mock()
        with patch.object(
            designer, "select_mesh_export_path", return_value=("vtp", "chosen.vtp")
        ) as picker:
            window.export_stl()
        picker.assert_called_once_with(window, "part.stl")
        self.assertEqual(
            ("chosen.vtp", "vtp"), window._start_region_export.call_args.args[1:]
        )

    @staticmethod
    def _supported_formats() -> tuple[str, ...]:
        return (
            MESH_EXPORT_FORMAT_STL,
            MESH_EXPORT_FORMAT_OBJ,
            MESH_EXPORT_FORMAT_PLY,
            MESH_EXPORT_FORMAT_VTP,
            MESH_EXPORT_FORMAT_3MF,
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
        [
            [0, 0, 0],
            [1, 0, 0],
            [1, 1, 0],
            [0, 1, 0],
            [0, 0, 1],
            [1, 0, 1],
            [1, 1, 1],
            [0, 1, 1],
        ],
        dtype=np.float64,
    )
    cells = np.array([8, 0, 1, 2, 3, 4, 5, 6, 7], dtype=np.int64)
    celltypes = np.array([12], dtype=np.uint8)


if __name__ == "__main__":
    unittest.main()
