from __future__ import annotations

from itertools import permutations, product

Node = tuple[float, float, float]
Edge = tuple[Node, Node]

CORNERS: tuple[Node, ...] = tuple(product((0.0, 1.0), repeat=3))
CUBE_EDGES: tuple[Edge, ...] = tuple(
    (start, end)
    for index, start in enumerate(CORNERS)
    for end in CORNERS[index + 1:]
    if sum(a != b for a, b in zip(start, end)) == 1
)


def bcc_z_edges() -> tuple[Edge, ...]:
    """Return center-to-corner BCC struts with vertical reinforcement."""
    center = (0.5, 0.5, 0.5)
    vertical = tuple(edge for edge in CUBE_EDGES if edge[0][:2] == edge[1][:2])
    return tuple((center, corner) for corner in CORNERS) + vertical


def fcc_z_edges() -> tuple[Edge, ...]:
    """Return face-center FCC struts with vertical reinforcement."""
    faces = _face_centers()
    face_edges = tuple(
        (center, corner)
        for center in faces
        for corner in CORNERS
        if _shared_face(center, corner)
    )
    vertical = tuple(edge for edge in CUBE_EDGES if edge[0][:2] == edge[1][:2])
    return face_edges + vertical


def diamond_edges() -> tuple[Edge, ...]:
    """Return conventional diamond-cubic nearest-neighbour bonds."""
    basis = (
        (0.0, 0.0, 0.0), (0.0, 0.5, 0.5), (0.5, 0.0, 0.5), (0.5, 0.5, 0.0),
        (0.25, 0.25, 0.25), (0.25, 0.75, 0.75),
        (0.75, 0.25, 0.75), (0.75, 0.75, 0.25),
    )
    return _periodic_nearest_edges(basis, 3.0 ** 0.5 / 4.0)


def kelvin_edges() -> tuple[Edge, ...]:
    """Return the edge skeleton of a periodic truncated-octahedron cell."""
    raw = set()
    for values in set(permutations((0.0, 1.0, 2.0))):
        for signs in product((-1.0, 1.0), repeat=3):
            raw.add(tuple(0.5 + signs[i] * values[i] / 4.0 for i in range(3)))
    return _periodic_nearest_edges(tuple(sorted(raw)), 2.0 ** 0.5 / 4.0)


def rhombic_dodecahedron_edges() -> tuple[Edge, ...]:
    """Return a rhombic-dodecahedron edge skeleton in one cubic period."""
    inner = tuple(product((0.25, 0.75), repeat=3))
    outer = _face_centers()
    return tuple((a, b) for a in inner for b in outer if _distance(a, b) < 0.44)


def tetrahedral_edges() -> tuple[Edge, ...]:
    """Return a periodic corner-and-face-center tetrahedral truss."""
    return tuple(
        (center, corner)
        for center in _face_centers()
        for corner in CORNERS
        if _shared_face(center, corner)
    )


def x_braced_cubic_edges() -> tuple[Edge, ...]:
    """Return cube edges, face diagonals, and body diagonals."""
    diagonals = tuple(
        (a, b)
        for index, a in enumerate(CORNERS)
        for b in CORNERS[index + 1:]
        if sum(x != y for x, y in zip(a, b)) >= 2
    )
    return CUBE_EDGES + diagonals


def pyramidal_edges() -> tuple[Edge, ...]:
    """Return opposing square-pyramid struts sharing a center node."""
    center = (0.5, 0.5, 0.5)
    return tuple((center, corner) for corner in CORNERS) + CUBE_EDGES


def kagome_type_edges() -> tuple[Edge, ...]:
    """Return a stacked triangular Kagome-type research preset."""
    layer = ((0.0, 0.0), (1.0, 0.0), (0.5, 0.5), (0.0, 1.0), (1.0, 1.0))
    layers = tuple(tuple((x, y, z) for x, y in layer) for z in (0.0, 1.0))
    planar = tuple(edge for nodes in layers for edge in _periodic_nearest_edges(nodes, 0.5 ** 0.5))
    vertical = tuple(((x, y, 0.0), (x, y, 1.0)) for x, y in layer)
    return planar + vertical


def _face_centers() -> tuple[Node, ...]:
    return (
        (0.0, 0.5, 0.5), (1.0, 0.5, 0.5), (0.5, 0.0, 0.5),
        (0.5, 1.0, 0.5), (0.5, 0.5, 0.0), (0.5, 0.5, 1.0),
    )


def _shared_face(center: Node, corner: Node) -> bool:
    return any(value in (0.0, 1.0) and corner[i] == value for i, value in enumerate(center))


def _periodic_nearest_edges(nodes: tuple[Node, ...], target: float) -> tuple[Edge, ...]:
    tolerance = 1e-6
    edges = []
    for index, start in enumerate(nodes):
        for end in nodes[index + 1:]:
            if abs(_periodic_distance(start, end) - target) <= tolerance:
                edges.append((start, end))
    return tuple(edges)


def _periodic_distance(a: Node, b: Node) -> float:
    delta = tuple(min(abs(x - y), 1.0 - abs(x - y)) for x, y in zip(a, b))
    return sum(value * value for value in delta) ** 0.5


def _distance(a: Node, b: Node) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
