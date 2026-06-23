from __future__ import annotations

from constants import MESH_AUTO_TARGET_POINTS
from services.mesh_spacing import normalized_mesh_spacing


def auto_mesh_spacing(length: object, width: object, height: object) -> float:
    """Return a size-aware mesh spacing in millimeters."""
    volume = _positive_float(length) * _positive_float(width) * _positive_float(height)
    target = max(float(MESH_AUTO_TARGET_POINTS), 1.0)
    return normalized_mesh_spacing((volume / target) ** (1.0 / 3.0))


def _positive_float(value: object) -> float:
    try:
        return max(float(value), 0.001)
    except (TypeError, ValueError):
        return 1.0

