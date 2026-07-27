"""Shared adaptive-interior tetrahedral mesh policy."""

from __future__ import annotations

from math import sqrt

from services.result import Result

ADAPTIVE_TETRA_INTERIOR_KEY = "adaptive_tetra_interior"
DEFAULT_ADAPTIVE_TETRA_INTERIOR = True
TETRA_INTERIOR_SIZE_FACTOR = 3.0
REGULAR_TETRA_VOLUME_FACTOR = sqrt(2.0) / 12.0
RESOLUTION_APPLIED_SPACING_KEY = "resolution_applied_spacing_mm"
ADAPTIVE_TETRA_BACKEND = "TetGen constrained adaptive interior"
ADAPTIVE_TETRA_TARGET_SIZE_PROFILE_KEY = "volume_mesh_interior_size_mm"


def adaptive_tetra_interior_requested(values: dict) -> bool:
    """Return whether constrained coarse-interior tetrahedra are requested."""
    return bool(
        values.get(ADAPTIVE_TETRA_INTERIOR_KEY, DEFAULT_ADAPTIVE_TETRA_INTERIOR)
    )


def tetra_interior_target_size(model: object) -> Result[float]:
    """Return the approved three-times-surface-spacing interior target."""
    profile = getattr(model, "profile", {})
    spacing = float(profile.get(RESOLUTION_APPLIED_SPACING_KEY, 0.0) or 0.0)
    if spacing <= 0.0:
        return Result.fail("Applied surface mesh spacing is unavailable.")
    return Result.ok(spacing * TETRA_INTERIOR_SIZE_FACTOR)


def tetra_maximum_volume(target_size: float) -> float:
    """Convert a regular-tetra edge target into a maximum cell volume."""
    return REGULAR_TETRA_VOLUME_FACTOR * float(target_size) ** 3

