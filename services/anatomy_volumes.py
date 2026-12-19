"""Regional tissue volumes. Distances and atlas coordinates are millimetres."""
from functools import lru_cache

import numpy as np

from resources import resource_path

LAYERS = {
    "M": ("Muscle", "#B64C43", 0),
    "F": ("Fat", "#E7BE51", 35),
    "D": ("Dermis", "#DFA885", 55),
}
DEFAULT_DEPTHS = (2., 4.)
LIMITS = ((1., 4.), (1., 10.))


def depths(values):
    result = tuple(values[9:]) or DEFAULT_DEPTHS
    if len(result) != 2 or not all(lo <= x <= hi for (lo, hi), x in zip(LIMITS, result)):
        raise ValueError("Invalid skin or fat thickness")
    return result


@lru_cache(maxsize=2)
def grid(region):
    with np.load(resource_path("assets/anatomy/volumes.npz")) as source:
        depth = source["depth"+region]
        def unpack(key):
            return np.unpackbits(source[key+region], count=depth.size).reshape(depth.shape)
        return source["origin"+region], float(source["step"]), depth, unpack("muscle"), unpack("bone")


def voxels(region, thickness):
    """Disjoint reference cells. Zero denotes unassigned space or bone."""
    _, _, depth, muscle, bone = grid(region)
    skin, fat = thickness
    labels = np.zeros(depth.shape, np.uint8)
    labels[depth > 0] = 1
    labels[depth > skin*8] = 2
    inside = depth > (skin+fat)*8
    labels[inside] = 3*muscle[inside]
    labels[bone != 0] = 0
    return labels


@lru_cache(maxsize=24)
def boundary(region, distance, muscle=False):
    """Shared interfaces for adjacent strata, including the same bone exclusion."""
    from skimage.measure import marching_cubes
    from scipy.ndimage import gaussian_filter

    origin, step, depth, muscles, bone = grid(region)
    # Sample the continuous depth field on one common grid for every interface.
    # Every second sample limits CAD preview size. Preserve the padded exterior.
    res = 2
    level = distance*8 + .25
    field = depth[::res, ::res, ::res].astype(np.float32)
    if muscle:
        inside = gaussian_filter(muscles.astype(np.float32), .7)[::res, ::res, ::res]
        field = np.minimum(field, level + (inside-.48)*32)
        field[bone[::res, ::res, ::res] != 0] = -16
    elif distance:
        # Keep bone space on the inside of the shell and out of the tissue.
        hit = (bone[::res, ::res, ::res] != 0) & (field > 0)
        field[hit] = 127
    for axis in range(3):
        ends = np.moveaxis(field, axis, 0)
        ends[[0, -1]] = -127
    points, faces, _, _ = marching_cubes(field, level, gradient_direction="ascent",
                                         allow_degenerate=False)
    return points.astype(float)*step*res + origin, faces.astype(np.int32)


@lru_cache(maxsize=24)
def geometry(kind, region, thickness):
    skin, fat = thickness
    if kind == "M":
        return boundary(region, skin+fat, True)
    start, end = (0, skin) if kind == "D" else (skin, skin+fat)
    outer, faces = boundary(region, start)
    inner, holes = boundary(region, end)
    return np.vstack((outer, inner)), np.vstack((faces, holes[:, ::-1] + len(outer)))
