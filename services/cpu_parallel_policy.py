from __future__ import annotations

from core.cpu_parallel_constants import (
    CPU_PARALLEL_MAX_MEMORY_WORKERS,
    CPU_PARALLEL_MIN_ITEMS_PER_WORKER,
)
from core.cpu_parallel_policy import cpu_parallel_workers as core_cpu_parallel_workers
from services.performance_runtime import current_performance_settings


def cpu_parallel_workers(
    item_count: int,
    items_per_worker: int = CPU_PARALLEL_MIN_ITEMS_PER_WORKER,
    maximum_workers: int = CPU_PARALLEL_MAX_MEMORY_WORKERS,
) -> int:
    """Return a bounded worker count for memory-intensive CPU array work."""
    hardware_workers = current_performance_settings().vtk_threads
    return core_cpu_parallel_workers(
        item_count,
        items_per_worker,
        maximum_workers,
        hardware_workers,
    )
