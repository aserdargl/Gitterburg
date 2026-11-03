"""Resolve the memory budget for streamed scalar-field reuse."""

from services.performance_runtime import current_performance_settings
from services.streamed_field_cache_constants import (
    STREAMED_FIELD_CACHE_BUDGET_RATIO,
    STREAMED_FIELD_CACHE_MIN_BYTES,
    STREAMED_FIELD_CACHE_RAM_CAP_BYTES,
)


def streamed_field_cache_limit_bytes() -> int:
    """Return a bounded share of the active profile's memory allowance."""
    settings = current_performance_settings()
    proportional = int(settings.cache_byte_limit * STREAMED_FIELD_CACHE_BUDGET_RATIO)
    return min(STREAMED_FIELD_CACHE_RAM_CAP_BYTES, max(STREAMED_FIELD_CACHE_MIN_BYTES, proportional))

