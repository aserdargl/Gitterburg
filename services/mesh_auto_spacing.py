from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import ceil, prod
from typing import Any

from constants import MESH_AUTO_TARGET_POINTS
from services.mesh_spacing import normalized_mesh_spacing
from services.mesh_auto_spacing_constants import (
    AUTO_MESH_CELL_KEYS,
    AUTO_MESH_DEFAULT_QUALITY,
    AUTO_MESH_QUALITY_KEY,
    AUTO_MESH_QUALITY_SPACING_FACTORS,
    AUTO_MESH_CELL_SAMPLE_COUNT,
    AUTO_MESH_THICKNESS_KEYS,
    AUTO_MESH_THICKNESS_SAMPLE_COUNT,
)


@dataclass(frozen=True)
class AutoMeshResolution:
    """Resolved spacing and workload for one Auto Mesh request."""

    spacing_mm: float
    estimated_points: int
    feature_limited: bool


def auto_mesh_spacing(
    length: object,
    width: object,
    height: object,
    feature_size: object | None = None,
) -> float:
    """Return a size-aware mesh spacing in millimeters."""
    values = {"length": length, "width": width, "height": height}
    if feature_size is not None:
        values["cell"] = feature_size
    return auto_mesh_resolution(values).spacing_mm


def auto_mesh_resolution(
    values: Mapping[str, Any],
    dimensions: Sequence[object] | None = None,
    quality: str | None = None,
) -> AutoMeshResolution:
    """Resolve topology-aware spacing and its estimated grid workload."""
    lengths = _dimensions(values, dimensions)
    volume_spacing = _volume_spacing(lengths)
    feature_spacing = _feature_spacing(values)
    spacing = min(volume_spacing, feature_spacing or volume_spacing)
    selected = quality or values.get(AUTO_MESH_QUALITY_KEY, AUTO_MESH_DEFAULT_QUALITY)
    factor = AUTO_MESH_QUALITY_SPACING_FACTORS.get(selected, 1.0)
    normalized = normalized_mesh_spacing(spacing * factor)
    return AutoMeshResolution(
        normalized,
        _estimated_points(lengths, normalized),
        feature_spacing is not None and feature_spacing < volume_spacing,
    )


def _dimensions(
    values: Mapping[str, Any],
    dimensions: Sequence[object] | None,
) -> tuple[float, float, float]:
    source = dimensions if dimensions is not None else (
        values.get("length", 1.0),
        values.get("width", 1.0),
        values.get("height", 1.0),
    )
    return tuple(_positive_float(value) for value in source[:3])


def _volume_spacing(lengths: tuple[float, float, float]) -> float:
    volume = prod(lengths)
    target = max(float(MESH_AUTO_TARGET_POINTS), 1.0)
    return (volume / target) ** (1.0 / 3.0)


def _feature_spacing(values: Mapping[str, Any]) -> float | None:
    cell_sizes = _feature_values(values, AUTO_MESH_CELL_KEYS)
    thicknesses = _feature_values(values, AUTO_MESH_THICKNESS_KEYS)
    candidates = []
    if cell_sizes:
        candidates.append(min(cell_sizes) / AUTO_MESH_CELL_SAMPLE_COUNT)
    if thicknesses:
        candidates.append(min(thicknesses) / AUTO_MESH_THICKNESS_SAMPLE_COUNT)
    return min(candidates) if candidates else None


def _feature_values(values: Any, keys: frozenset[str]) -> list[float]:
    if isinstance(values, Mapping):
        own = [_positive_feature(value) for key, value in values.items() if key in keys]
        nested = [_feature_values(value, keys) for value in values.values()]
        return [value for value in own if value is not None] + _flatten(nested)
    if isinstance(values, (list, tuple)):
        return _flatten([_feature_values(value, keys) for value in values])
    return []


def _flatten(groups: list[list[float]]) -> list[float]:
    return [value for group in groups for value in group]


def _positive_feature(value: object) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0.0 else None


def _estimated_points(
    lengths: tuple[float, float, float],
    spacing: float,
) -> int:
    return prod(max(int(ceil(length / spacing)) + 1, 2) for length in lengths)


def _positive_float(value: object) -> float:
    try:
        return max(float(value), 0.001)
    except (TypeError, ValueError):
        return 1.0
