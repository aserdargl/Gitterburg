from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np
import pytest

from services.model_service_fields import GenerationCancelledError
from services.signed_field_volume_mesher import (
    SignedFieldVolumeInput,
    tetrahedralize_signed_field,
)
from services.solid_volume_constants import VTK_TETRA_CELL_TYPE
from services.volume_mesh_constants import (
    VOLUME_MESH_BACKEND_ATTRIBUTE,
    VOLUME_MESH_WORKERS_PROFILE_KEY,
)


class SignedFieldVolumeMesherTest(unittest.TestCase):
    """Regression tests for pore-preserving tetrahedral meshing."""

    def test_torus_hole_is_preserved_by_tetrahedral_mesh(self) -> None:
        """Tetrahedralization must not fill the central pore."""
        result = tetrahedralize_signed_field(_torus_input())

        self.assertTrue(result.is_success, result.error)
        self.assertEqual(-1, result.value.find_containing_cell((0.0, 0.0, 0.0)))
        self.assertTrue(np.all(result.value.celltypes == VTK_TETRA_CELL_TYPE))

    def test_torus_volume_tracks_signed_field_geometry(self) -> None:
        """Generated tetra volume must remain close to the sampled torus volume."""
        result = tetrahedralize_signed_field(_torus_input())
        expected_volume = 2.0 * np.pi * np.pi * 0.9 * 0.25**2

        self.assertTrue(result.is_success, result.error)
        self.assertLess(abs(result.value.volume - expected_volume) / expected_volume, 0.08)

    def test_cancelled_volume_filter_raises_generation_cancellation(self) -> None:
        """Native volume generation must observe cancellation before starting."""
        with pytest.raises(GenerationCancelledError):
            tetrahedralize_signed_field(_torus_input(), lambda: True)

    def test_parallel_volume_workers_can_be_cancelled(self) -> None:
        """Parallel workers must stop when cancellation arrives after startup."""
        checks = iter((False, True))

        with pytest.raises(GenerationCancelledError):
            tetrahedralize_signed_field(
                _torus_input(),
                lambda: next(checks, True),
                worker_count=2,
            )

    def test_old_serial_two_filter_path_cannot_return(self) -> None:
        import vtk
        from services.vtk_volume_clipper import _volume_clipper, _vtk_image
        clipper = _volume_clipper(vtk, _vtk_image(vtk, _torus_input()))
        self.assertIsInstance(clipper, vtk.vtkClipVolume)
        self.assertTrue(clipper.GetInsideOut())
        self.assertFalse(clipper.GetMixed3DCellGeneration())
        self.assertFalse(clipper.GetGenerateClippedOutput())
        clipper.Update()
        self.assertGreater(clipper.GetOutput().GetNumberOfCells(), 0)

    def test_parallel_slabs_match_direct_volume_mesh(self) -> None:
        """Merged worker slabs must retain the exact direct volume result."""
        direct = tetrahedralize_signed_field(_torus_input(), worker_count=1)
        from concurrent.futures import ThreadPoolExecutor
        # Keep real slab clipping and merging while isolating unavailable
        # process-pool named pipes in restricted Windows test sessions.
        with patch("services.parallel_volume_mesher.ProcessPoolExecutor", ThreadPoolExecutor):
            parallel = tetrahedralize_signed_field(_torus_input(), worker_count=2)

        self.assertTrue(direct.is_success, direct.error)
        self.assertTrue(parallel.is_success, parallel.error)
        self.assertEqual(direct.value.n_cells, parallel.value.n_cells)
        self.assertEqual(direct.value.n_points, parallel.value.n_points)
        self.assertAlmostEqual(direct.value.volume, parallel.value.volume, places=10)
        direct_surface = direct.value.extract_surface(algorithm="dataset_surface")
        parallel_surface = parallel.value.extract_surface(algorithm="dataset_surface")
        self.assertEqual(direct_surface.n_cells, parallel_surface.n_cells)
        self.assertAlmostEqual(direct_surface.area, parallel_surface.area, places=10)
        profile = getattr(parallel.value, VOLUME_MESH_BACKEND_ATTRIBUTE)
        self.assertEqual(2.0, profile[VOLUME_MESH_WORKERS_PROFILE_KEY])

    def test_parallel_failure_falls_back_to_direct_cpu(self) -> None:
        """A worker failure must retain the exact direct CPU path."""
        with patch(
            "services.signed_field_volume_mesher.parallel_tetrahedralize",
            side_effect=RuntimeError("worker unavailable"),
        ):
            result = tetrahedralize_signed_field(_torus_input(), worker_count=2)

        self.assertTrue(result.is_success, result.error)
        profile = getattr(result.value, VOLUME_MESH_BACKEND_ATTRIBUTE)
        self.assertEqual(1.0, profile[VOLUME_MESH_WORKERS_PROFILE_KEY])


def _torus_input() -> SignedFieldVolumeInput:
    axis = np.linspace(-1.4, 1.4, 28, dtype=np.float32)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    field = (np.sqrt(x * x + y * y) - 0.9) ** 2 + z * z - 0.25**2
    bounds = (float(axis[0]), float(axis[0]), float(axis[0]))
    upper = (float(axis[-1]), float(axis[-1]), float(axis[-1]))
    return SignedFieldVolumeInput(field.astype(np.float32), bounds, upper)


if __name__ == "__main__":
    unittest.main()
