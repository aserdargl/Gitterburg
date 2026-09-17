from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from core.analysis import extract_solid_mesh
from core.surface_extraction_policy import (
    surface_extraction_profile,
    surface_worker_count,
)


class SurfaceExtractionPolicyTests(unittest.TestCase):
    """Validate the measured exact-mesh extraction policy."""

    def test_production_path_uses_single_flying_edges_call(self) -> None:
        """The slower weld-heavy slab path must not return by default."""
        self.assertEqual(1, surface_worker_count(928))
        profile = surface_extraction_profile(929)
        self.assertEqual("single_flying_edges", profile["surface_mesh_strategy"])

    def test_explicit_benchmark_can_compare_partition_workers(self) -> None:
        """Benchmarks retain a bounded opt-in worker matrix."""
        self.assertEqual(8, surface_worker_count(928, requested_workers=16))

    def test_surface_extraction_skips_legacy_expansions(self) -> None:
        """Extraction must not restore either repeated expansion path."""
        source = Path("core/analysis.py").read_text(encoding="utf-8")
        rust_source = Path("rust/gitterburg_accel/src/mesh.rs").read_text(encoding="utf-8")
        self.assertNotIn("ExportLegacyFormat", source)
        self.assertNotIn("append_clean_face", rust_source)

    def test_std_thread_backend_preserves_exact_mesh_arrays(self) -> None:
        """Parallel Flying Edges must preserve the canonical mesh output."""
        import vtk

        original = str(vtk.vtkSMPTools.GetBackend())
        if not vtk.vtkSMPTools.SetBackend("STDThread"):
            self.skipTest("VTK STDThread backend is unavailable")
        try:
            parallel = _surface_with_backend(vtk, "STDThread")
            sequential = _surface_with_backend(vtk, "Sequential")
        finally:
            vtk.vtkSMPTools.SetBackend(original)
        np.testing.assert_array_equal(sequential[0], parallel[0])
        np.testing.assert_array_equal(sequential[1], parallel[1])


def _surface_with_backend(vtk, backend):
    vtk.vtkSMPTools.SetBackend(backend)
    axis = np.linspace(0.0, 1.0, 32, dtype=np.float32)
    x_grid, y_grid, z_grid = np.meshgrid(axis, axis, axis, indexing="ij")
    signed = x_grid * x_grid + y_grid * y_grid + z_grid * z_grid - 0.5
    return extract_solid_mesh(signed, x_grid, y_grid, z_grid)


if __name__ == "__main__":
    unittest.main()
