"""Runtime switch for the memory-bounded streamed generation path."""

from __future__ import annotations

from constants import DEFAULT_STREAMED_GENERATION_ENABLED

_enabled = bool(DEFAULT_STREAMED_GENERATION_ENABLED)


def streamed_generation_enabled() -> bool:
    """Return whether streamed (slab-by-slab) generation is enabled."""
    return _enabled


def set_streamed_generation_enabled(enabled: bool) -> None:
    """Enable or disable streamed generation for supported models."""
    global _enabled
    _enabled = bool(enabled)
