"""Regular, interpolating trivariate FFD lattice in model millimetres."""
import numpy as np
from scipy.interpolate import CubicHermiteSpline

DEFAULT_GRID = (4, 4, 6)
LIMIT = 10000.


def blank(grid=DEFAULT_GRID):
    return np.zeros((*grid, 3), dtype=float)


def checked_lattice(values):
    offsets = np.asarray(values, dtype=float)
    if (offsets.ndim != 4 or offsets.shape[-1] != 3 or
            not all(2 <= n <= 7 for n in offsets.shape[:3]) or
            not np.isfinite(offsets).all() or np.max(np.abs(offsets)) > LIMIT):
        raise ValueError("Invalid FFD cage")
    return offsets


def lattice_points(grid, bounds):
    axes = [np.linspace(a, b, n) for n, a, b in zip(grid, *bounds)]
    return np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)


def basis(n, t):
    # Cardinal cubic basis with one-sided end tangents preserves affine fields.
    identity = np.eye(n)
    return CubicHermiteSpline(np.arange(n), identity, np.gradient(identity, axis=0))(t*(n-1))


def checked_pulls(rows):
    data = np.asarray(rows, dtype=float)
    if data.shape == (0,):
        return []
    if (data.ndim != 2 or data.shape[1] != 7 or not np.isfinite(data).all()
            or np.any(data[:, 3] <= 0)):
        raise ValueError("Invalid surface pulls")
    return data.tolist()


def pull_surface(points, pulls):
    """Compose local translations in the current deformed space, in mm."""
    if not len(pulls):
        return points
    result = np.array(points, dtype=float, copy=True)
    for row in pulls:
        diff = result - row[:3]
        distance = np.sqrt(np.einsum("ij,ij->i", diff, diff))
        inside = distance < row[3]
        t = distance[inside] / row[3]
        weight = (1-t)**2 * (1+2*t)
        result[inside] += weight[:, None] * row[4:]
    return result


def warp(points, bounds, offsets, pulls=()):
    return pull_surface(_warp_lattice(points, bounds, offsets), pulls)


def _warp_lattice(points, bounds, offsets):
    """Evaluate from the reference geometry, never from a previous drag frame."""
    if not offsets.any():
        return points
    lo, hi = bounds
    result = np.array(points, dtype=float, copy=True)
    active = np.argwhere(np.any(offsets != 0, axis=3))
    for start in range(0, len(result), 8192):
        chunk = result[start:start+8192]
        uvw = ((chunk-lo)/(hi-lo)).clip(0, 1)
        a, b, c = [basis(n, t) for n, t in zip(offsets.shape, uvw.T)]
        if len(active) < 12:
            for i, j, k in active:
                chunk += (a[:, i]*b[:, j]*c[:, k])[:, None]*offsets[i, j, k]
        else:
            xy = np.einsum("ni,ijkd->njkd", a, offsets)
            chunk += np.einsum("nk,nkd->nd", c, np.einsum("nj,njkd->nkd", b, xy))
    return result


def resize_lattice(offsets, grid):
    bounds = np.zeros(3), np.ones(3)
    points = lattice_points(grid, bounds).reshape(-1, 3)
    delta = warp(points, bounds, offsets) - points
    return delta.reshape((*grid, 3)).clip(-LIMIT, LIMIT)


def moved(offsets, selection, delta, mirror=-1, radius=0):
    """Apply a soft selection in lattice intervals, reflecting about a centre plane."""
    grid = offsets.shape[:3]
    coords = np.indices(grid).transpose(1, 2, 3, 0)
    strength = np.zeros(grid)
    for index in selection:
        if radius > 0:
            distance = np.linalg.norm(coords-index, axis=-1)
            u = (1-distance/radius).clip(0, 1)
            strength = np.maximum(strength, u*u*(3-2*u))
        else:
            strength[index] = 1
    motion = strength[..., None]*np.asarray(delta, float)
    if mirror >= 0:
        reflected = np.flip(motion, axis=mirror).copy()
        reflected[..., mirror] *= -1
        opposite = np.flip(strength, axis=mirror)
        # When both halves are selected, the last picked side drives the pair.
        side = coords[..., mirror] - (grid[mirror]-1)/2
        driver = selection[-1][mirror] - (grid[mirror]-1)/2
        use_copy = (opposite > strength) | ((opposite == strength) & (side*(driver or 1) < 0))
        motion[use_copy] = reflected[use_copy]
        motion[..., mirror][side == 0] = 0
    return (offsets+motion).clip(-LIMIT, LIMIT)
