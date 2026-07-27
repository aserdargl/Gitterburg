"""Shared camera directions for the ISO and ORTHO presentation views."""

from math import cos, radians, sin

from .render_camera_constants import (
    ISO_CAMERA_VIEW,
    ORTHO_CAMERA_VIEW,
    RENDER_PRESENTATION_CAMERA_VIEW,
)

ORTHO_AZIMUTH_DEGREES = -38.0
ORTHO_ELEVATION_DEGREES = 26.0
ISO_CAMERA_DIRECTION = (1.0, 1.0, 1.0)


def camera_direction(view_name: str) -> tuple[float, float, float]:
    """Return the preserved direction for a presentation camera view."""
    if view_name == ISO_CAMERA_VIEW:
        return ISO_CAMERA_DIRECTION
    if view_name in {ORTHO_CAMERA_VIEW, RENDER_PRESENTATION_CAMERA_VIEW}:
        return _ortho_camera_direction()
    return ISO_CAMERA_DIRECTION


def _ortho_camera_direction() -> tuple[float, float, float]:
    azimuth = radians(ORTHO_AZIMUTH_DEGREES)
    elevation = radians(ORTHO_ELEVATION_DEGREES)
    horizontal = cos(elevation)
    return horizontal * cos(azimuth), horizontal * sin(azimuth), sin(elevation)

