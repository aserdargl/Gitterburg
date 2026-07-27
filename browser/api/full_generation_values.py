from __future__ import annotations

from typing import Any

from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY


def with_full_generation(values: dict[str, Any]) -> dict[str, Any]:
    """Return values that request exact, memory-bounded full generation."""
    result = dict(values)
    result[STREAMED_GENERATION_REQUESTED_KEY] = True
    return result
