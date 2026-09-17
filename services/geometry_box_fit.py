"""Shared uniform fit used by imported display and native boundaries."""

import numpy as np

FIT_MINIMUM_SPAN = 1e-9
FIT_CENTER_SCALE = .5


def geometry_box_transform(bounds, lengths):
    """Return uniform scale and translation that center geometry inside a box."""
    bounds = np.asarray(bounds, dtype=float)
    lower, upper = bounds[::2], bounds[1::2]
    span = upper - lower
    scale = float(np.min(np.asarray(lengths, dtype=float) / np.maximum(span, FIT_MINIMUM_SPAN)))
    offset = (np.asarray(lengths, dtype=float) - span * scale) * FIT_CENTER_SCALE - lower * scale
    return scale, offset

