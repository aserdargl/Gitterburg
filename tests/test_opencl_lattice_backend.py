from __future__ import annotations

import unittest

import numpy as np

from core.libraries import LATTICE_FUNCTIONS
from services.lattice_kernel_catalog import LATTICE_STRUCTURES
from services.model_grid_builder import ModelGrid
from services.opencl_lattice_backend import OpenClLatticeBackend


class OpenClLatticeBackendTest(unittest.TestCase):
    """Protect OpenCL parity for every built-in lattice distance field."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.backend = OpenClLatticeBackend()
        if not cls.backend.warmup().is_success:
            raise unittest.SkipTest("OpenCL lattice backend is unavailable.")

    def test_opencl_catalog_matches_cpu_fields(self) -> None:
        grid = _grid()
        self.assertEqual(LATTICE_STRUCTURES, frozenset(LATTICE_FUNCTIONS))
        for name, equation in LATTICE_FUNCTIONS.items():
            with self.subTest(structure=name):
                result = self.backend.evaluate_field(grid, _values(name))
                expected = equation(grid.x_grid, grid.y_grid, grid.z_grid)
                self.assertTrue(result.is_success, result.error)
                np.testing.assert_allclose(
                    result.value, expected, rtol=5e-6, atol=5e-6,
                )

    def test_opencl_large_grid_uses_equivalent_gpu_interior(self) -> None:
        grid = _large_grid()
        interior = np.s_[3:-3, 3:-3, 3:-3]
        for name in ("BCC", "Diamond Truss"):
            result = self.backend.evaluate_field(grid, _values(name))
            expected = LATTICE_FUNCTIONS[name](
                grid.x_grid, grid.y_grid, grid.z_grid,
            )
            np.testing.assert_allclose(
                result.value[interior], expected[interior],
                rtol=5e-6, atol=5e-6,
            )


def _grid() -> ModelGrid:
    axis = np.linspace(0.0, np.pi * 2.0, 8, dtype=np.float32)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    boundary = np.full(x.shape, -1.0, dtype=np.float32)
    return ModelGrid(
        x, y, z, x, y, z, boundary <= 0.0, boundary,
        np.asarray(x.shape), 1.0, np.ones(3),
    )


def _large_grid() -> ModelGrid:
    axis = np.linspace(0.0, np.pi * 2.0, 64, dtype=np.float32)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    boundary = np.full(x.shape, -1.0, dtype=np.float32)
    return ModelGrid(
        x, y, z, x, y, z, boundary <= 0.0, boundary,
        np.asarray(x.shape), 1.0, np.ones(3),
    )


def _values(name: str) -> dict[str, object]:
    return {
        "tpms": name,
        "lattice_family": "lattice",
        "tpms_morphology": "Solid",
        "tpms_solid_phase": "Phase A",
    }


if __name__ == "__main__":
    unittest.main()
