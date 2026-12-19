"""Local surface subdivisions and connections to the unchanged body rim."""
from math import cos, pi, sin

import numpy as np

from .weave_units import MIN_SIZE_MM, SIZE_DECIMALS
from .weave_density import redistribute
from .weave_surfaces import CAP_COUNT, cap_pattern


def default_spacing(shape, divisions):
    a, b = divisions[:2]
    return {"linked": False, "rows": [[True, a, b, 0.] for _ in range(CAP_COUNT.get(shape, 0))]}


def checked_spacing(shape, data):
    rows = data["rows"]
    if (type(data["linked"]) is not bool or not isinstance(rows, list)
            or len(rows) != CAP_COUNT[shape] or (data["linked"] and len(rows) != 2)):
        raise ValueError
    clean = []
    for body, a, b, hole in rows:
        if (type(body) is not bool or type(a) is not int or type(b) is not int
                or a < 3 or b < 2
                or type(hole) not in (int, float) or not 0 <= hole < 10000):
            raise ValueError
        clean.append([body, a, b, hole])
    if data["linked"] and clean[0] != clean[1]:
        raise ValueError
    return {"linked": data["linked"], "rows": clean}


def resolved_spacing(shape, size, divisions, pattern, caps, data):
    result = []
    box = shape in ("Cube", "Box")
    for mode, (body, a, b, hole) in zip(caps, data["rows"]):
        actual = cap_pattern(shape, pattern, mode)
        if body:
            a, b = divisions[:2]
        hole = 0 if box else min(hole, max(0, round(size[0]-MIN_SIZE_MM, SIZE_DECIMALS)))
        if actual == "Open" or (body and not hole) or (box and (a, b) == divisions[:2]):
            result.append(None)
        else:
            result.append((a, b, hole))
    return result


def check_layout(shape, size, layouts):
    if len(layouts) != CAP_COUNT.get(shape, 0):
        raise ValueError
    for row in layouts:
        if row is None:
            continue
        a, b, hole = row
        if (type(a) is not int or type(b) is not int or a < 3 or b < 2
                or type(hole) not in (int, float) or not 0 <= hole < size[0]
                or (shape in ("Cube", "Box") and hole)):
            raise ValueError


def bridge(outer, inner, connect):
    """Match monotone perimeter positions in both directions, including the seam."""
    n, m = len(outer)-1, len(inner)-1
    for i, point in enumerate(outer):
        connect(point, inner[round(i*m/n)])
    for i, point in enumerate(inner):
        connect(point, outer[round(i*n/m)])


def rectangle(side, lengths, divisions, layout, mode, face, node, connect, patch):
    nx, ny, _ = layout
    u, v, _ = divisions
    x, y, z = lengths
    # Leave one transition strip on each side of the independently sampled grid.
    def inner(i, j):
        return node(("rect", side, i, j), (x*(i-nx/2)/(nx+2), y*(j-ny/2)/(ny+2), z*(side-.5)))

    patch(nx, ny, inner, mode)
    if mode == "Nodes":
        return
    for end in (0, 1):
        bridge([face(i, end*v) for i in range(u+1)], [inner(i, end*ny) for i in range(nx+1)], connect)
        bridge([face(end*u, j) for j in range(v+1)], [inner(end*nx, j) for j in range(ny+1)], connect)


def disk(side, size, divisions, layout, mode, rim, node, connect, patch, density=None):
    n, levels, hole = layout
    u, v, _ = divisions
    diameter, _, height = size
    z = height*(side-.5)
    shared = n == u
    first = 0 if hole else 1
    last = levels if shared else levels + 1

    angles = 2*pi*redistribute(density, "theta", np.arange(n)/n)
    steps = redistribute(density, "R", np.arange(last+1)/last)
    radii = (hole + (diameter-hole)*steps)/2

    def ring(i, j):
        i %= n
        if shared and j == last:
            return rim(i, side*v)
        radius = radii[j]
        theta = angles[i]
        return node(("disk", side, i, j), (radius*cos(theta), radius*sin(theta), z))

    if not hole:
        center = node(("cap", side*v), (0, 0, z))
        if mode != "Nodes":
            for i in range(n):
                connect(center, ring(i, 1))
    if mode == "Radial":
        for i in range(n):
            for j in range(first, levels):
                connect(ring(i, j), ring(i, j+1))
            for j in range(1, levels+1, 2):
                if not shared or j < levels:
                    connect(ring(i, j), ring(i+1, j))
    else:
        patch(n, levels-first, lambda i, j: ring(i, j+first), mode, flat=True)
    if mode != "Nodes":
        if hole:
            for i in range(n):
                connect(ring(i, 0), ring(i+1, 0))
        if not shared:
            bridge([rim(i, side*v) for i in range(u+1)], [ring(i, levels) for i in range(n+1)], connect)
