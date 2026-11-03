"""Shared centered panel dimensions and generation bounds."""
from math import isfinite

import numpy as np

from services.sandwich_axis import sandwich_axis_index

AXES = ("x", "y", "z")
PANEL_DIMENSION_PREFIX = "sandwich_size_"


def panel_dimensions(lengths, values, axis, boundary="Cuboid", radius=0.0):
    """Resolve physical panel spans, preserving legacy footprints by default."""
    normal = sandwich_axis_index(axis)
    lateral = [index for index in range(3) if index != normal]
    default = list(map(float, lengths))
    if boundary in ("Cylindrical", "Spherical"):
        diameter = 2.0 * float(radius) if float(radius) > 0 else min(default[index] for index in lateral)
        for index in lateral:
            default[index] = diameter
    return tuple(default[index] if index == normal else float(values.get(PANEL_DIMENSION_PREFIX + name, default[index]))
                 for index, name in enumerate(AXES))


def panel_dimension_problem(lengths, values, axis):
    """Return an actionable error for invalid active panel dimensions."""
    normal = sandwich_axis_index(axis)
    for index, name in enumerate(AXES):
        value = float(values.get(PANEL_DIMENSION_PREFIX + name, lengths[index]))
        if index != normal and (not isfinite(value) or value <= 0):
            return "Sandwich panel dimensions must be finite and greater than 0."
    return None


def panel_footprint(coordinates, lengths, boundary, radius, axis, values):
    """Return a centered rectangular or elliptical panel footprint field."""
    normal = sandwich_axis_index(axis)
    lateral = [index for index in range(3) if index != normal]
    spans = panel_dimensions(lengths, values, axis, boundary, radius)
    distances = [np.abs(coordinates[index] - float(lengths[index]) * 0.5) for index in lateral]
    halves = [spans[index] * 0.5 for index in lateral]
    if boundary in ("Cylindrical", "Spherical"):
        return (np.hypot(distances[0] / halves[0], distances[1] / halves[1]) - 1.0) * min(halves)
    return np.maximum(distances[0] - halves[0], distances[1] - halves[1])


def panel_grid_padding(lengths, values, axis, boundary, radius):
    """Return lateral padding needed to contain panels wider than the sample."""
    spans = panel_dimensions(lengths, values, axis, boundary, radius)
    return tuple(max((span - float(length)) * 0.5, 0.0) for span, length in zip(spans, lengths))
