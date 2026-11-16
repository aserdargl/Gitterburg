"""Resolve the memory budget for streamed scalar-field reuse."""

from services.streamed_field_cache_constants import (
    STREAMED_FIELD_CACHE_MIN_BYTES,
    STREAMED_FIELD_CACHE_PHYSICAL_RAM_RATIO,
    STREAMED_FIELD_CACHE_RAM_CAP_BYTES,
)
from services.system_resources import current_system_resources
from services.performance_constants import MEMORY_RESERVE_BYTES


def streamed_field_cache_limit_bytes() -> int:
    """Return the RAM share for cached fields; the remainder spills to disk.

    Up to STREAMED_FIELD_CACHE_RAM_CAP_BYTES stays in RAM, but never more than
    STREAMED_FIELD_CACHE_PHYSICAL_RAM_RATIO of the machine's physical memory.
    """
    cap = STREAMED_FIELD_CACHE_RAM_CAP_BYTES
    try:
        resources = current_system_resources()
        total = int(resources.total_memory_bytes)
        available = max(0, int(resources.available_memory_bytes) - MEMORY_RESERVE_BYTES)
    except (OSError, AttributeError, ValueError):
        return STREAMED_FIELD_CACHE_MIN_BYTES
    if total > 0:
        cap = min(cap, int(total * STREAMED_FIELD_CACHE_PHYSICAL_RAM_RATIO))
        cap = min(cap, available // 2)
    else:
        return STREAMED_FIELD_CACHE_MIN_BYTES
    return max(0, cap)
