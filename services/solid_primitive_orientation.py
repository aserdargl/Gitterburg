"""Central axis mapping for origin-centered solid primitives."""

from __future__ import annotations

import numpy as np

from services.solid_primitive_constants import SOLID_BOX, SOLID_SPHERE, SOLID_SURFACE_AXES, SOLID_SURFACE_SELECTED
from services.solid_primitive_spec import SolidPrimitiveSpec

_AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}


def solid_axis_lengths(spec: SolidPrimitiveSpec) -> tuple[float, float, float]:
    """Return the primitive spans in global X, Y, and Z order."""
    if spec.surface == SOLID_SURFACE_SELECTED:
        rotation = np.abs(solid_rotation(spec))
        return tuple(float(value) for value in rotation @ np.asarray(_local_lengths(spec)))
    local_lengths = _local_lengths(spec)
    global_lengths = [0.0, 0.0, 0.0]
    for axis, length in zip(SOLID_SURFACE_AXES[spec.surface], local_lengths):
        global_lengths[_AXIS_INDEX[axis]] = length
    return tuple(global_lengths)


def solid_normal(spec: SolidPrimitiveSpec) -> tuple[float, float, float]:
    """Return the selected plane's positive unit normal."""
    if spec.surface == SOLID_SURFACE_SELECTED:
        return _unit(spec.support_normal)
    normal = [0.0, 0.0, 0.0]
    normal[_AXIS_INDEX[SOLID_SURFACE_AXES[spec.surface][2]]] = 1.0
    return tuple(normal)


def centered_solid_bounds(spec: SolidPrimitiveSpec) -> tuple[float, ...]:
    """Return symmetric global bounds whose midpoint is the origin."""
    half = tuple(length * 0.5 for length in solid_axis_lengths(spec))
    return (-half[0], half[0], -half[1], half[1], -half[2], half[2])


def solid_rotation(spec: SolidPrimitiveSpec) -> np.ndarray:
    """Return local-to-world basis vectors as the columns of a rotation matrix."""
    normal = np.asarray(solid_normal(spec), dtype=float)
    x_axis = _plane_x_axis(spec) if spec.surface != SOLID_SURFACE_SELECTED else np.asarray(spec.support_x_axis)
    x_axis = x_axis - np.dot(x_axis, normal) * normal
    x_axis = x_axis / np.linalg.norm(x_axis)
    return np.column_stack((x_axis, np.cross(normal, x_axis), normal))


def solid_origin(spec: SolidPrimitiveSpec) -> tuple[float, float, float]:
    """Return the primitive center, placing selected-surface solids above their support."""
    if spec.surface != SOLID_SURFACE_SELECTED:
        return (0.0, 0.0, 0.0)
    normal = np.asarray(solid_normal(spec), dtype=float)
    center = np.asarray(spec.support_origin, dtype=float) + normal * _support_offset(spec)
    return tuple(float(value) for value in center)


def _support_offset(spec: SolidPrimitiveSpec) -> float:
    if spec.kind == SOLID_SPHERE:
        return float(spec.radius)
    return float(spec.height) * 0.5


def _plane_x_axis(spec: SolidPrimitiveSpec) -> np.ndarray:
    axis = SOLID_SURFACE_AXES[spec.surface][0]
    values = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
    return np.asarray(values[axis], dtype=float)


def _unit(values) -> tuple[float, float, float]:
    vector = np.asarray(values, dtype=float)
    vector /= np.linalg.norm(vector)
    return tuple(float(value) for value in vector)


def _local_lengths(spec: SolidPrimitiveSpec) -> tuple[float, float, float]:
    if spec.kind == SOLID_BOX:
        return spec.length, spec.width, spec.height
    diameter = spec.radius * 2.0
    return diameter, diameter, diameter if spec.kind == SOLID_SPHERE else spec.height
