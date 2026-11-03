"""Deterministic solid textures shared by physical and legacy sampling."""

from functools import partial
from itertools import product

import numpy as np

from services.texture.procedural_height import NOISE_ENGINE
from services.texture.height_sampler_catalog import HEIGHT_SAMPLERS
from services.texture.geometric_height import GEOMETRIC_TYPES, geometric_height
from services.texture.image_height_map import load_height_map, sample_height_map


VOLUME_PROJECTION = "3d_procedural"
SOLID_NOISE_TYPES = frozenset({"noise", "stone", "leather", "hammered", "voronoi", "knurling"})
VOLUME_TEXTURE_TYPES = frozenset(HEIGHT_SAMPLERS) | {"custom"}
VOLUME_CHUNK_SIZE = 65536
CELL_NEIGHBORS = tuple(product(range(-2, 3), repeat=3))
CELL_HASH_WEIGHTS = np.array((127.1, 311.7, 74.7))
CELL_HASH_MULTIPLIER = 43758.5453
CELL_CHANNEL_OFFSETS = (0.0, 19.19, 47.47)


def sample_volume_height(points, kind: str, image_path=None, smoothing=0.0, fill=0.7) -> np.ndarray:
    """Sample a supported texture at dimensionless XYZ coordinates."""
    if kind not in VOLUME_TEXTURE_TYPES:
        raise ValueError(f"Volume 3D does not support texture: {kind}")
    sampler = None if kind in SOLID_NOISE_TYPES else _pattern_sampler(kind, image_path, smoothing, fill)
    coordinates = np.asarray(points, dtype=float)
    heights = np.empty(len(coordinates), dtype=float)
    for start in range(0, len(coordinates), VOLUME_CHUNK_SIZE):
        chunk = coordinates[start:start + VOLUME_CHUNK_SIZE]
        heights[start:start + len(chunk)] = _sample_chunk(chunk, kind) if sampler is None else _sample_pattern(chunk, sampler)
    return heights


def _pattern_sampler(kind, image_path, smoothing, fill):
    if kind == "custom":
        if not image_path:
            raise ValueError("Select a custom texture image first.")
        return partial(sample_height_map, height_map=load_height_map(image_path, smoothing))
    if kind in GEOMETRIC_TYPES:
        return partial(geometric_height, scale=1.0, shape=kind, fill=fill)
    return partial(HEIGHT_SAMPLERS[kind], scale=0.5 if kind == "stripes" else 1.0)


def _sample_pattern(points, sampler):
    """Extend planar motifs into XYZ with equal, normal-independent plane weights."""
    x, y, z = points.T
    return (sampler(x, y) + sampler(y, z) + sampler(z, x)) / 3.0


def _noise(points, frequency=1.0, offset=0.0):
    return NOISE_ENGINE.noise(*(points * frequency + offset).T)


def _sample_chunk(points, kind):
    if kind == "knurling":
        return 0.5 + 0.5 * np.prod(np.cos(points * np.pi * 5.0), axis=1)
    if kind == "noise":
        return _noise(points)
    if kind == "stone":
        return np.clip(_noise(points) * 0.75 + _noise(points, 4.0, 0.75) * 0.25, 0.0, 1.0)
    if kind == "leather":
        return np.clip(_noise(points, 1.8, 1.7) * 0.72 + _noise(points, 10.0, 4.2) * 0.28, 0.0, 1.0)
    if kind == "hammered":
        coarse = _noise(points, 2.4, 6.0)
        shaped = 1.0 - np.abs(coarse * 2.0 - 1.0)
        return np.clip(shaped * 0.85 + coarse * 0.15, 0.0, 1.0)
    return _voronoi(points)


def _voronoi(points):
    cells = np.floor(points)
    distance_squared = np.full(len(points), np.inf)
    # The own-cell seed is at most sqrt(3) away; cells beyond this
    # neighborhood are at least 2 away. Thus the nearest seed is included.
    for offset in CELL_NEIGHBORS:
        seeds = cells + offset
        phase = np.sum(seeds * CELL_HASH_WEIGHTS, axis=1)
        jitter = np.column_stack([
            np.mod(np.sin(phase + channel) * CELL_HASH_MULTIPLIER, 1.0)
            for channel in CELL_CHANNEL_OFFSETS
        ])
        delta = points - seeds - jitter
        np.minimum(distance_squared, np.sum(delta * delta, axis=1), out=distance_squared)
    return np.clip(np.sqrt(distance_squared), 0.0, 1.0)
