"""Physical junction-shape union after strut thickness calibration."""

from math import sqrt, tau

import numpy as np

from services.lattice_node_catalog import lattice_junction_nodes
from services.node_sphere_constants import (
    NODE_JUNCTION_DEFAULT_SHAPE, NODE_JUNCTION_NONE, NODE_JUNCTION_OCTAHEDRON,
    NODE_JUNCTION_ROUNDED_CUBE, NODE_JUNCTION_SHAPE_KEY,
    NODE_ROUNDED_CUBE_RADIUS_RATIO, NODE_SPHERE_DIAMETER_KEY, NODE_SPHERE_HALF,
)
from services.phase_origin import shifted_phase_coordinates
from services.unit_cell_metric import transform_lattice_phase_coordinates, unit_cell_phase_scales


def node_junctions_enabled(values: dict) -> bool:
    """Return whether a solid lattice request includes junction geometry."""
    shape = values.get(NODE_JUNCTION_SHAPE_KEY, NODE_JUNCTION_DEFAULT_SHAPE)
    size = float(values.get(NODE_SPHERE_DIAMETER_KEY, 0.0))
    return values.get("lattice_family", values.get("family")) == "lattice" and shape != NODE_JUNCTION_NONE and size > 0.0


def node_spheres_enabled(values: dict) -> bool:
    """Preserve the legacy public predicate for existing callers."""
    return node_junctions_enabled(values)


def union_node_junctions(signed: np.ndarray, values: dict, coordinates: tuple) -> np.ndarray:
    """Union the selected millimeter junction shape into a strut field."""
    if not node_junctions_enabled(values):
        return signed
    phase = transform_lattice_phase_coordinates(values, *shifted_phase_coordinates(values, coordinates))
    periods = _physical_periods(values)
    junction = np.full(signed.shape, np.inf, dtype=np.float64)
    for node in lattice_junction_nodes(str(values["tpms"])):
        deltas = tuple(_wrapped_delta(axis / tau, center) * period for axis, center, period in zip(phase, node, periods))
        np.minimum(junction, _junction_field(deltas, values), out=junction)
    return np.minimum(signed, junction).astype(signed.dtype, copy=False)


def union_node_spheres(signed: np.ndarray, values: dict, coordinates: tuple) -> np.ndarray:
    """Preserve the legacy sphere-union API for existing integrations."""
    return union_node_junctions(signed, values, coordinates)


def _junction_field(deltas: tuple, values: dict) -> np.ndarray:
    size = float(values[NODE_SPHERE_DIAMETER_KEY])
    shape = values.get(NODE_JUNCTION_SHAPE_KEY, NODE_JUNCTION_DEFAULT_SHAPE)
    if shape == NODE_JUNCTION_ROUNDED_CUBE:
        return _rounded_cube_field(deltas, size)
    if shape == NODE_JUNCTION_OCTAHEDRON:
        return (sum(np.abs(delta) for delta in deltas) - size * NODE_SPHERE_HALF) / sqrt(3.0)
    return np.sqrt(sum(delta ** 2 for delta in deltas)) - size * NODE_SPHERE_HALF


def _rounded_cube_field(deltas: tuple, size: float) -> np.ndarray:
    radius = size * NODE_ROUNDED_CUBE_RADIUS_RATIO
    offsets = np.stack([np.abs(delta) - size * NODE_SPHERE_HALF + radius for delta in deltas], axis=-1)
    outside = np.linalg.norm(np.maximum(offsets, 0.0), axis=-1)
    inside = np.minimum(np.max(offsets, axis=-1), 0.0)
    return outside + inside - radius


def _physical_periods(values: dict) -> tuple:
    base = float(values.get("cell", 1.0))
    cells = tuple(float(values.get(key, base)) for key in ("cell_x", "cell_y", "cell_z"))
    return tuple(cell / scale for cell, scale in zip(cells, unit_cell_phase_scales(values)))


def _wrapped_delta(axis, center):
    return np.mod(axis - center + NODE_SPHERE_HALF, 1.0) - NODE_SPHERE_HALF
