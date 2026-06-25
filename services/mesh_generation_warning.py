from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from constants import (
    MESH_EXPENSIVE_RECOMMENDED_POINT_TARGET,
    MESH_EXPENSIVE_WARNING_POINT_THRESHOLD,
)
from services.advanced_porous_mode_constants import ADVANCED_POROUS_MODES
from services.mesh_spacing import normalized_mesh_spacing


@dataclass(frozen=True)
class MeshGenerationWarning:
    """Warning details for an expensive mesh generation request."""

    requested_spacing_mm: float
    recommended_spacing_mm: float
    requested_points: int
    recommended_points: int
    field_memory_gb: float


def mesh_generation_warning(values: dict[str, Any]) -> MeshGenerationWarning | None:
    """Return a warning when requested physical mesh spacing is expensive."""
    lengths = _lengths(values)
    spacing = normalized_mesh_spacing(values.get("mesh", 1.0))
    requested_counts = _axis_counts(lengths, spacing)
    requested_points = _point_count(requested_counts)
    if requested_points <= MESH_EXPENSIVE_WARNING_POINT_THRESHOLD:
        return None
    recommended_spacing = _recommended_spacing(lengths)
    return MeshGenerationWarning(
        spacing,
        recommended_spacing,
        requested_points,
        _point_count(_axis_counts(lengths, recommended_spacing)),
        _field_memory_gb(requested_points),
    )


def should_check_mesh_generation_warning(mode: str, preview: bool) -> bool:
    """Return whether a generation mode should run physical mesh cost checks."""
    return not preview and mode not in ADVANCED_POROUS_MODES


def _lengths(values: dict[str, Any]) -> tuple[float, float, float]:
    return (
        _positive_float(values.get("length")),
        _positive_float(values.get("width")),
        _positive_float(values.get("height")),
    )


def _axis_counts(lengths: tuple[float, float, float], spacing: float) -> tuple[int, int, int]:
    return tuple(max(int(round(length / max(spacing, 1e-9))), 8) for length in lengths)


def _point_count(counts: tuple[int, int, int]) -> int:
    return int(counts[0] * counts[1] * counts[2])


def _recommended_spacing(lengths: tuple[float, float, float]) -> float:
    volume = lengths[0] * lengths[1] * lengths[2]
    target = max(float(MESH_EXPENSIVE_RECOMMENDED_POINT_TARGET), 1.0)
    return normalized_mesh_spacing((volume / target) ** (1.0 / 3.0))


def _field_memory_gb(points: int) -> float:
    return float(points) * 4.0 / 1_000_000_000.0


def _positive_float(value: object) -> float:
    try:
        return max(float(value), 0.001)
    except (TypeError, ValueError):
        return 1.0
