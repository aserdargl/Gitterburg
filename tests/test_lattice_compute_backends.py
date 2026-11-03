from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from core.libraries import LATTICE_FUNCTIONS, _fallback_lattice_field
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    CPU_STREAMED_COMPUTE_BACKEND,
    COMPUTE_BACKEND_CUDA,
    COMPUTE_BACKEND_OPENCL,
    COMPUTE_BACKEND_PREFERENCE_KEY,
    RUST_STREAMED_COMPUTE_BACKEND,
)
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.persistent_streamed_field_store import (
    PERSISTENT_STREAMED_FIELD_STORE,
)


class LatticeComputeBackendsTest(unittest.TestCase):
    """Protect end-to-end lattice mesh equivalence across compute backends."""

    def setUp(self) -> None:
        unavailable = patch("core.libraries._RUST_FIELD_BACKEND._module_for_call", return_value=None)
        unavailable.start()
        self.addCleanup(unavailable.stop)
        # These small partitioned runs deliberately bypass GPU evaluation.
        from services.field_backend_selection import FieldBackendSelection
        selector = patch("services.model_slab_pipeline.DEFAULT_FIELD_COMPUTE_SELECTOR.select",
                         return_value=FieldBackendSelection(None, CPU_STREAMED_COMPUTE_BACKEND))
        selector.start()
        self.addCleanup(selector.stop)

    def test_bcc_gpu_unavailable_falls_back_to_cpu(self) -> None:
        cpu = _model(COMPUTE_BACKEND_CPU, "BCC")
        cuda = _model(COMPUTE_BACKEND_CUDA, "BCC")
        opencl = _model(COMPUTE_BACKEND_OPENCL, "BCC")
        for model in (cuda, opencl):
            self.assertEqual(cpu.vertices.shape, model.vertices.shape)
            self.assertEqual(cpu.faces.shape, model.faces.shape)
            np.testing.assert_array_equal(
                _edge_counts(cpu.faces), _edge_counts(model.faces),
            )
            self.assertAlmostEqual(
                cpu.stats.surface_area,
                model.stats.surface_area,
                delta=cpu.stats.surface_area * 1e-5,
            )

    def test_research_lattice_gpu_unavailable_falls_back_to_cpu(self) -> None:
        cpu = _model(COMPUTE_BACKEND_CPU, "Diamond Truss")
        cuda = _model(COMPUTE_BACKEND_CUDA, "Diamond Truss")
        opencl = _model(COMPUTE_BACKEND_OPENCL, "Diamond Truss")
        for model in (cuda, opencl):
            self.assertEqual(cpu.vertices.shape, model.vertices.shape)
            self.assertEqual(cpu.faces.shape, model.faces.shape)
            np.testing.assert_array_equal(
                _edge_counts(cpu.faces), _edge_counts(model.faces),
            )

    def test_every_catalog_lattice_uses_the_native_rust_field(self) -> None:
        """Every generated lattice must use and report the native Rust field."""
        module = SimpleNamespace(evaluate_lattice_field=_fallback_lattice_field)
        with patch("core.libraries._RUST_FIELD_BACKEND._module_for_call", return_value=module) as native:
            for structure in LATTICE_FUNCTIONS:
                with self.subTest(structure=structure):
                    model = _model(COMPUTE_BACKEND_CPU, structure, slab_target_voxels=100_000)
                    self.assertEqual(RUST_STREAMED_COMPUTE_BACKEND, model.profile["field_backend"])
                    self.assertGreater(len(model.faces), 0)
            self.assertGreater(native.call_count, 0)

    def test_every_catalog_lattice_falls_back_without_rust(self) -> None:
        for structure in LATTICE_FUNCTIONS:
            with self.subTest(structure=structure):
                model = _model(COMPUTE_BACKEND_CPU, structure)
                self.assertEqual(CPU_STREAMED_COMPUTE_BACKEND, model.profile["field_backend"])
                self.assertGreater(len(model.faces), 0)


def _model(backend: str, structure: str, slab_target_voxels: int = 400):
    values = {
        "length": 6.0, "width": 6.0, "height": 6.0,
        "mesh": 0.5, "boundary": "Cuboid", "radius": 0.0,
        "cell": 2.0, "density": 30.0, "tpms": structure,
        "lattice_family": "lattice", "tpms_morphology": "Solid",
        "tpms_solid_phase": "Phase A",
        COMPUTE_BACKEND_PREFERENCE_KEY: backend,
    }
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    PERSISTENT_STREAMED_FIELD_STORE.clear()
    model = generate_model_streamed(
        "Normal", values, context, resolution, None, False,
        slab_target_voxels=slab_target_voxels,
    )

    from services.model_mesh_parts import materialize_model_mesh
    materialize_model_mesh(model)
    return model


def _edge_counts(faces: np.ndarray) -> np.ndarray:
    edges = np.concatenate(
        [faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]],
        axis=0,
    )
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    return counts


if __name__ == "__main__":
    unittest.main()
