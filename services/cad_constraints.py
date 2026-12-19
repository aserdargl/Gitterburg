"""Persistent constraints on numbered points of a single sketch."""

from math import isfinite

import numpy as np

SEGMENTS = ("Parallel", "Perpendicular", "Equal length")
RULES = ("Horizontal", "Vertical", "Distance", "Delta X", "Delta Y", "Fixed", *SEGMENTS)


def without_point(rules, index):
    """Drop incident constraints and renumber the remaining references."""
    for kind, a, b, x, y in rules:
        indices = (a, b, x, y) if kind in SEGMENTS else (a, b)
        if index not in indices:
            shifted = tuple(i-int(i > index) for i in indices)
            yield (kind, *shifted) if kind in SEGMENTS else (kind, *shifted, x, y)


def solve(points, rules, moved=None):
    """Return constrained coordinates. A manual edit pins its point for this solve."""
    if not rules:
        return tuple(points)
    from scipy.optimize import least_squares

    original = np.asarray(points, dtype=float)
    if not len(original):
        raise ValueError("Select sketch points first.")
    for kind, a, b, x, y in rules:
        if (kind not in RULES or type(a) is not int or type(b) is not int
                or not 0 <= a < len(points) or not 0 <= b < len(points)
                or (a == b and kind != "Fixed") or (kind == "Distance" and x <= 0)
                or not all(isfinite(v) and abs(v) <= 200000 for v in (x, y))):
            raise ValueError("Invalid constraint. Check point numbers and dimensions.")
        if kind in SEGMENTS and (type(x) is not int or type(y) is not int
                                 or not 0 <= x < len(points) or not 0 <= y < len(points)
                                 or x == y or {x, y} == {a, b}):
            raise ValueError("Choose two different segments AB and CD.")

    def errors(flat):
        coords = flat.reshape(-1, 2)
        result = []
        for kind, a, b, x, y in rules:
            dx, dy = coords[b] - coords[a]
            if kind in SEGMENTS:
                ux, uy = coords[y] - coords[x]
                length, other = np.hypot(dx, dy), np.hypot(ux, uy)
                if kind == "Equal length":
                    result.append(length-other)
                else:
                    product = dx*uy-dy*ux if kind == "Parallel" else dx*ux+dy*uy
                    result.append(product/max(length, other, 1e-9))
            elif kind == "Fixed":
                result.extend(coords[a] - (x, y))
            elif kind == "Distance":
                result.append(np.hypot(dx, dy) - x)
            elif kind in ("Vertical", "Delta X"):
                result.append(dx - (x if kind == "Delta X" else 0))
            else:
                result.append(dy - (x if kind == "Delta Y" else 0))
        if moved is not None:
            result.extend(coords[moved] - original[moved])
        return np.array(result)

    start = original.ravel()
    def checked(coords):
        for kind, a, b, c, d in rules:
            if kind in SEGMENTS and min(np.linalg.norm(coords[j]-coords[i])
                                        for i, j in ((a, b), (c, d))) < 1e-6:
                raise ValueError("A constrained segment has zero length.")
        return tuple(map(tuple, coords.round(9).tolist()))

    if np.max(np.abs(errors(start))) < 1e-8:
        return checked(original)
    # A small displacement cost keeps unconstrained coordinates near the draft.
    fit = least_squares(lambda p: np.r_[errors(p), (p-start)*1e-7], start,
                        ftol=1e-13, xtol=1e-13, gtol=1e-13, max_nfev=150)
    if np.max(np.abs(errors(fit.x))) > 1e-6 or np.max(np.abs(fit.x)) > 100000:
        raise ValueError("Conflicting constraints or point outside the sketch range.")
    return checked(fit.x.reshape(-1, 2))
