"""Canonical unit-cell edge graphs for classic strut lattices."""

from __future__ import annotations

from core.research_lattice_graphs import CORNERS, CUBE_EDGES

Node = tuple[float, float, float]
Edge = tuple[Node, Node]
SUPPORTED_BEAM_LATTICES = frozenset({"BCC", "FCC", "Octet Truss", "Cubic"})
CELL_CENTER: Node = (0.5, 0.5, 0.5)
FACE_CENTERS: tuple[Node, ...] = (
    (0.0, 0.5, 0.5), (1.0, 0.5, 0.5),
    (0.5, 0.0, 0.5), (0.5, 1.0, 0.5),
    (0.5, 0.5, 0.0), (0.5, 0.5, 1.0),
)


def classic_beam_edges(name: str) -> tuple[Edge, ...]:
    """Return the canonical edge graph for one supported classic lattice."""
    catalog = {"BCC": _bcc_edges, "FCC": _fcc_edges, "Cubic": _cubic_edges}
    if name == "Octet Truss":
        return _unique_edges((*_bcc_edges(), *_fcc_edges()))
    factory = catalog.get(name)
    return () if factory is None else factory()


def _bcc_edges() -> tuple[Edge, ...]:
    return tuple((CELL_CENTER, corner) for corner in CORNERS)


def _fcc_edges() -> tuple[Edge, ...]:
    return tuple(
        (center, corner) for center in FACE_CENTERS for corner in CORNERS
        if _shares_face(center, corner)
    )


def _cubic_edges() -> tuple[Edge, ...]:
    return tuple(CUBE_EDGES)


def _shares_face(center: Node, corner: Node) -> bool:
    return any(value in (0.0, 1.0) and corner[index] == value for index, value in enumerate(center))


def _unique_edges(edges: tuple[Edge, ...]) -> tuple[Edge, ...]:
    return tuple(sorted({_ordered_edge(edge) for edge in edges}))


def _ordered_edge(edge: Edge) -> Edge:
    start, end = edge
    return (start, end) if start <= end else (end, start)

