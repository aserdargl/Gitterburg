"""Warning state for optional core acceleration backends."""

from __future__ import annotations

_rust_warning: str | None = None


def set_rust_acceleration_warning(message: str) -> None:
    """Store the latest Rust acceleration warning."""
    global _rust_warning
    _rust_warning = str(message)


def pop_rust_acceleration_warning() -> str | None:
    """Return and clear the latest Rust acceleration warning."""
    global _rust_warning
    warning = _rust_warning
    _rust_warning = None
    return warning

