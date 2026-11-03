"""Limit concurrent disk-backed mesh blocks by CPU and live memory capacity."""

from services.performance_constants import GENERATION_BYTES_PER_VOXEL_ESTIMATE, MEMORY_RESERVE_BYTES
from services.performance_runtime import current_performance_settings
from services.system_resources import current_system_resources

MAX_BLOCK_WORKERS = 8
SMALL_BLOCK_MAX_WORKERS = 6
LARGE_PARALLEL_BLOCK_POINTS = 1_000_000
CPUS_PER_BLOCK_WORKER = 4
BLOCK_MEMORY_RATIO = 0.35
MIN_PARALLEL_BLOCK_POINTS = 100_000
BLOCK_WORKERS_PROFILE_KEY = "generation_parallel_workers"


def bounded_parallel_workers(partition_count: int, block_point_target: int) -> int:
    """Return a conservative worker count without increasing block resolution."""
    if partition_count < 2 or block_point_target < MIN_PARALLEL_BLOCK_POINTS:
        return 1
    resources = current_system_resources()
    settings = current_performance_settings()
    cpu_limit = max(1, min(resources.logical_cpu_count, settings.vtk_threads) // CPUS_PER_BLOCK_WORKER)
    available = max(0, resources.available_memory_bytes - MEMORY_RESERVE_BYTES)
    budget = int(available * BLOCK_MEMORY_RATIO)
    block_bytes = max(1, block_point_target) * GENERATION_BYTES_PER_VOXEL_ESTIMATE
    memory_limit = max(1, budget // block_bytes)
    # Measured small blocks favor six workers; reserve eight for larger blocks.
    work_limit = MAX_BLOCK_WORKERS if block_point_target >= LARGE_PARALLEL_BLOCK_POINTS else SMALL_BLOCK_MAX_WORKERS
    return max(1, min(partition_count, cpu_limit, memory_limit, work_limit))
