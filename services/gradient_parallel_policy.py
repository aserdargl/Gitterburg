"""Hardware-aware partition and worker policy for exact Gradient meshing."""

from __future__ import annotations

from contextlib import contextmanager
from math import ceil
from typing import Iterator

from services.generation_phase_profiler import GenerationPhaseProfiler
from services.gradient_performance_constants import (
    GRADIENT_PARALLEL_CPUS_PER_WORKER,
    GRADIENT_PARALLEL_MAX_WORKERS,
    GRADIENT_PARALLEL_MIN_VOXELS,
    GRADIENT_PARALLEL_WORKERS_PROFILE_KEY,
)
from services.performance_runtime import current_performance_settings


def gradient_parallel_workers(mode: str, partition_count: int) -> int:
    """Return a bounded worker count for independent Gradient partitions."""
    if mode != "Gradient" or partition_count < 2:
        return 1
    cpu_count = current_performance_settings().vtk_threads
    hardware_limit = max(cpu_count // GRADIENT_PARALLEL_CPUS_PER_WORKER, 1)
    return max(1, min(partition_count, hardware_limit, GRADIENT_PARALLEL_MAX_WORKERS))


def gradient_partition_target(
    mode: str,
    requested_target: int,
    total_voxels: int,
    is_preview: bool,
) -> int:
    """Return a smaller exact brick target when parallel Gradient work is useful."""
    workers = gradient_parallel_workers(mode, GRADIENT_PARALLEL_MAX_WORKERS)
    if is_preview or total_voxels < GRADIENT_PARALLEL_MIN_VOXELS:
        return int(requested_target)
    return min(int(requested_target), max(ceil(total_voxels / workers), 8))


def record_parallel_workers(
    profiler: GenerationPhaseProfiler | None,
    worker_count: int,
) -> None:
    """Record the worker count in the generation profile."""
    if profiler is not None:
        profiler.set(GRADIENT_PARALLEL_WORKERS_PROFILE_KEY, worker_count)


@contextmanager
def gradient_parallel_runtime(worker_count: int) -> Iterator[None]:
    """Divide VTK's native threads among concurrent partition workers."""
    if worker_count <= 1:
        yield
        return
    vtk, original = _configure_vtk_workers(worker_count)
    try:
        yield
    finally:
        _restore_vtk_workers(vtk, original)


def _configure_vtk_workers(worker_count: int):
    import vtk

    original = int(vtk.vtkMultiThreader.GetGlobalDefaultNumberOfThreads())
    threads = max(
        current_performance_settings().vtk_threads // worker_count,
        1,
    )
    vtk.vtkMultiThreader.SetGlobalDefaultNumberOfThreads(threads)
    vtk.vtkSMPTools.Initialize(threads)
    return vtk, original


def _restore_vtk_workers(vtk, thread_count: int) -> None:
    vtk.vtkMultiThreader.SetGlobalDefaultNumberOfThreads(thread_count)
    vtk.vtkSMPTools.Initialize(thread_count)
