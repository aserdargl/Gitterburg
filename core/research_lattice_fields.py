from __future__ import annotations

from collections.abc import Callable
import numpy as np

from core.research_lattice_graphs import (
    Edge,
    bcc_z_edges,
    diamond_edges,
    fcc_z_edges,
    kagome_type_edges,
    kelvin_edges,
    pyramidal_edges,
    rhombic_dodecahedron_edges,
    tetrahedral_edges,
    x_braced_cubic_edges,
)
from services.custom_strut_graph import load_custom_strut_edges

_PERIOD = 2.0 * np.pi


def periodic_graph_distance(
    x: np.ndarray,
    y: np.ndarray,
    z: np.ndarray,
    edges: tuple[Edge, ...],
) -> np.ndarray:
    """Return distance to the nearest periodically repeated graph segment."""
    points = tuple(np.mod(axis, _PERIOD) / _PERIOD for axis in (x, y, z))
    minimum = np.full(np.broadcast_shapes(x.shape, y.shape, z.shape), np.inf)
    for start, end in edges:
        minimum = np.minimum(minimum, _periodic_edge_distance(points, start, end))
    return np.sqrt(minimum) * _PERIOD


def _periodic_edge_distance(points, start, end) -> np.ndarray:
    midpoint = tuple((start[i] + end[i]) * 0.5 for i in range(3))
    shift = tuple(np.round(points[i] - midpoint[i]) for i in range(3))
    shifted_start = tuple(start[i] + shift[i] for i in range(3))
    shifted_end = tuple(end[i] + shift[i] for i in range(3))
    return _segment_distance_squared(points, shifted_start, shifted_end)


def _segment_distance_squared(points, start, end) -> np.ndarray:
    direction = tuple(np.asarray(end[i]) - np.asarray(start[i]) for i in range(3))
    length_squared = sum(value * value for value in direction)
    projection = sum((points[i] - start[i]) * direction[i] for i in range(3))
    parameter = np.clip(projection / length_squared, 0.0, 1.0)
    return sum((points[i] - start[i] - parameter * direction[i]) ** 2 for i in range(3))


def _field(edges_factory: Callable[[], tuple[Edge, ...]]):
    def evaluate(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
        return periodic_graph_distance(x, y, z, edges_factory())
    return evaluate


RESEARCH_LATTICE_FUNCTIONS = {
    "BCC-Z": _field(bcc_z_edges),
    "FCC-Z": _field(fcc_z_edges),
    "Diamond Truss": _field(diamond_edges),
    "Kelvin Cell": _field(kelvin_edges),
    "Rhombic Dodecahedron": _field(rhombic_dodecahedron_edges),
    "Tetrahedral Truss": _field(tetrahedral_edges),
    "X-Braced Cubic": _field(x_braced_cubic_edges),
    "Pyramidal Lattice": _field(pyramidal_edges),
    "Kagome-type Lattice": _field(kagome_type_edges),
    "Custom Strut Designer": _field(load_custom_strut_edges),
}
