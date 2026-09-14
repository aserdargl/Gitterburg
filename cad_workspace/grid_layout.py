"""Adaptive XY-grid layout calculations for the CAD viewport."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor, log10

from .constants import GRID_MIN_SPACING_MM, GRID_TARGET_PIXEL_SPACING, GRID_VIEW_PADDING_STEPS


@dataclass(frozen=True)
class GridLayout:
    """Contain visible grid coordinates and their world-space spacing."""

    x_coordinates: tuple[float, ...]
    y_coordinates: tuple[float, ...]
    spacing_mm: float


def build_grid_layout(bounds: tuple[float, float, float, float], viewport_width: int) -> GridLayout:
    """Build an adaptive grid that covers the visible XY-plane bounds."""
    x_min, x_max, y_min, y_max = bounds
    world_width = max(x_max - x_min, y_max - y_min)
    pixels = max(1, viewport_width)
    desired = max(GRID_MIN_SPACING_MM, world_width * GRID_TARGET_PIXEL_SPACING / pixels)
    spacing = _nice_spacing(desired)
    return GridLayout(_coordinates(x_min, x_max, spacing), _coordinates(y_min, y_max, spacing), spacing)


def _nice_spacing(desired: float) -> float:
    exponent = floor(log10(desired))
    magnitude = 10.0 ** exponent
    normalized = desired / magnitude
    factor = next(value for value in (1.0, 2.0, 5.0, 10.0) if value >= normalized)
    return factor * magnitude


def _coordinates(lower: float, upper: float, spacing: float) -> tuple[float, ...]:
    first = floor(lower / spacing) - GRID_VIEW_PADDING_STEPS
    last = ceil(upper / spacing) + GRID_VIEW_PADDING_STEPS
    return tuple(index * spacing for index in range(first, last + 1))

