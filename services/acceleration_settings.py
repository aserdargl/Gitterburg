from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AccelerationSettings:
    """Runtime switches for optional native acceleration backends."""

    rust_enabled: bool = True


_settings = AccelerationSettings()


def current_acceleration_settings() -> AccelerationSettings:
    """Return the current acceleration settings."""
    return _settings


def set_rust_acceleration_enabled(enabled: bool) -> None:
    """Enable or disable optional Rust acceleration."""
    global _settings
    _settings = AccelerationSettings(rust_enabled=bool(enabled))
