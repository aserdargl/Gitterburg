"""Junction coordinates derived from the actual periodic beam graphs."""

from functools import lru_cache
from itertools import combinations

import numpy as np

from constants import CUSTOM_STRUT_ITEM
from core import research_lattice_graphs as graphs
from services.beam_lattice_catalog import classic_beam_edges
from services.custom_strut_graph import load_custom_strut_edges
from services.node_sphere_constants import NODE_SPHERE_DECIMALS, NODE_SPHERE_TOLERANCE

RESEARCH_GRAPH_FACTORIES = {
    "BCC-Z": graphs.bcc_z_edges, "FCC-Z": graphs.fcc_z_edges,
    "Diamond Truss": graphs.diamond_edges, "Kelvin Cell": graphs.kelvin_edges,
    "Rhombic Dodecahedron": graphs.rhombic_dodecahedron_edges,
    "Tetrahedral Truss": graphs.tetrahedral_edges,
    "X-Braced Cubic": graphs.x_braced_cubic_edges,
    "Pyramidal Lattice": graphs.pyramidal_edges,
    "Kagome-type Lattice": graphs.kagome_type_edges,
}


def lattice_junction_nodes(name: str) -> tuple:
    """Return unique periodic endpoints and interior strut intersections."""
    if name == CUSTOM_STRUT_ITEM:
        return _graph_nodes(load_custom_strut_edges())
    factory = RESEARCH_GRAPH_FACTORIES.get(name)
    edges = factory() if factory else classic_beam_edges(name)
    return _graph_nodes(edges)


@lru_cache(maxsize=32)
def _graph_nodes(edges: tuple) -> tuple:
    points = [point for edge in edges for point in edge]
    for first, second in combinations(edges, 2):
        intersection = _intersection(np.asarray(first), np.asarray(second))
        if intersection is not None:
            points.append(intersection)
    return tuple(sorted({tuple(np.mod(np.round(point, NODE_SPHERE_DECIMALS), 1.0)) for point in points}))


def _intersection(first, second):
    directions = np.column_stack((first[1] - first[0], second[0] - second[1]))
    parameters, _, rank, _ = np.linalg.lstsq(directions, second[0] - first[0], rcond=None)
    if rank < 2 or np.any(parameters < 0) or np.any(parameters > 1):
        return None
    point = first[0] + parameters[0] * directions[:, 0]
    other = second[0] - parameters[1] * directions[:, 1]
    return point if np.linalg.norm(point - other) < NODE_SPHERE_TOLERANCE else None

