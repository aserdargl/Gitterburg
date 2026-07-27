"""Additional printable procedural Texture height fields."""

from __future__ import annotations

import numpy as np

from services.texture.procedural_height import NOISE_ENGINE


def hexagon_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return a repeating three-axis hexagonal relief."""
    x_values = u_values * scale * np.pi * 2.0
    y_values = v_values * scale * np.pi * 2.0
    field = np.cos(x_values) + np.cos(0.5 * x_values + 0.866 * y_values) + np.cos(0.5 * x_values - 0.866 * y_values)
    return np.clip((field + 3.0) / 6.0, 0.0, 1.0)


def dot_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return rounded repeating dot embossments."""
    local_u = np.mod(u_values * scale, 1.0) - 0.5
    local_v = np.mod(v_values * scale, 1.0) - 0.5
    radius = np.sqrt(local_u * local_u + local_v * local_v)
    return np.square(np.clip(1.0 - radius * 3.2, 0.0, 1.0))


def grid_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return orthogonal raised grid lines."""
    u_lines = np.power(0.5 + 0.5 * np.cos(u_values * scale * np.pi * 2.0), 10.0)
    v_lines = np.power(0.5 + 0.5 * np.cos(v_values * scale * np.pi * 2.0), 10.0)
    return np.maximum(u_lines, v_lines)


def knurl_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return crossed diagonal knurling."""
    first = np.sin((u_values + v_values) * scale * np.pi * 5.0)
    second = np.sin((u_values - v_values) * scale * np.pi * 5.0)
    return 0.5 + 0.5 * first * second


def weave_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return an alternating over-under woven field."""
    u_wave = np.sin(u_values * scale * np.pi * 6.0)
    v_wave = np.sin(v_values * scale * np.pi * 6.0)
    selector = np.sin(u_values * scale * np.pi * 3.0) * np.sin(v_values * scale * np.pi * 3.0)
    return np.clip(0.5 + 0.25 * u_wave + 0.25 * np.where(selector >= 0.0, v_wave, -v_wave), 0.0, 1.0)


def diamond_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return repeating faceted diamond embossments."""
    local_u = np.abs(np.mod(u_values * scale, 1.0) - 0.5)
    local_v = np.abs(np.mod(v_values * scale, 1.0) - 0.5)
    return np.clip(1.0 - (local_u + local_v) * 2.0, 0.0, 1.0)


def ripple_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return concentric radial waves."""
    radius = np.sqrt(np.square(u_values - 0.5) + np.square(v_values - 0.5))
    return 0.5 + 0.5 * np.sin(radius * scale * np.pi * 14.0)


def carbon_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return a fine alternating carbon-fiber weave."""
    first = np.sin((u_values + v_values) * scale * np.pi * 12.0)
    second = np.sin((u_values - v_values) * scale * np.pi * 12.0)
    return np.clip(0.5 + 0.28 * first + 0.22 * second, 0.0, 1.0)


def leather_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return multi-scale leather-like grain."""
    coarse = NOISE_ENGINE.noise(u_values * scale * 1.8, v_values * scale * 1.8, 1.7)
    pores = NOISE_ENGINE.noise(u_values * scale * 10.0, v_values * scale * 10.0, 4.2)
    return np.clip(coarse * 0.72 + pores * 0.28, 0.0, 1.0)


def hammered_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return broad overlapping hammered-metal dimples."""
    coarse = NOISE_ENGINE.noise(u_values * scale * 2.4, v_values * scale * 2.4, 6.0)
    shaped = 1.0 - np.abs(coarse * 2.0 - 1.0)
    return np.clip(shaped * 0.85 + coarse * 0.15, 0.0, 1.0)


def wood_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return irregular longitudinal wood grain."""
    distortion = NOISE_ENGINE.noise(u_values * scale, v_values * scale * 0.6, 2.8)
    rings = np.sin((u_values + distortion * 0.16) * scale * np.pi * 15.0)
    return np.clip(0.5 + 0.42 * rings + 0.08 * distortion, 0.0, 1.0)


def voronoi_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return a deterministic cellular Voronoi-like surface."""
    x_values, y_values = u_values * scale, v_values * scale
    cell_x, cell_y = np.floor(x_values), np.floor(y_values)
    distance = np.full_like(x_values, np.inf, dtype=float)
    for offset_x in (-1, 0, 1):
        for offset_y in (-1, 0, 1):
            seed_x, seed_y = cell_x + offset_x, cell_y + offset_y
            jitter_x = _hash(seed_x, seed_y)
            jitter_y = _hash(seed_y, seed_x + 17.0)
            distance = np.minimum(distance, np.hypot(x_values - seed_x - jitter_x, y_values - seed_y - jitter_y))
    return np.clip(distance * 1.8, 0.0, 1.0)


def _hash(first, second):
    return np.mod(np.sin(first * 127.1 + second * 311.7) * 43758.5453, 1.0)


