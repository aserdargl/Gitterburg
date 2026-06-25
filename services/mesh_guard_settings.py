from __future__ import annotations

from dataclasses import dataclass

from constants import DEFAULT_MESH_POINT_CAP_ENABLED, MESH_POINT_CAP


@dataclass(frozen=True)
class MeshGuardSettings:
    """Runtime switches guarding against memory-exhausting mesh requests."""

    point_cap_enabled: bool = DEFAULT_MESH_POINT_CAP_ENABLED
    point_cap: int = MESH_POINT_CAP


_settings = MeshGuardSettings()


def current_mesh_guard_settings() -> MeshGuardSettings:
    """Return the current mesh guard settings."""
    return _settings


def set_mesh_point_cap_enabled(enabled: bool) -> None:
    """Enable or disable the total grid-point safety cap."""
    global _settings
    _settings = MeshGuardSettings(point_cap_enabled=bool(enabled))


def mesh_point_cap() -> int | None:
    """Return the active total grid-point cap, or None when disabled."""
    return _settings.point_cap if _settings.point_cap_enabled else None
