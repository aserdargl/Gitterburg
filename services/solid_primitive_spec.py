"""Value object describing one editable solid primitive."""

from __future__ import annotations

from dataclasses import dataclass, replace

from services.solid_primitive_constants import (
    SOLID_DEFAULT_HEIGHT_MM,
    SOLID_DEFAULT_LENGTH_MM,
    SOLID_DEFAULT_RADIUS_MM,
    SOLID_DEFAULT_WIDTH_MM,
    SOLID_KINDS,
    SOLID_Z_MODES,
    SOLID_Z_POSITIVE,
)


@dataclass(frozen=True)
class SolidPrimitiveSpec:
    """Describe the geometry and Z placement of one primitive."""

    identifier: str
    kind: str
    name: str
    length: float = SOLID_DEFAULT_LENGTH_MM
    width: float = SOLID_DEFAULT_WIDTH_MM
    height: float = SOLID_DEFAULT_HEIGHT_MM
    radius: float = SOLID_DEFAULT_RADIUS_MM
    z_mode: str = SOLID_Z_POSITIVE

    def updated(self, **values) -> "SolidPrimitiveSpec":
        """Return a validated copy containing edited property values."""
        candidate = replace(self, **values)
        _validate(candidate)
        return candidate


def _validate(spec: SolidPrimitiveSpec) -> None:
    if spec.kind not in SOLID_KINDS:
        raise ValueError(f"Unsupported solid kind: {spec.kind}")
    if spec.z_mode not in SOLID_Z_MODES:
        raise ValueError(f"Unsupported Z placement: {spec.z_mode}")
    if min(spec.length, spec.width, spec.height, spec.radius) <= 0.0:
        raise ValueError("Solid dimensions must be greater than zero.")

