"""Procedural height fields used by Texture Studio."""

from __future__ import annotations

import numpy as np


class PerlinNoise3D:
    """Generate deterministic vectorized three-dimensional Perlin noise."""

    def __init__(self, seed: int = 42) -> None:
        permutation = np.random.default_rng(seed).permutation(256)
        self._permutation = np.concatenate((permutation, permutation))

    def noise(self, x_values, y_values, z_values) -> np.ndarray:
        """Return normalized Perlin values for the supplied coordinates."""
        floors = [np.floor(values) for values in (x_values, y_values, z_values)]
        indices = [values.astype(int) & 255 for values in floors]
        fractions = [values - floor for values, floor in zip((x_values, y_values, z_values), floors)]
        fades = [_fade(values) for values in fractions]
        lower, upper = self._planes(indices, fractions, fades)
        return (_lerp(fades[2], lower, upper) + 1.0) * 0.5

    def _planes(self, indices, fractions, fades) -> tuple[np.ndarray, np.ndarray]:
        x_index, y_index, z_index = indices
        x_value, y_value, z_value = fractions
        first = self._permutation[x_index] + y_index
        second = self._permutation[x_index + 1] + y_index
        lower = self._plane(first, second, z_index, x_value, y_value, z_value, fades)
        upper = self._plane(first, second, z_index + 1, x_value, y_value, z_value - 1.0, fades)
        return lower, upper

    def _plane(self, first, second, z_index, x_value, y_value, z_value, fades) -> np.ndarray:
        first_a, first_b = self._permutation[first] + z_index, self._permutation[first + 1] + z_index
        second_a, second_b = self._permutation[second] + z_index, self._permutation[second + 1] + z_index
        lower = _lerp(fades[0], self._gradient(self._permutation[first_a], x_value, y_value, z_value), self._gradient(self._permutation[second_a], x_value - 1.0, y_value, z_value))
        upper = _lerp(fades[0], self._gradient(self._permutation[first_b], x_value, y_value - 1.0, z_value), self._gradient(self._permutation[second_b], x_value - 1.0, y_value - 1.0, z_value))
        return _lerp(fades[1], lower, upper)

    @staticmethod
    def _gradient(hash_codes, x_values, y_values, z_values) -> np.ndarray:
        codes = hash_codes & 15
        first = np.where(codes < 8, x_values, y_values)
        second = np.where(codes < 4, y_values, np.where((codes == 12) | (codes == 14), x_values, z_values))
        signed_first = np.where((codes & 1) == 0, first, -first)
        return signed_first + np.where((codes & 2) == 0, second, -second)


NOISE_ENGINE = PerlinNoise3D()


def striped_height(u_values, _v_values, scale: float) -> np.ndarray:
    """Return a sinusoidal stripe height field."""
    return 0.5 * (np.sin(u_values * scale * np.pi * 4.0) + 1.0)


def brick_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return a staggered brick height field with softened joints."""
    local_u = np.mod(u_values * scale * 2.0, 1.0)
    local_v = np.mod(v_values * scale, 1.0)
    odd_rows = np.floor(v_values * scale).astype(int) % 2 == 1
    local_u = np.where(odd_rows, np.mod(local_u + 0.5, 1.0), local_u)
    edge_distance = np.minimum(np.minimum(local_u, 1.0 - local_u), np.minimum(local_v, 1.0 - local_v))
    return np.clip(edge_distance / 0.04, 0.15, 0.85)


def stone_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return a normalized multi-scale rough-stone height field."""
    coarse = NOISE_ENGINE.noise(u_values * scale, v_values * scale, 0.25)
    fine = NOISE_ENGINE.noise(u_values * scale * 4.0, v_values * scale * 4.0, 0.75)
    return np.clip(coarse * 0.75 + fine * 0.25, 0.0, 1.0)


def fur_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return a normalized directional fiber height field."""
    fibers = 0.5 + 0.5 * np.sin((u_values + v_values * 0.15) * scale * np.pi * 18.0)
    variation = NOISE_ENGINE.noise(u_values * scale * 3.0, v_values * scale * 3.0, 0.5)
    return np.clip(fibers * 0.7 + variation * 0.3, 0.0, 1.0)


def noise_height(u_values, v_values, scale: float) -> np.ndarray:
    """Return a normalized planar Perlin height field."""
    return NOISE_ENGINE.noise(u_values * scale, v_values * scale, 0.0)


def _fade(values):
    return values * values * values * (values * (values * 6.0 - 15.0) + 10.0)


def _lerp(weights, first, second):
    return first + weights * (second - first)

