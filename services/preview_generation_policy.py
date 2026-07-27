from __future__ import annotations

from typing import Any

from services.generation_request_constants import GENERATION_PREVIEW_VALUE_KEY
from services.model_service_constants import (
    PREVIEW_MEMORY_OPTIMIZED_KEY,
    STREAMED_GENERATION_REQUESTED_KEY,
)


def with_memory_optimized_preview(values: dict[str, Any]) -> dict[str, Any]:
    """Return coarse-geometry values for the high-quality viewport Preview."""
    result = dict(values)
    result[PREVIEW_MEMORY_OPTIMIZED_KEY] = True
    result[STREAMED_GENERATION_REQUESTED_KEY] = True
    result[GENERATION_PREVIEW_VALUE_KEY] = True
    return result


def memory_optimized_preview_requested(values: dict[str, Any]) -> bool:
    """Return whether the request uses the reversible optimized Preview path."""
    return bool(values.get(PREVIEW_MEMORY_OPTIMIZED_KEY))
