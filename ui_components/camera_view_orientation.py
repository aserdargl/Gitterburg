"""Shared camera directions for the ISO and ORTHO presentation views."""

from collections.abc import Mapping, Sequence
from math import cos, radians, sin

from .render_camera_constants import (
    ISO_CAMERA_VIEW,
    ORTHO_CAMERA_VIEW,
    RENDER_PRESENTATION_CAMERA_VIEW,
)

ORTHO_AZIMUTH_DEGREES = -38.0
ORTHO_ELEVATION_DEGREES = 26.0
ISO_CAMERA_DIRECTION = (1.0, 1.0, 1.0)
CAMERA_BASIS_VIEW_NAMES = ("Side", "Front", "Top")
DEFAULT_CAMERA_UP = (0.0, 0.0, 1.0)
CameraVectors = Mapping[str, tuple[Sequence[float], Sequence[float]]]


def camera_direction(view_name: str) -> tuple[float, float, float]:
    """Return the preserved direction for a presentation camera view."""
    if view_name == ISO_CAMERA_VIEW:
        return ISO_CAMERA_DIRECTION
    if view_name in {ORTHO_CAMERA_VIEW, RENDER_PRESENTATION_CAMERA_VIEW}:
        return _ortho_camera_direction()
    return ISO_CAMERA_DIRECTION


def camera_vectors(
    view_name: str,
    custom_views: CameraVectors | None = None,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Return presentation direction and up vectors in the active view basis."""
    direction = camera_direction(view_name)
    if not custom_views or not all(name in custom_views for name in CAMERA_BASIS_VIEW_NAMES):
        return direction, DEFAULT_CAMERA_UP
    basis = tuple(custom_views[name][0] for name in CAMERA_BASIS_VIEW_NAMES)
    return _direction_in_basis(direction, basis), tuple(float(value) for value in basis[2])


def _direction_in_basis(
    direction: Sequence[float],
    basis: Sequence[Sequence[float]],
) -> tuple[float, float, float]:
    return tuple(
        sum(float(direction[index]) * float(basis[index][axis]) for index in range(3))
        for axis in range(3)
    )


def _ortho_camera_direction() -> tuple[float, float, float]:
    azimuth = radians(ORTHO_AZIMUTH_DEGREES)
    elevation = radians(ORTHO_ELEVATION_DEGREES)
    horizontal = cos(elevation)
    return horizontal * cos(azimuth), horizontal * sin(azimuth), sin(elevation)
