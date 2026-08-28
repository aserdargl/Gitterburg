"""Serializable geometry source for one Region Studio recipe."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from services.region_geometry_constants import REGION_GEOMETRY_AXIS_BOX


@dataclass(frozen=True)
class RegionGeometrySpec:
    """Describe geometry generated without an external CAD file."""

    kind: str
    bounds_min: tuple[float, float, float]
    bounds_max: tuple[float, float, float]


def axis_box_geometry(bounds_min, bounds_max) -> RegionGeometrySpec:
    """Create an axis-aligned procedural box geometry specification."""
    return RegionGeometrySpec(REGION_GEOMETRY_AXIS_BOX, _float3(bounds_min), _float3(bounds_max))


def region_geometry_spec_from_dict(raw: Any) -> RegionGeometrySpec | None:
    """Restore a geometry specification from persisted project data."""
    if not isinstance(raw, dict) or not raw.get("kind"):
        return None
    return RegionGeometrySpec(str(raw["kind"]), _float3(raw["bounds_min"]), _float3(raw["bounds_max"]))


def _float3(values) -> tuple[float, float, float]:
    data = tuple(float(value) for value in values)
    if len(data) != 3:
        raise ValueError("Region geometry bounds require three coordinates.")
    return data

