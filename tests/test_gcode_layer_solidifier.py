from __future__ import annotations

import tempfile
import unittest
from math import pi
from pathlib import Path

import pyvista as pv

from services.gcode_fdm_importer import parse_gcode_extrusions
from services.gcode_layer_solidifier_constants import GCODE_SOLIDIFY_MAX_LOOP_SAMPLE_POINTS
from services.gcode_layer_solidifier import solidify_gcode_layers, solidify_segments


class GCodeLayerSolidifierTest(unittest.TestCase):
    """Regression checks for solid layer generation from closed G-code contours."""

    def test_solidify_segments_builds_one_solid_layer(self) -> None:
        """Closed extrusion contour must become one solid slab mesh."""
        segments = parse_gcode_extrusions(_closed_square_gcode())

        vertices, faces, metrics = solidify_segments(segments, 0.2)

        self.assertGreater(vertices.shape[0], 0)
        self.assertGreater(faces.shape[0], 0)
        self.assertGreater(vertices.shape[0], 8)
        self.assertEqual(1, metrics["loop_count"])
        self.assertEqual(1, metrics["layer_count"])

    def test_solidify_gcode_layers_imports_from_file(self) -> None:
        """Solidifier must create an STL-ready GeneratedModel from a G-code file."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")

            result = solidify_gcode_layers(path, 0.2)

        self.assertGreater(result.model.vertices.shape[0], 0)
        self.assertGreater(result.model.faces.shape[0], 0)
        self.assertIn("gcode_layer_solid", result.model.profile)

    def test_solidify_accepts_closed_arc_contour(self) -> None:
        """Closed contours containing G2/G3 arcs must become solid layers."""
        segments = parse_gcode_extrusions(_closed_arc_contour_gcode())

        vertices, faces, metrics = solidify_segments(segments, 0.2)

        self.assertGreater(vertices.shape[0], 0)
        self.assertGreater(faces.shape[0], 0)
        self.assertEqual(1, metrics["loop_count"])

    def test_solidify_rejects_open_layer_contour(self) -> None:
        """Solidify must not auto-close open contours after Complete Solid removal."""
        segments = parse_gcode_extrusions(_open_square_gcode())

        vertices, faces, metrics = solidify_segments(segments, 0.2)

        self.assertEqual(0, vertices.shape[0])
        self.assertEqual(0, faces.shape[0])
        self.assertEqual(0, metrics["loop_count"])

    def test_mesh_size_controls_solid_layer_resolution(self) -> None:
        """Smaller mesh size must create a denser solid layer mesh."""
        segments = parse_gcode_extrusions(_closed_square_gcode())

        coarse_vertices, _coarse_faces, _coarse_metrics = solidify_segments(segments, 0.2, mesh_size=5.0)
        fine_vertices, _fine_faces, _fine_metrics = solidify_segments(segments, 0.2, mesh_size=0.5)

        self.assertGreater(fine_vertices.shape[0], coarse_vertices.shape[0])

    def test_solid_layers_touch_between_gcode_z_levels(self) -> None:
        """Generated layer slabs must not leave gaps between G-code Z levels."""
        segments = parse_gcode_extrusions(_two_layer_square_gcode())

        vertices, faces, metrics = solidify_segments(segments, 0.2)
        z_values = {round(float(value), 6) for value in vertices[:, 2]}

        self.assertEqual(2, metrics["layer_count"])
        self.assertIn(0.3, z_values)
        self.assertIn(0.6, z_values)
        self.assertNotIn(0.4, z_values)
        self.assertEqual(0, pv.PolyData.from_regular_faces(vertices, faces).n_open_edges)
        # Top and bottom of a 10 x 10 stack plus four walls, with no internal caps.
        self.assertAlmostEqual(220.0, metrics["surface_area"], places=3)

    def test_fine_mesh_improves_full_circle_gcode_geometry(self) -> None:
        gcode = "G90\nM82\nG92 E0\nG1 X10 Y0 Z0.2\nG3 X10 Y0 I-10 E1\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "circle.gcode"
            path.write_text(gcode, encoding="utf-8")
            coarse = solidify_gcode_layers(path, 0.2, mesh_size=5.0).model
            fine = solidify_gcode_layers(path, 0.2, mesh_size=0.2).model

        self.assertGreater(len(coarse.faces), 0)
        self.assertGreater(len(fine.faces), len(coarse.faces))
        cylinder_area = 2 * pi * 10 * (10 + 0.2)
        self.assertLess(
            abs(fine.stats.surface_area - cylinder_area),
            abs(coarse.stats.surface_area - cylinder_area),
        )

    def test_tiny_mesh_size_is_capped_for_large_gcode_loop(self) -> None:
        """Tiny mesh size must not explode contour sampling for large prints."""
        segments = parse_gcode_extrusions(_large_square_gcode())

        vertices, _faces, metrics = solidify_segments(segments, 0.2, mesh_size=0.001)

        self.assertEqual(1, metrics["loop_count"])
        self.assertLessEqual(len(vertices), GCODE_SOLIDIFY_MAX_LOOP_SAMPLE_POINTS * 2)

def _closed_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.2",
            "G1 X10 Y10 E0.4",
            "G1 X0 Y10 E0.6",
            "G1 X0 Y0 E0.8",
        ]
    )


def _open_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.2",
            "G1 X10 Y10 E0.4",
            "G1 X0 Y10 E0.6",
        ]
    )


def _closed_arc_contour_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.2",
            "G3 X20 Y10 I0 J10 E0.5",
            "G1 X20 Y20 E0.8",
            "G1 X0 Y20 E1.1",
            "G1 X0 Y0 E1.4",
        ]
    )


def _two_layer_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.3",
            "G1 X10 Y0 E0.2",
            "G1 X10 Y10 E0.4",
            "G1 X0 Y10 E0.6",
            "G1 X0 Y0 E0.8",
            "G1 X0 Y0 Z0.6",
            "G1 X10 Y0 E1.0",
            "G1 X10 Y10 E1.2",
            "G1 X0 Y10 E1.4",
            "G1 X0 Y0 E1.6",
        ]
    )


def _large_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X1000 Y0 E1.0",
            "G1 X1000 Y1000 E2.0",
            "G1 X0 Y1000 E3.0",
            "G1 X0 Y0 E4.0",
        ]
    )


if __name__ == "__main__":
    unittest.main()
