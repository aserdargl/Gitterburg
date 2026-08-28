"""Global phase-origin support for adjoining periodic regions."""

from __future__ import annotations

from collections.abc import Mapping
from math import tau


PHASE_ORIGIN_MM_KEY = "phase_origin_mm"
PHASE_CELL_EPSILON = 1e-12


def shifted_phase_coordinates(values: Mapping[str, object], coordinates: tuple):
    """Shift local phase arrays onto a shared global millimeter origin."""
    origin = values.get(PHASE_ORIGIN_MM_KEY)
    if origin is None:
        return coordinates
    offsets = _phase_offsets(values, origin)
    return tuple(coordinate + offset for coordinate, offset in zip(coordinates, offsets, strict=True))


def _phase_offsets(values: Mapping[str, object], origin) -> tuple[float, float, float]:
    cells = _cell_sizes(values)
    return tuple(tau * float(position) / cell for position, cell in zip(origin, cells, strict=True))


def _cell_sizes(values: Mapping[str, object]) -> tuple[float, float, float]:
    base = max(float(values.get("cell", 1.0)), PHASE_CELL_EPSILON)
    return tuple(max(float(values.get(key, base)), PHASE_CELL_EPSILON) for key in ("cell_x", "cell_y", "cell_z"))
