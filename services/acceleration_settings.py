from __future__ import annotations

import importlib.util
from dataclasses import dataclass

from constants import (
    DEFAULT_GPU_ACCELERATION_ENABLED,
    DEFAULT_RUST_ACCELERATION_ENABLED,
    GPU_ACCELERATION_MODULE_NAME,
    RUST_ACCELERATION_MODULE_NAME,
)


@dataclass(frozen=True)
class AccelerationSettings:
    """Runtime switches for optional native acceleration backends."""

    rust_enabled: bool = DEFAULT_RUST_ACCELERATION_ENABLED
    gpu_enabled: bool = DEFAULT_GPU_ACCELERATION_ENABLED


def current_acceleration_settings() -> AccelerationSettings:
    """Return the current acceleration settings."""
    return _settings


def set_rust_acceleration_enabled(enabled: bool) -> None:
    """Enable or disable optional Rust acceleration."""
    global _settings
    _settings = AccelerationSettings(
        rust_enabled=_can_enable_rust_acceleration(enabled),
        gpu_enabled=_settings.gpu_enabled,
    )


def set_gpu_acceleration_enabled(enabled: bool) -> None:
    """Enable or disable optional CuPy/CUDA field acceleration."""
    global _settings
    _settings = AccelerationSettings(
        rust_enabled=_settings.rust_enabled,
        gpu_enabled=_can_enable_gpu_acceleration(enabled),
    )


def gpu_acceleration_available() -> bool:
    """Return whether CuPy can see at least one CUDA device."""
    if importlib.util.find_spec(GPU_ACCELERATION_MODULE_NAME) is None:
        return False
    return _cupy_device_count() > 0


def _can_enable_rust_acceleration(enabled: bool) -> bool:
    return bool(enabled) and importlib.util.find_spec(RUST_ACCELERATION_MODULE_NAME) is not None


def _can_enable_gpu_acceleration(enabled: bool) -> bool:
    return bool(enabled) and gpu_acceleration_available()


def _cupy_device_count() -> int:
    try:
        cupy = __import__(GPU_ACCELERATION_MODULE_NAME)
        return int(cupy.cuda.runtime.getDeviceCount())
    except Exception:
        return 0


# Resolve the defaults against what is actually installed so an absent native
# module degrades to disabled at import time. The GPU check short-circuits on a
# ``False`` default and never imports CuPy.
_settings = AccelerationSettings(
    rust_enabled=_can_enable_rust_acceleration(DEFAULT_RUST_ACCELERATION_ENABLED),
    gpu_enabled=_can_enable_gpu_acceleration(DEFAULT_GPU_ACCELERATION_ENABLED),
)
