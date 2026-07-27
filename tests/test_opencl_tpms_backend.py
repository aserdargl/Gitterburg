from __future__ import annotations

import unittest

import numpy as np

from core.libraries import TPMS_FUNCTIONS
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_OPENCL,
    COMPUTE_BACKEND_PREFERENCE_KEY,
    OPENCL_COMPUTE_BACKEND,
)
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_grid_builder import ModelGrid
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.opencl_tpms_backend import OpenClTpmsBackend
from services.persistent_streamed_field_store import (
    PERSISTENT_STREAMED_FIELD_STORE,
)
from services.tpms_morphology import (
    TPMS_MORPHOLOGY_KEY,
    TPMS_PHASE_A,
    TPMS_SOLID,
    TPMS_SOLID_PHASE_KEY,
)

_STREAMED_VALUES = {
    "length": 6.0,
    "width": 6.0,
    "height": 6.0,
    "mesh": 0.5,
    "boundary": "Cuboid",
    "radius": 0.0,
    "cell": 2.0,
    "density": 30.0,
    "tpms": "Gyroid",
    "lattice_family": "tpms",
}


class OpenClTpmsBackendTest(unittest.TestCase):
    """Protect OpenCL field parity on machines with an OpenCL GPU."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.backend = OpenClTpmsBackend()
        if not cls.backend.warmup().is_success:
            raise unittest.SkipTest("OpenCL GPU backend is unavailable.")

    def test_opencl_catalog_matches_cpu_equations(self) -> None:
        grid = _grid()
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

    def test_opencl_kernel_interior_matches_cpu_above_stabilization_limit(self) -> None:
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

    def test_opencl_signed_field_matches_cpu_morphology(self) -> None:
        grid = _grid()
        result = self.backend.evaluate_signed_field(
            grid, _values(), 0.2, None,
        )
        field, signed = result.value

        np.testing.assert_allclose(
            signed,
            np.maximum(field - 0.2, grid.boundary_field),
            atol=2e-6,
        )

    def test_partitioned_opencl_mesh_matches_cpu_topology(self) -> None:
        """OpenCL and CPU must produce the same watertight mesh semantics."""
        opencl = _streamed_model(COMPUTE_BACKEND_OPENCL)
        PERSISTENT_STREAMED_FIELD_STORE.clear()
        cpu = _streamed_model(COMPUTE_BACKEND_CPU)

        self.assertEqual(OPENCL_COMPUTE_BACKEND, opencl.profile["field_backend"])
        self.assertEqual(cpu.vertices.shape, opencl.vertices.shape)
        self.assertEqual(cpu.faces.shape, opencl.faces.shape)
        self.assertTrue(np.all(_edge_counts(opencl.faces) == 2))
        self.assertAlmostEqual(
            cpu.stats.surface_area,
            opencl.stats.surface_area,
            delta=cpu.stats.surface_area * 1e-5,
        )


def _grid() -> ModelGrid:
    axis = np.linspace(0.0, np.pi * 2.0, 9, dtype=np.float32)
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


def _values() -> dict[str, object]:
    return {
        "tpms": "Gyroid",
        TPMS_MORPHOLOGY_KEY: TPMS_SOLID,
        TPMS_SOLID_PHASE_KEY: TPMS_PHASE_A,
    }


def _streamed_model(backend: str):
    values = {
        **_STREAMED_VALUES,
        COMPUTE_BACKEND_PREFERENCE_KEY: backend,
    }
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(
        values, None, None, False,
    )
    PERSISTENT_STREAMED_FIELD_STORE.clear()
    return generate_model_streamed(
        "Normal", values, context, resolution, None, False,
        slab_target_voxels=400,
    )


def _edge_counts(faces: np.ndarray) -> np.ndarray:
    edges = np.concatenate(
        [faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]],
        axis=0,
    )
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    return counts


if __name__ == "__main__":
    unittest.main()
