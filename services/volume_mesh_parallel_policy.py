"""Select a bounded process count for tetrahedral-volume generation."""

from __future__ import annotations

import numpy as np

from services.system_resources import SystemResources, current_system_resources
from services.volume_mesh_constants import (
    TETRAHEDRA_PER_VOXEL_UPPER_BOUND,
    VTK_CELL_OFFSET_COUNT,
    VTK_CELL_TYPE_BYTES,
    VTK_ID_BYTES,
    VTK_TETRA_POINT_COUNT,
)

VOLUME_MESH_MAX_WORKERS = 4
VOLUME_MESH_MIN_PARALLEL_VOXELS = 250_000
VOLUME_MESH_MIN_AVAILABLE_MEMORY_BYTES = 8 * 1024 ** 3
VOLUME_MESH_TASKS_PER_WORKER = 2
VOLUME_MESH_PARALLEL_MEMORY_MULTIPLIER = 3


def volume_mesh_worker_count(
    shape: tuple[int, ...],
    resources: SystemResources | None = None,
) -> int:
    """Return a memory-safe CPU process count for one signed field."""
    capacity = resources or current_system_resources()
    if _voxel_count(shape) < VOLUME_MESH_MIN_PARALLEL_VOXELS:
        return 1
    required_memory = max(
        VOLUME_MESH_MIN_AVAILABLE_MEMORY_BYTES,
        _estimated_parallel_bytes(shape),
    )
    if capacity.available_memory_bytes < required_memory:
        return 1
    return min(VOLUME_MESH_MAX_WORKERS, max(1, capacity.logical_cpu_count))


def volume_mesh_task_count(worker_count: int, cell_count: int) -> int:
    """Return enough slabs to expose progress without creating empty tasks."""
    target = max(1, worker_count) * VOLUME_MESH_TASKS_PER_WORKER
    return min(target, max(1, int(cell_count)))


def _voxel_count(shape: tuple[int, ...]) -> int:
    dimensions = np.maximum(np.asarray(shape, dtype=np.int64) - 1, 0)
    return int(np.prod(dimensions))


def _estimated_parallel_bytes(shape: tuple[int, ...]) -> int:
    cells = _voxel_count(shape) * TETRAHEDRA_PER_VOXEL_UPPER_BOUND
    ids_per_cell = VTK_TETRA_POINT_COUNT + VTK_CELL_OFFSET_COUNT
    cell_bytes = ids_per_cell * VTK_ID_BYTES + VTK_CELL_TYPE_BYTES
    return cells * cell_bytes * VOLUME_MESH_PARALLEL_MEMORY_MULTIPLIER
