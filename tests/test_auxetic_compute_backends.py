from __future__ import annotations

import unittest

import numpy as np

from core.auxetic_reentrant import reentrant_honeycomb_field
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_CUDA,
    COMPUTE_BACKEND_OPENCL,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)
from services.cuda_auxetic_backend import CudaAuxeticBackend
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_grid_builder import ModelGrid
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.opencl_auxetic_backend import OpenClAuxeticBackend
from services.persistent_streamed_field_store import (
    PERSISTENT_STREAMED_FIELD_STORE,
)


class AuxeticComputeBackendsTest(unittest.TestCase):
    """Protect auxetic field and mesh equivalence across GPU backends."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.backends = (CudaAuxeticBackend(), OpenClAuxeticBackend())
        if not all(backend.warmup().is_success for backend in cls.backends):
            raise unittest.SkipTest("CUDA and OpenCL auxetic backends are required.")

    def test_auxetic_fields_match_cpu_for_supported_angles(self) -> None:
        grid = _grid()
        for angle in (50.0, 60.0, 75.0):
            expected = reentrant_honeycomb_field(
                grid.x_grid, grid.y_grid, grid.z_grid, angle,
            )
            for backend in self.backends:
                with self.subTest(angle=angle, backend=backend.identifier):
                    result = backend.evaluate_field(grid, _values(angle))
                    self.assertTrue(result.is_success, result.error)
                    np.testing.assert_allclose(
                        result.value, expected, rtol=5e-6, atol=5e-6,
                    )

    def test_auxetic_mesh_signature_matches_cpu(self) -> None:
        cpu = _model(COMPUTE_BACKEND_CPU)
        for backend in (COMPUTE_BACKEND_CUDA, COMPUTE_BACKEND_OPENCL):
            model = _model(backend)
            self.assertEqual(cpu.vertices.shape, model.vertices.shape)
            self.assertEqual(cpu.faces.shape, model.faces.shape)
            np.testing.assert_array_equal(
                _edge_counts(cpu.faces), _edge_counts(model.faces),
            )

    def test_large_grid_uses_equivalent_gpu_interior(self) -> None:
        grid = _large_grid()
        interior = np.s_[3:-3, 3:-3, 3:-3]
        expected = reentrant_honeycomb_field(
            grid.x_grid, grid.y_grid, grid.z_grid, 60.0,
        )
        for backend in self.backends:
            result = backend.evaluate_field(grid, _values(60.0))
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


def _values(angle: float) -> dict[str, object]:
    return {
        "tpms": "Re-entrant Honeycomb", "lattice_family": "auxetic",
        "auxetic_angle": angle, "tpms_morphology": "Solid",
        "tpms_solid_phase": "Phase A",
    }


def _model(backend: str):
    values = {
        **_values(60.0), "length": 6.0, "width": 6.0, "height": 6.0,
        "mesh": 0.5, "boundary": "Cuboid", "radius": 0.0,
        "cell": 2.0, "density": 30.0,
        COMPUTE_BACKEND_PREFERENCE_KEY: backend,
    }
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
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
