from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mode_catalog import NON_GENERATIVE_MODES, SUB_TABS
from services.cad_sketch_mode import CAD_SKETCH_MODE
from services.import_geometry import load_imported_geometry
from services.sketch_export import export_sketch_profile
from services.sketch_extrusion import build_extruded_profile_mesh
from services.sketch_profile import SketchProfile


class CadSketchModuleTest(unittest.TestCase):
    """Regression checks for the 2D sketch-to-3D CAD module."""

    def test_rectangle_profile_extrudes_to_closed_mesh(self) -> None:
        """A rectangle sketch must create the expected prism topology."""
        vertices, faces = build_extruded_profile_mesh(_rectangle_profile(), 5.0)
        self.assertEqual(vertices.shape, (8, 3))
        self.assertEqual(faces.shape, (12, 3))

    def test_exported_sketch_reuses_imported_geometry_loader(self) -> None:
        """Sketch output must return through the existing CAD import path."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sketch.stl"
            exported = export_sketch_profile(_rectangle_profile(), 5.0, str(path))
            geometry = load_imported_geometry(exported)
            self.assertEqual(Path(exported).suffix.lower(), ".stl")
            self.assertGreater(geometry.mesh.n_points, 0)

    def test_cad_sketch_is_cad_sub_tab_not_header_action(self) -> None:
        """Sketch must live under CAD and must not return as a header action."""
        navigation = _source("ui_components/navigation.py")
        layout = _source("ui_components/main_window_layout.py")
        self.assertIn(CAD_SKETCH_MODE, SUB_TABS["regions"])
        self.assertIn(CAD_SKETCH_MODE, NON_GENERATIVE_MODES)
        self.assertNotIn('"cad_sketch"', navigation)
        self.assertIn("self.btn_region_designer", layout)
        self.assertNotIn("self.btn_cad_sketch", layout)

    def test_cad_sketch_page_opens_existing_editor(self) -> None:
        """The CAD sub-tab page must reuse the existing sketch editor entrypoint."""
        page = _source("ui_components/cad_sketch_page.py")
        self.assertIn("button.clicked.connect(self.app.open_cad_sketch)", page)


def _rectangle_profile() -> SketchProfile:
    return SketchProfile("Rectangle", ((0.0, 0.0), (10.0, 0.0), (10.0, 4.0), (0.0, 4.0)))


def _source(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
