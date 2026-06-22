from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.gcode_fdm_importer import import_gcode_as_fdm_model, parse_gcode_extrusions, parse_gcode_printing_metadata


class GCodeFdmImporterTest(unittest.TestCase):
    """Regression checks for converting G-code extrusion paths to STL mesh."""

    def test_parser_keeps_only_extruding_moves(self) -> None:
        """Parser must ignore travel moves and keep positive E extrusion paths."""
        segments = parse_gcode_extrusions(_sample_gcode())

        self.assertEqual(2, len(segments))
        self.assertEqual(0.2, segments[0].end[2])
        self.assertEqual(0.4, segments[1].end[2])

    def test_import_builds_mesh_from_gcode_paths(self) -> None:
        """G-code import must create mesh vertices and faces for STL export."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.gcode"
            path.write_text(_sample_gcode(), encoding="utf-8")

            result = import_gcode_as_fdm_model(path, 0.2, 0.4)

        self.assertGreater(result.model.vertices.shape[0], 0)
        self.assertGreater(result.model.faces.shape[0], 0)
        self.assertEqual(2, result.metrics["path_count"])
        self.assertEqual(2, result.metrics["layer_count"])
        self.assertEqual(0.4, result.metrics["nozzle_diameter"])

    def test_connected_toolpath_imports_as_one_continuous_bead(self) -> None:
        """Connected moves must form one bead instead of separate brick blocks."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "connected.gcode"
            path.write_text(_connected_path_gcode(), encoding="utf-8")

            result = import_gcode_as_fdm_model(path, 0.2, 0.4)

        self.assertEqual(12, result.model.vertices.shape[0])
        self.assertEqual(20, result.model.faces.shape[0])
        self.assertEqual(2, result.metrics["path_count"])

    def test_metadata_overrides_supplied_printing_parameters(self) -> None:
        """G-code layer and nozzle metadata must be used when present."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.gcode"
            path.write_text(_metadata_gcode(), encoding="utf-8")

            result = import_gcode_as_fdm_model(path, 0.2, 0.4)

        self.assertEqual(0.16, result.metrics["layer_thickness"])
        self.assertEqual(0.6, result.metrics["nozzle_diameter"])

    def test_parser_reads_common_printing_metadata_keys(self) -> None:
        """Metadata parser must support common slicer layer and nozzle names."""
        metadata = parse_gcode_printing_metadata("; layer_height = 0.18\n; nozzle_diameter[0] = 0.45")

        self.assertEqual(0.18, metadata["layer_thickness"])
        self.assertEqual(0.45, metadata["nozzle_diameter"])

    def test_parser_expands_ij_arc_moves(self) -> None:
        """G2/G3 I/J arcs must become curved extrusion segment chains."""
        segments = parse_gcode_extrusions(_ij_arc_gcode())

        self.assertGreater(len(segments), 8)
        self.assertAlmostEqual(10.0, float(segments[-1].end[0]), places=4)
        self.assertAlmostEqual(10.0, float(segments[-1].end[1]), places=4)

    def test_parser_expands_radius_arc_moves(self) -> None:
        """G2/G3 R arcs must become curved extrusion segment chains."""
        segments = parse_gcode_extrusions(_radius_arc_gcode())

        self.assertGreater(len(segments), 8)
        self.assertAlmostEqual(10.0, float(segments[-1].end[0]), places=4)
        self.assertAlmostEqual(10.0, float(segments[-1].end[1]), places=4)


def _sample_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2 F1200",
            "G1 X10 Y0 E0.5",
            "G1 X10 Y10",
            "G1 X10 Y10 Z0.4",
            "G1 X0 Y10 E1.0",
        ]
    )


def _metadata_gcode() -> str:
    return "\n".join(
        [
            "; layer_height = 0.16",
            "; nozzle_diameter = 0.6",
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.16",
            "G1 X10 Y0 E0.5",
        ]
    )


def _connected_path_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.5",
            "G1 X10 Y10 E1.0",
        ]
    )


def _ij_arc_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G3 X10 Y10 I0 J10 E1.0",
        ]
    )


def _radius_arc_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G3 X10 Y10 R10 E1.0",
        ]
    )


if __name__ == "__main__":
    unittest.main()
