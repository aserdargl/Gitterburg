from __future__ import annotations

from math import ceil
from os import cpu_count

from core.cpu_parallel_constants import (
    CPU_PARALLEL_MAX_MEMORY_WORKERS,
    CPU_PARALLEL_MIN_ITEMS_PER_WORKER,
)


def cpu_parallel_workers(
    item_count: int,
    items_per_worker: int = CPU_PARALLEL_MIN_ITEMS_PER_WORKER,
    maximum_workers: int = CPU_PARALLEL_MAX_MEMORY_WORKERS,
    hardware_workers: int | None = None,
) -> int:
    """Return a bounded worker count for memory-intensive CPU array work."""
    useful_workers = ceil(max(int(item_count), 1) / max(int(items_per_worker), 1))
    available_workers = hardware_workers or cpu_count() or 1
    return max(1, min(useful_workers, available_workers, maximum_workers))

