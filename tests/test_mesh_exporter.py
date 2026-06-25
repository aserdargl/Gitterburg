from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from services.mesh_export_constants import (
    MESH_EXPORT_FORMAT_3MF,
    MESH_EXPORT_FORMAT_OBJ,
    MESH_EXPORT_FORMAT_PLY,
    MESH_EXPORT_FORMAT_STL,
    MESH_EXPORT_FORMAT_VTP,
    MESH_EXPORT_UNSUPPORTED_STEP_MESSAGE,
)
from services.mesh_exporter import export_mesh, export_mesh_path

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
                path = Path(tmp) / f"mesh.{mesh_format.lower()}"
                export_mesh(str(path), self.vertices, self.faces, mesh_format)
                self.assertGreater(path.stat().st_size, 0, mesh_format)

    def test_3mf_export_contains_required_model_part(self) -> None:
        """3MF export must be a valid package with a 3D model part."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.3mf"
            export_mesh(str(path), self.vertices, self.faces, MESH_EXPORT_FORMAT_3MF)
            with ZipFile(path) as package:
                self.assertIn("3D/3dmodel.model", package.namelist())

    def test_export_path_replaces_old_extension(self) -> None:
        """Choosing another mesh format must not keep the old STL extension."""
        path = export_mesh_path("Gitterburg_output.stl", MESH_EXPORT_FORMAT_3MF)
        self.assertTrue(path.endswith(".3mf"))

    def test_step_message_says_real_step_is_unsupported(self) -> None:
        """STEP must stay blocked until a true CAD export path exists."""
        self.assertIn("triangle mesh", MESH_EXPORT_UNSUPPORTED_STEP_MESSAGE)
        self.assertIn("not supported", MESH_EXPORT_UNSUPPORTED_STEP_MESSAGE)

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
        )


if __name__ == "__main__":
    unittest.main()
