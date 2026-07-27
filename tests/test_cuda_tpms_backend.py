from __future__ import annotations

import unittest

import numpy as np

from core.libraries import TPMS_FUNCTIONS
from services.cuda_tpms_backend import CudaTpmsBackend
from services.gradient_density_field import CartesianGradientParameters
from services.model_grid_builder import ModelGrid
from services.surface_compute_request import SurfaceComputeRequest
from services.tpms_morphology import (
    TPMS_MORPHOLOGY_KEY,
    TPMS_PHASE_A,
    TPMS_SOLID,
    TPMS_SOLID_PHASE_KEY,
)
from services.tpms_kernel_catalog import TPMS_STRUCTURES


class CudaTpmsBackendTest(unittest.TestCase):
    """Protect CUDA field parity and explicit CPU fallback boundaries."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.backend = CudaTpmsBackend()
        if not cls.backend.warmup().is_success:
            raise unittest.SkipTest("CUDA backend is unavailable.")

    def test_cuda_catalog_matches_cpu_equations(self) -> None:
        grid = _grid()
        self.assertEqual(TPMS_STRUCTURES, frozenset(TPMS_FUNCTIONS))
        for name, equation in TPMS_FUNCTIONS.items():
            with self.subTest(structure=name):
                values = {**_values(), "tpms": name}
                result = self.backend.evaluate_field(grid, values)
                self.assertTrue(result.is_success)
                np.testing.assert_allclose(
                    result.value,
                    equation(grid.x_grid, grid.y_grid, grid.z_grid),
                    rtol=3e-6,
                    atol=3e-6,
                )

    def test_cuda_kernel_interior_matches_cpu_above_stabilization_limit(self) -> None:
        grid = _large_grid()
        interior = np.s_[3:-3, 3:-3, 3:-3]
        for name, equation in TPMS_FUNCTIONS.items():
            with self.subTest(structure=name):
                result = self.backend.evaluate_field(
                    grid, {**_values(), "tpms": name},
                )
                expected = equation(
                    grid.x_grid, grid.y_grid, grid.z_grid,
                )
                np.testing.assert_allclose(
                    result.value[interior], expected[interior],
                    rtol=3e-6, atol=3e-6,
                )

    def test_cuda_signed_solid_matches_cpu_morphology(self) -> None:
        grid = _grid()
        result = self.backend.evaluate_signed_field(grid, _values(), 0.2, None)
        field, signed = result.value

        np.testing.assert_allclose(signed, np.maximum(field - 0.2, grid.boundary_field), atol=2e-6)

    def test_cuda_extracts_surface_without_host_volume_arrays(self) -> None:
        grid = _grid()
        indices = tuple(np.arange(0, size, 2) for size in grid.x_grid.shape)
        request = SurfaceComputeRequest(
            grid, _values(), 0.2, None, (True,) * 6,
            (slice(None),) * 3, indices,
        )
        result = self.backend.evaluate_surface(request)

        self.assertTrue(result.is_success, result.error)
        self.assertGreater(len(result.value.faces), 0)
        self.assertEqual(result.value.field_sample.shape, (5, 5, 5))
        self.assertFalse(hasattr(result.value, "signed"))
        self.assertTrue(np.isfinite(result.value.vertices).all())

    def test_unsupported_mode_keeps_cpu_fallback(self) -> None:
        self.assertTrue(self.backend.supports("Normal", _values(), "tpms"))
        self.assertTrue(self.backend.supports("Gradient", _values(), "tpms"))
        self.assertFalse(self.backend.supports("Hybrid", _values(), "tpms"))
        neovius = {**_values(), "tpms": "Neovius"}
        self.assertTrue(self.backend.supports("Normal", neovius, "tpms"))
        self.assertFalse(self.backend.supports("Gradient", neovius, "tpms"))
        self.assertFalse(
            self.backend.supports(
                "Normal", {**_values(), "tpms": "Unknown"}, "tpms",
            )
        )

    def test_cuda_cartesian_gradient_matches_cpu_reference(self) -> None:
        """The fused Gradient CUDA kernel must preserve signed-field values."""
        grid = _grid()
        parameters = _gradient_parameters()
        result = self.backend.evaluate_cartesian_gradient_signed_field(
            grid, _values(), parameters,
        )
        field, signed = result.value
        threshold = parameters.normalized_axes[0][:, None, None] * 0.2 + 0.1
        expected = np.maximum(field - threshold, grid.boundary_field)
        np.testing.assert_allclose(signed, expected, atol=3e-6)


def _grid() -> ModelGrid:
    axis = np.linspace(0.0, np.pi * 2.0, 9, dtype=np.float32)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    boundary = np.full(x.shape, -1.0, dtype=np.float32)
    return ModelGrid(x, y, z, x, y, z, boundary <= 0.0, boundary, np.asarray(x.shape), 1.0, np.ones(3))


def _large_grid() -> ModelGrid:
    axis = np.linspace(0.0, np.pi * 2.0, 64, dtype=np.float32)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    boundary = np.full(x.shape, -1.0, dtype=np.float32)
    return ModelGrid(
        x, y, z, x, y, z, boundary <= 0.0, boundary,
        np.asarray(x.shape), 1.0, np.ones(3),
    )


def _values() -> dict[str, object]:
    return {
        "tpms": "Gyroid",
        TPMS_MORPHOLOGY_KEY: TPMS_SOLID,
        TPMS_SOLID_PHASE_KEY: TPMS_PHASE_A,
    }


def _gradient_parameters() -> CartesianGradientParameters:
    axis = np.linspace(0.0, 1.0, 9, dtype=np.float32)
    zeros = np.zeros(9, dtype=np.float32)
    return CartesianGradientParameters(
        (axis, zeros, zeros),
        np.array([0.1, 0.0, 0.0], dtype=np.float32),
        np.array([0.3, 0.0, 0.0], dtype=np.float32),
        np.array([True, False, False], dtype=bool),
    )


if __name__ == "__main__":
    unittest.main()
