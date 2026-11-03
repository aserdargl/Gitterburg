"""Physical repeating 2D footprints for normal-direction relief."""

import numpy as np


GEOMETRIC_TYPES = ("circle", "square", "hexagon", "triangle")
EDGE_FRACTION = 0.06


def geometric_height(u_values, v_values, scale, shape="circle", fill=0.7):
    """Sample a unit-cell shape with a short printable edge transition."""
    x = (np.mod(u_values * scale, 1.0) - 0.5) * 2.0 / fill
    y = (np.mod(v_values * scale, 1.0) - 0.5) * 2.0 / fill
    if shape == "circle":
        distance = np.hypot(x, y)
    elif shape == "square":
        distance = np.maximum(np.abs(x), np.abs(y))
    elif shape == "hexagon":
        distance = np.maximum(2.0 * np.abs(y) / np.sqrt(3.0), np.abs(x) + np.abs(y) / np.sqrt(3.0))
    else:
        distance = np.maximum(-y, 2.0 * np.abs(x) + y)
    edge = np.clip((1.0 - distance) / EDGE_FRACTION, 0.0, 1.0)
    return edge * edge * (3.0 - 2.0 * edge)
