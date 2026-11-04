"""Threshold sampling runs blocks concurrently but must pool them exactly as the sequential loop did."""

import hashlib
from unittest.mock import patch

import services.model_slab_pipeline as pipeline
import services.streamed_threshold_sampling as sampling
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_shape_fields import _boundary_layer_padding


def _generate(threshold_workers):
    values = dict(length=6.0, width=6.0, height=6.0, mesh=0.1, boundary="Cuboid", radius=0.0,
                  cell=2.0, density=30.0, tpms="Gyroid", lattice_family="tpms")
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    seen = []
    original = pipeline.morphology_density_threshold

    def spy(*args, **kwargs):
        result = original(*args, **kwargs)
        seen.append(result)
        return result

    with (
        patch.object(sampling, "bounded_parallel_workers", return_value=threshold_workers),
        patch.object(pipeline, "morphology_density_threshold", side_effect=spy),
    ):
        model = pipeline.generate_model_streamed(
            "Normal", values, context, resolution, None, False, slab_target_voxels=20_000,
        )
    digest = hashlib.sha256()
    for chunk in model.mesh_chunks:
        digest.update(chunk.vertices.tobytes())
        digest.update(chunk.faces.tobytes())
    partitions = int(model.profile["generation_blocks"])
    model.mesh_chunks.close()
    return seen, digest.hexdigest(), partitions


def test_parallel_threshold_matches_sequential_bit_for_bit():
    sequential, sequential_mesh, partitions = _generate(1)
    parallel, parallel_mesh, _ = _generate(4)
    assert partitions > 4
    assert sequential and parallel == sequential
    assert parallel_mesh == sequential_mesh


def test_accelerator_backends_keep_sequential_sampling():
    assert sampling.threshold_sampling_workers([], None) == 1
    assert sampling.threshold_sampling_workers([object(), object()], object()) == 1
