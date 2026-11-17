"""Runtime switch for the memory-bounded streamed generation path."""

from __future__ import annotations

from typing import Any

from constants import DEFAULT_STREAMED_GENERATION_ENABLED
from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY

_enabled = bool(DEFAULT_STREAMED_GENERATION_ENABLED)


def streamed_generation_enabled() -> bool:
    """Return whether streamed (slab-by-slab) generation is enabled."""
    return _enabled


def streamed_generation_requested(values: dict[str, Any]) -> bool:
    """Resolve the request's button snapshot, falling back to the live switch."""
    return bool(values.get(STREAMED_GENERATION_REQUESTED_KEY, _enabled))


def set_streamed_generation_enabled(enabled: bool) -> None:
    """Enable or disable streamed generation for supported models."""
    global _enabled
    _enabled = bool(enabled)
