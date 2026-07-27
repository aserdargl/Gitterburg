"""Runtime settings for optional core acceleration backends."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass

from constants import DEFAULT_RUST_ACCELERATION_ENABLED, RUST_ACCELERATION_MODULE_NAME


@dataclass(frozen=True)
class AccelerationSettings:
    """Runtime switches for optional native acceleration backends."""

    rust_enabled: bool = DEFAULT_RUST_ACCELERATION_ENABLED


def current_acceleration_settings() -> AccelerationSettings:
    """Return the current acceleration settings."""
    return _settings


def set_rust_acceleration_enabled(enabled: bool) -> None:
    """Enable or disable optional Rust acceleration."""
    global _settings
    _settings = AccelerationSettings(rust_enabled=_can_enable_rust_acceleration(enabled))


def _can_enable_rust_acceleration(enabled: bool) -> bool:
    return bool(enabled) and importlib.util.find_spec(RUST_ACCELERATION_MODULE_NAME) is not None


_settings = AccelerationSettings(
    rust_enabled=_can_enable_rust_acceleration(DEFAULT_RUST_ACCELERATION_ENABLED),
)

