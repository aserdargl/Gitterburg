"""Millimeter-based sampling independent of the source model bounding box."""

from functools import partial

import numpy as np

from services.texture.geometric_height import GEOMETRIC_TYPES, geometric_height
from services.texture.volume_height import VOLUME_PROJECTION, sample_volume_height
from services.texture.projection import sample_projected_height, transform_coordinates


def sample_physical_height(points, normals, bounds, kind, mode, size, gap, image, transform, smoothing, transition):
    """Interpret size as a physical pattern length, preserving legacy samplers."""
    from services.texture.displacement import _height_sampler

    if not np.isfinite((size, gap)).all() or size <= 0 or gap < 0:
        raise ValueError("Feature size must be positive and gap nonnegative.")
    period = size + gap if kind in GEOMETRIC_TYPES else size
    if mode == VOLUME_PROJECTION:
        return sample_volume_height(points / period, kind, image, smoothing, fill=size / period)
    sampler = partial(geometric_height, scale=1.0, shape=kind, fill=size / period) if kind in GEOMETRIC_TYPES else _height_sampler(kind, 0.5 if kind == "stripes" else 1.0, image, smoothing)
    if mode in {"cylindrical", "spherical"}:
        return _curved_height(points, bounds, mode, sampler, transform, period)
    # Unit reference spans make the canonical axis projections physical coordinates.
    return sample_projected_height(points / period, normals, (0, 1, 0, 1, 0, 1), mode, sampler, transform, transition)


def _curved_height(points, bounds, mode, sampler, transform, period):
    center = np.array(((bounds[0] + bounds[1]) / 2, (bounds[2] + bounds[3]) / 2, (bounds[4] + bounds[5]) / 2))
    relative = points - center
    radius = max((bounds[1] - bounds[0]) / 2, (bounds[3] - bounds[2]) / 2)
    u = np.arctan2(relative[:, 1], relative[:, 0]) * radius / period
    if mode == "cylindrical":
        v = relative[:, 2] / period
    else:
        lengths = np.maximum(np.linalg.norm(relative, axis=1), np.finfo(float).eps)
        v = np.arccos(np.clip(relative[:, 2] / lengths, -1, 1)) * radius / period
    return sampler(*transform_coordinates(u, v, transform))
