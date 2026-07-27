from __future__ import annotations

import unittest
from types import SimpleNamespace

import numpy as np
import pyvista as pv

from services.adaptive_tetra_mesher import tetrahedralize_surface
from services.solid_volume_constants import VTK_TETRA_CELL_TYPE
from services.tetra_interior_policy import (
    ADAPTIVE_TETRA_INTERIOR_KEY,
    DEFAULT_ADAPTIVE_TETRA_INTERIOR,
    TETRA_INTERIOR_SIZE_FACTOR,
    adaptive_tetra_interior_requested,
    tetra_interior_target_size,
)


class AdaptiveTetraMesherTest(unittest.TestCase):
    """Protect adaptive interior sizing and constrained surface behavior."""

    def test_option_defaults_on_and_accepts_explicit_off(self) -> None:
        """Missing state must enable the option while false retains dense meshing."""
        self.assertTrue(DEFAULT_ADAPTIVE_TETRA_INTERIOR)
        self.assertTrue(adaptive_tetra_interior_requested({}))
        self.assertFalse(
            adaptive_tetra_interior_requested({ADAPTIVE_TETRA_INTERIOR_KEY: False})
        )

    def test_target_size_is_three_times_applied_surface_spacing(self) -> None:
        """Interior sizing must use the generated spacing rather than UI guesses."""
        model = SimpleNamespace(profile={"resolution_applied_spacing_mm": 0.2})
        result = tetra_interior_target_size(model)
        self.assertTrue(result.is_success)
        self.assertEqual(0.2 * TETRA_INTERIOR_SIZE_FACTOR, result.value)

    def test_coarser_target_reduces_cells_and_preserves_cube_boundary(self) -> None:
        """A larger interior target must reduce cells without moving the boundary."""
        surface = pv.Cube().triangulate().subdivide(3, subfilter="linear")
        fine = tetrahedralize_surface(surface.points, _faces(surface), 0.2)
        coarse = tetrahedralize_surface(surface.points, _faces(surface), 0.4)
        self.assertTrue(fine.is_success, fine.error)
        self.assertTrue(coarse.is_success, coarse.error)
        self.assertLess(coarse.value.n_cells, fine.value.n_cells)
        self.assertTrue(np.all(coarse.value.celltypes == VTK_TETRA_CELL_TYPE))
        boundary = coarse.value.extract_surface(algorithm="dataset_surface")
        self.assertAlmostEqual(surface.area, boundary.area, places=10)


def _faces(surface: pv.PolyData) -> np.ndarray:
    return surface.faces.reshape(-1, 4)[:, 1:]


if __name__ == "__main__":
    unittest.main()
