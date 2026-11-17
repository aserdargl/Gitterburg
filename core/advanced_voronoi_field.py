from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from constants import MODEL_FIELD_BACKEND_CPU, MODEL_FIELD_BACKEND_RUST
from core.advanced_voronoi_constants import (
    ADVANCED_VORONOI_POWER_CHUNK_POINTS,
    ADVANCED_VORONOI_SAMPLE_LIMIT,
)
from core.cpu_parallel_policy import cpu_parallel_workers
from core.rust_backend import RustGridBackend

_RUST_BACKEND = RustGridBackend()


def build_advanced_voronoi_field(
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    lengths: tuple[float, float, float],
    seed_count: int,
    random_seed: int,
    weight_scale: float,
    centroidal_iterations: int,
    weighted: bool,
    centroidal: bool,
) -> np.ndarray:
    """Build an exact weighted or ordinary centroidal Voronoi field."""
    return build_advanced_voronoi_field_with_backend(
        coordinates, lengths, seed_count, random_seed, weight_scale,
        centroidal_iterations, weighted, centroidal,
    )[0]


def build_advanced_voronoi_field_with_backend(
    coordinates, lengths, seed_count, random_seed, weight_scale,
    centroidal_iterations, weighted, centroidal,
) -> tuple[np.ndarray, str]:
    """Build an Advanced Voronoi field and report its actual backend."""
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is not None:
        return tiled.advanced_voronoi(coordinates,lengths,seed_count,random_seed,weight_scale,
                                      centroidal_iterations,weighted,centroidal)
    shape = coordinates[0].shape
    points = _coordinate_points(coordinates)
    seeds, weights = _initial_seeds(lengths, seed_count, random_seed, weight_scale)
    seeds = _relaxed_seeds(points, seeds, weights, centroidal_iterations, weighted, centroidal)
    flat, backend = _field_gap(points, seeds, weights, weighted)
    return flat.reshape(shape).astype(np.float32, copy=False), backend


def _coordinate_points(
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> np.ndarray:
    columns = tuple(np.asarray(axis).ravel() for axis in coordinates)
    return np.column_stack(columns).astype(np.float32, copy=False)


def _initial_seeds(lengths, seed_count, random_seed, weight_scale):
    rng = np.random.default_rng(int(random_seed))
    size = max(int(seed_count), 2)
    extents = np.asarray(lengths, dtype=np.float32)
    seeds = rng.random((size, 3), dtype=np.float32) * extents
    weights = rng.uniform(0.0, max(float(weight_scale), 0.0), size=size)
    return seeds, weights.astype(np.float32)


def _relaxed_seeds(points, seeds, weights, iterations, weighted, enabled):
    if not enabled:
        return seeds
    sample = _relaxation_sample(points)
    for _ in range(max(int(iterations), 0)):
        labels = _relaxation_labels(sample, seeds, weights, weighted)
        seeds = _centroids(sample, seeds, labels)
    return seeds


def _relaxation_sample(points: np.ndarray) -> np.ndarray:
    step = max(1, len(points) // ADVANCED_VORONOI_SAMPLE_LIMIT)
    return points[::step]


def _relaxation_labels(sample, seeds, weights, weighted):
    if weighted:
        power = cdist(sample, seeds, metric="sqeuclidean")
        return np.argmin(power - weights[np.newaxis, :], axis=1)
    return _nearest_labels(sample, seeds)


def _nearest_labels(sample: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    try:
        return np.asarray(cKDTree(seeds).query(sample, k=1, workers=-1)[1])
    except TypeError:
        return np.asarray(cKDTree(seeds).query(sample, k=1)[1])


def _centroids(sample, seeds, labels):
    relaxed = seeds.copy()
    for index in range(len(seeds)):
        region = sample[labels == index]
        if len(region):
            relaxed[index] = region.mean(axis=0)
    return relaxed


def _unweighted_gap(points: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    try:
        distances = cKDTree(seeds).query(points, k=2, workers=-1)[0]
    except TypeError:
        distances = cKDTree(seeds).query(points, k=2)[0]
    values = np.asarray(distances, dtype=np.float32)
    return values[:, 1] - values[:, 0]


def _field_gap(points, seeds, weights, weighted):
    if weighted:
        return _weighted_gap(points, seeds, weights)
    return _unweighted_gap(points, seeds), MODEL_FIELD_BACKEND_CPU


def _weighted_gap(points, seeds, weights):
    accelerated = _RUST_BACKEND.evaluate_weighted_voronoi_field(
        points, seeds, weights,
    )
    if accelerated is not None:
        return accelerated, MODEL_FIELD_BACKEND_RUST
    return _parallel_power_gap(points, seeds, weights), MODEL_FIELD_BACKEND_CPU


def _parallel_power_gap(points, seeds, weights):
    ranges = tuple(_chunk_ranges(len(points)))
    workers = cpu_parallel_workers(len(points))
    if workers <= 1:
        return np.concatenate(tuple(_power_gap(points[item], seeds, weights) for item in ranges))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="voronoi-power") as executor:
        parts = executor.map(lambda item: _power_gap(points[item], seeds, weights), ranges)
        return np.concatenate(tuple(parts))


def _chunk_ranges(point_count: int):
    for start in range(0, point_count, ADVANCED_VORONOI_POWER_CHUNK_POINTS):
        yield slice(start, min(start + ADVANCED_VORONOI_POWER_CHUNK_POINTS, point_count))


def _power_gap(points, seeds, weights):
    distances = np.square(points[:, 0, None] - seeds[None, :, 0])
    distances += np.square(points[:, 1, None] - seeds[None, :, 1])
    distances += np.square(points[:, 2, None] - seeds[None, :, 2])
    distances -= weights[None, :]
    nearest = np.partition(distances, 1, axis=1)[:, :2]
    return (nearest[:, 1] - nearest[:, 0]).astype(np.float32, copy=False)
