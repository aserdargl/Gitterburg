from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np
import pyvista as pv

from services.printability_trap_analysis import analyze_trapped_material


class PrintabilityTrapAnalysisTest(unittest.TestCase):
    def test_solid_cube_has_no_closed_trapped_cavity(self) -> None:
        """A normal closed solid must not report a trapped empty region."""
        mesh = pv.Cube(bounds=(-1, 1, -1, 1, -1, 1)).triangulate()
        result = analyze_trapped_material(mesh.points, _faces(mesh))

        self.assertTrue(result.is_success)
        self.assertEqual(0, len(result.value.cavities))
        self.assertIsNone(result.value.overlay_mesh)

    def test_hollow_cube_reports_closed_trapped_cavity(self) -> None:
        """A sealed internal void must be reported as a trapped cavity."""
        mesh = _hollow_cube()
        result = analyze_trapped_material(mesh.points, _faces(mesh))

        self.assertTrue(result.is_success)
        self.assertGreaterEqual(len(result.value.cavities), 1)
        self.assertGreater(result.value.total_volume_mm3, 0.0)
        self.assertIsNotNone(result.value.overlay_mesh)
        # Cavity overlay vertices must lie within the inner shell bounds (±0.35)
        self.assertLess(float(np.max(np.abs(result.value.overlay_mesh.vertices))), 0.5)

    def test_separate_closed_outer_shells_are_not_traps(self) -> None:
        """Closed STL shells beside each other must not be treated as internal traps."""
        mesh = _two_separate_cubes()
        result = analyze_trapped_material(mesh.points, _faces(mesh))

        self.assertTrue(result.is_success)
        self.assertEqual(0, len(result.value.cavities))
        self.assertIsNone(result.value.overlay_mesh)

    def test_solid_inner_structural_element_is_not_a_trap(self) -> None:
        """A solid inner component (e.g. gyroid lattice) must NOT be flagged as a trap.

        Structural elements have outward face normals → positive signed volume.
        Only inner shells with reversed normals (negative signed volume) represent
        sealed voids in the STL convention.
        """
        mesh = _outer_shell_with_inner_solid()
        result = analyze_trapped_material(mesh.points, _faces(mesh))

        self.assertTrue(result.is_success)
        self.assertEqual(0, len(result.value.cavities))
        self.assertIsNone(result.value.overlay_mesh)

    def test_display_panel_exposes_trap_analysis_button(self) -> None:
        """Display panel must keep the trap analysis button wired to the service path."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")

        self.assertIn("TRAP_ANALYSIS_BUTTON_TEXT", source)
        self.assertIn("self.trap_analysis_button.clicked.connect(self.run_trap_analysis)", source)
        self.assertLess(
            source.index("display_layout.addWidget(self.trap_analysis_button"),
            source.index("display_layout.addWidget(self.section_button"),
        )

    def test_trap_button_uses_short_label(self) -> None:
        """Trap button label must stay compact in the right Display group."""
        source = Path("services/printability_constants.py").read_text(encoding="utf-8")

        self.assertIn('TRAP_ANALYSIS_BUTTON_TEXT = "Trap"', source)
        self.assertNotIn("Trap\\nAnalysis", source)


def _faces(mesh) -> np.ndarray:
    return mesh.faces.reshape(-1, 4)[:, 1:4]


def _hollow_cube():
    outer = pv.Cube(bounds=(-1, 1, -1, 1, -1, 1)).triangulate()
    inner = pv.Cube(bounds=(-0.35, 0.35, -0.35, 0.35, -0.35, 0.35)).triangulate()
    inner_faces = inner.faces.reshape(-1, 4).copy()
    inner_faces[:, [1, 3]] = inner_faces[:, [3, 1]]
    return outer + pv.PolyData(inner.points, inner_faces.ravel())


def _outer_shell_with_inner_solid():
    """Outer cube + inner cube with CORRECT (outward) normals = structural element, not void."""
    outer = pv.Cube(bounds=(-1, 1, -1, 1, -1, 1)).triangulate()
    inner = pv.Cube(bounds=(-0.35, 0.35, -0.35, 0.35, -0.35, 0.35)).triangulate()
    # Inner cube keeps its original outward normals → positive signed volume → solid
    return outer + inner


def _two_separate_cubes():
    left = pv.Cube(bounds=(-1, 1, -1, 1, -1, 1)).triangulate()
    right = pv.Cube(bounds=(2, 3, -0.5, 0.5, -0.5, 0.5)).triangulate()
    return left + right


if __name__ == "__main__":
    unittest.main()
