"""Bounded concurrency preserves exact geometry, cancellation, and disk ownership."""

from contextlib import closing
from pathlib import Path
from threading import Barrier, Lock
from unittest.mock import patch

import numpy as np
import pytest

from services.bounded_parallel_policy import bounded_parallel_workers
from services.bounded_partition_results import bounded_partition_results
from services.disk_mesh_chunks import DiskMeshChunks
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.performance_runtime import settings_for_profile
from services.system_resources import SystemResources

GIB = 1024**3


@pytest.mark.parametrize("cpus,memory,target,expected", [
    # Large blocks: one worker per two logical CPUs, at most 16.
    (32, 64*GIB, 1_000_000, 16), (24, 64*GIB, 1_000_000, 12),
    (16, 64*GIB, 1_000_000, 8), (8, 64*GIB, 1_000_000, 4),
    (4, 64*GIB, 1_000_000, 2), (2, 64*GIB, 1_000_000, 1),
    (32, 64*GIB, 250_000, 6), (32, 8*GIB, 4_000_000, 2),
    (32, 3*GIB, 1_000_000, 1), (32, 64*GIB, 99, 1),
    (32, 64*GIB, 100_000_000, 1), (32, 0, 1_000_000, 1),
])
def test_cpu_and_live_memory_limits(cpus, memory, target, expected):
    resources = SystemResources(cpus, memory, memory)
    settings = settings_for_profile("Max", resources)
    with patch("services.bounded_parallel_policy.current_system_resources", return_value=resources), \
         patch("services.bounded_parallel_policy.current_performance_settings", return_value=settings):
        assert bounded_parallel_workers(20, target) == expected
        assert bounded_parallel_workers(1, target) == 1


@pytest.mark.parametrize("workers", [4, 6, 8])
def test_queue_is_lazy_bounded_and_actually_concurrent(workers):
    barrier = Barrier(workers)
    started = []
    lock = Lock()

    def generate(index):
        with lock:
            started.append(index)
        if index < workers:
            barrier.wait(timeout=10)
        return index * 2

    with closing(bounded_partition_results(range(100_000_000), generate, workers, None)) as results:
        assert next(results) == (0, 0)
        assert sorted(started) == list(range(workers))
        assert next(results) == (1, 2)
    assert len(started) <= workers + 1


def test_cancel_stops_submission():
    cancelled = [False]
    with closing(bounded_partition_results(range(100), lambda i: i, 2, lambda: cancelled[0])) as results:
        assert next(results) == (0, 0)
        cancelled[0] = True
        with pytest.raises(Exception, match="stopped by user"):
            next(results)


def _generate(features, workers, cancel=None, reporter=None, mode="Normal"):
    values = dict(length=6., width=6., height=6., mesh=.5, boundary="Cuboid",
                  radius=0., cell=2., density=30., tpms="Gyroid", lattice_family="tpms", **features)
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    with patch("services.bounded_mesh_accumulator.bounded_parallel_workers", return_value=workers):
        return generate_model_streamed(mode, values, context, resolution, cancel, False,
                                       slab_target_voxels=400, mesh_chunk_reporter=reporter)


@pytest.mark.parametrize("features", [
    {}, {"tpms_morphology": "Surface"},
    {"custom_enabled": True, "custom_equation": "sin(x)+sin(y)+sin(z)"},
    {"twist_enabled": True, "twist_components": {"z": 20.}},
    {"sandwich_enabled": True, "sandwich_thickness": .5},
    {"boundary_layers_enabled": True, "boundary_layer_thickness": .5},
    {"thickness_control_mode": "thickness", "field_thickness": .4},
])
@pytest.mark.parametrize("workers", [6, 8])
def test_parallel_blocks_match_serial_exactly(features, workers):
    serial = _generate(features, 1)
    progress = []
    parallel = _generate(features, workers, reporter=lambda event: progress.append(event.generation_index))
    try:
        assert serial.stats == parallel.stats
        assert len(serial.mesh_chunks) == len(parallel.mesh_chunks)
        for reference, result in zip(serial.mesh_chunks, parallel.mesh_chunks):
            np.testing.assert_array_equal(reference.vertices, result.vertices)
            np.testing.assert_array_equal(reference.faces, result.faces)
        from services.bounded_mesh_display import iter_display_mesh_parts
        for reference, result in zip(iter_display_mesh_parts(serial), iter_display_mesh_parts(parallel)):
            np.testing.assert_array_equal(reference.vertices, result.vertices)
            np.testing.assert_array_equal(reference.faces, result.faces)
        assert serial.display_mesh is parallel.display_mesh is None
        assert parallel.profile["generation_parallel_workers"] == workers
        assert progress == sorted(progress)
    finally:
        serial.mesh_chunks.close()
        parallel.mesh_chunks.close()


@pytest.mark.parametrize("failure", ["cancel", "callback", "worker"])
@pytest.mark.parametrize("workers", [6, 8])
def test_parallel_failure_drains_workers_and_removes_disk_blocks(failure, workers):
    stores = []
    original = DiskMeshChunks.__init__

    def capture(store):
        original(store)
        stores.append(store)

    def report(event):
        if failure == "callback":
            raise RuntimeError("callback failed")

    def cancel():
        return failure == "cancel" and bool(stores) and len(stores[0]) > 0

    from services import model_slab_pipeline as pipeline
    original_generate = pipeline._chunked_partition

    def generate(*args, **kwargs):
        if args[9].index == 2:
            raise RuntimeError("worker failed")
        return original_generate(*args, **kwargs)

    worker_patch = patch.object(pipeline, "_chunked_partition", generate) if failure == "worker" else patch.object(
        pipeline, "_chunked_partition", original_generate)
    with patch.object(DiskMeshChunks, "__init__", capture), worker_patch:
        with pytest.raises(Exception, match="stopped by user|callback failed|worker failed"):
            _generate({}, workers, cancel=cancel, reporter=report)
    assert stores
    assert not Path(stores[0]._directory.name).exists()


def test_gradient_disk_blocks_match_serial():
    features = dict(gradient_mode="density", gradient_coord_system="cartesian",
                    grad_x=True, grad_y=False, grad_z=False,
                    x_start=20., x_middle=55., x_end=80., x_profile="linear")
    serial = _generate(features, 1, mode="Gradient")
    parallel = _generate(features, 4, mode="Gradient")
    try:
        assert serial.stats == parallel.stats
        for reference, result in zip(serial.mesh_chunks, parallel.mesh_chunks):
            np.testing.assert_array_equal(reference.vertices, result.vertices)
            np.testing.assert_array_equal(reference.faces, result.faces)
    finally:
        serial.mesh_chunks.close()
        parallel.mesh_chunks.close()


def test_generate_model_selects_parallel_workers_automatically():
    from services.model_service import generate_model
    values = dict(length=6., width=6., height=6., mesh=.1, boundary="Cuboid",
                  radius=0., cell=2., density=30., tpms="Gyroid", lattice_family="tpms")
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY
    values[STREAMED_GENERATION_REQUESTED_KEY] = True
    with patch("services.performance_runtime.current_generation_target_voxels", return_value=100_000):
        model = generate_model("Normal", values)
    try:
        assert isinstance(model.mesh_chunks, DiskMeshChunks)
        expected = bounded_parallel_workers(model.profile["generation_blocks"], 100_000)
        assert model.profile["generation_parallel_workers"] == expected
        assert model.profile["resolution_applied_spacing_mm"] == .1
    finally:
        model.mesh_chunks.close()
