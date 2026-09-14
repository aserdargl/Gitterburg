"""Value object describing one editable solid primitive."""

from __future__ import annotations

from dataclasses import dataclass, replace
import math

from services.solid_primitive_constants import (
    SOLID_DEFAULT_HEIGHT_MM,
    SOLID_DEFAULT_LENGTH_MM,
    SOLID_DEFAULT_RADIUS_MM,
    SOLID_DEFAULT_WIDTH_MM,
    SOLID_KINDS,
    SOLID_SURFACES,
)


@dataclass(frozen=True)
class SolidPrimitiveSpec:
    """Describe one primitive centered on a selected origin plane."""

    identifier: str
    kind: str
    name: str
    surface: str
    length: float = SOLID_DEFAULT_LENGTH_MM
    width: float = SOLID_DEFAULT_WIDTH_MM
    height: float = SOLID_DEFAULT_HEIGHT_MM
    radius: float = SOLID_DEFAULT_RADIUS_MM
    support_origin: tuple[float, float, float] = (0.0, 0.0, 0.0)
    support_normal: tuple[float, float, float] = (0.0, 0.0, 1.0)
    support_x_axis: tuple[float, float, float] = (1.0, 0.0, 0.0)
    support_selected: bool = False

    def updated(self, **values) -> "SolidPrimitiveSpec":
        """Return a validated copy containing edited property values."""
        candidate = replace(self, **values)
        _validate(candidate)
        return candidate


def _validate(spec: SolidPrimitiveSpec) -> None:
    if spec.kind not in SOLID_KINDS:
        raise ValueError(f"Unsupported solid kind: {spec.kind}")
    if spec.surface not in SOLID_SURFACES:
        raise ValueError(f"Unsupported solid surface: {spec.surface}")
    if min(spec.length, spec.width, spec.height, spec.radius) <= 0.0:
        raise ValueError("Solid dimensions must be greater than zero.")
    if any(len(vector) != 3 for vector in (spec.support_origin, spec.support_normal, spec.support_x_axis)):
        raise ValueError("Solid support vectors must contain three coordinates.")
    _validate_support_frame(spec)


def _validate_support_frame(spec: SolidPrimitiveSpec) -> None:
    values = (*spec.support_origin, *spec.support_normal, *spec.support_x_axis)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Solid support coordinates must be finite.")
    normal, x_axis = spec.support_normal, spec.support_x_axis
    if _length_squared(normal) <= 1.0e-18 or _length_squared(x_axis) <= 1.0e-18:
        raise ValueError("Solid support directions cannot be zero.")
    cross = (
        normal[1] * x_axis[2] - normal[2] * x_axis[1],
        normal[2] * x_axis[0] - normal[0] * x_axis[2],
        normal[0] * x_axis[1] - normal[1] * x_axis[0],
    )
    if _length_squared(cross) <= 1.0e-18:
        raise ValueError("Solid support directions cannot be parallel.")


def _length_squared(values: tuple[float, float, float]) -> float:
    return sum(float(value) ** 2 for value in values)
