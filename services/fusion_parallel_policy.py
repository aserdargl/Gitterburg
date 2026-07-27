"""Hardware and memory policy for independent Fusion structures."""

from __future__ import annotations

from services.fusion_parallel_constants import (
    FUSION_PARALLEL_BYTES_PER_VOXEL,
    FUSION_PARALLEL_CPUS_PER_WORKER,
    FUSION_PARALLEL_MAX_VOXELS_PER_TASK,
    FUSION_PARALLEL_MAX_WORKERS,
    FUSION_PARALLEL_MEMORY_RATIO,
    FUSION_PARALLEL_MIN_VOXELS,
)
from services.system_resources import SystemResources, current_system_resources


def fusion_structure_workers(
    structure_count: int,
    voxel_count: int,
    resources: SystemResources | None = None,
) -> int:
    """Return a bounded worker count for independent Fusion structures."""
    hardware = resources or current_system_resources()
    if not _parallel_size_supported(structure_count, voxel_count):
        return 1
    cpu_limit = max(hardware.logical_cpu_count // FUSION_PARALLEL_CPUS_PER_WORKER, 1)
    memory_limit = _memory_worker_limit(voxel_count, hardware.available_memory_bytes)
    return max(1, min(structure_count, cpu_limit, memory_limit, FUSION_PARALLEL_MAX_WORKERS))


def _parallel_size_supported(structure_count: int, voxel_count: int) -> bool:
    return (
        structure_count > 1
        and FUSION_PARALLEL_MIN_VOXELS <= voxel_count
        <= FUSION_PARALLEL_MAX_VOXELS_PER_TASK
    )


def _memory_worker_limit(voxel_count: int, available_bytes: int) -> int:
    if available_bytes <= 0:
        return 1
    task_bytes = max(voxel_count * FUSION_PARALLEL_BYTES_PER_VOXEL, 1)
    budget = int(available_bytes * FUSION_PARALLEL_MEMORY_RATIO)
    return max(budget // task_bytes, 1)

