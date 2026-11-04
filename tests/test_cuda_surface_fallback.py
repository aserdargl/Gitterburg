from __future__ import annotations

from unittest.mock import patch

from services.compute_backend_constants import CPU_STREAMED_COMPUTE_BACKEND
from services.cuda_tpms_backend import CudaTpmsBackend
from services.field_backend_selection import FieldBackendSelection
from services.field_compute_composition import DEFAULT_FIELD_COMPUTE_SELECTOR
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_constants import RETAIN_MESH_CHUNKS_KEY
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.result import Result


def test_cuda_surface_failure_restarts_the_complete_batch_on_cpu() -> None:
    values = _values()
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    model = _generate_with_failed_cuda_surface(values, context, resolution)

    assert model.profile["field_backend"] == CPU_STREAMED_COMPUTE_BACKEND
    assert sum(len(chunk.faces) for chunk in model.mesh_chunks) > 0


def _generate_with_failed_cuda_surface(values, context, resolution):
    backend = CudaTpmsBackend()
    selection = FieldBackendSelection(backend, backend.label)
    with patch.object(
        DEFAULT_FIELD_COMPUTE_SELECTOR, "select", return_value=selection,
    ), patch.object(
        CudaTpmsBackend, "evaluate_surface",
        return_value=Result.fail("forced GPU mesh failure"),
    ):
        return generate_model_streamed(
            "Normal", values, context, resolution, None, False,
            slab_target_voxels=400,
        )


def _values() -> dict[str, object]:
    return {
        "length": 6.0,
        "width": 6.0,
        "height": 6.0,
        "mesh": 0.5,
        "boundary": "Cuboid",
        "cell": 2.0,
        "density": 30.0,
        "tpms": "Gyroid",
        "lattice_family": "tpms",
        "compute_backend": "cuda",
        RETAIN_MESH_CHUNKS_KEY: True,
    }
