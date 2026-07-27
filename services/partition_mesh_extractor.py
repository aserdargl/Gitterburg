"""Surface extraction and ownership cropping for streamed grid partitions."""

from __future__ import annotations

import numpy as np

from core.analysis import extract_solid_mesh_partition, extract_solid_mesh_region
from core.rust_backend import RustGridBackend
from services.grid_partitioning import GridPartition
from services.model_grid_builder import ModelGrid

GridAxes = tuple[np.ndarray, np.ndarray, np.ndarray]
_RUST_MESH_BACKEND = RustGridBackend()


def extract_partition_surface(
    signed: np.ndarray,
    grid: ModelGrid,
    axes: GridAxes,
    partition: GridPartition,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract and crop one halo-backed partition to its owned cell bounds."""
    vertices, faces = _raw_partition_surface(signed, grid, partition)
    return crop_partition_surface(vertices, faces, axes, partition)


def _raw_partition_surface(signed, grid, partition):
    coordinates = (grid.real_x, grid.real_y, grid.real_z)
    if partition.counts[:2] != (1, 1):
        return extract_solid_mesh_partition(
            signed, *coordinates, partition.seal_flags(),
        )
    flags = partition.seal_flags()
    return extract_solid_mesh_region(
        signed, *coordinates, seal_zmin=flags[4], seal_zmax=flags[5],
    )


def crop_partition_surface(vertices, faces, axes, partition):
    """Crop a pre-extracted mesh to the partition's owned cell bounds."""
    if len(faces) == 0 or partition.total == 1:
        return vertices, faces
    bounds = _crop_bounds(axes, partition)
    result = _RUST_MESH_BACKEND.crop_partition_surface(
        vertices, faces, *bounds,
    )
    if result is not None:
        return result
    return _numpy_crop_partition_surface(vertices, faces, axes, partition)


def _numpy_crop_partition_surface(vertices, faces, axes, partition):
    centers = np.mean(vertices[faces], axis=1)
    kept_faces = faces[_bounded_center_mask(centers, axes, partition)]
    if len(kept_faces) == 0:
        return _empty_mesh()
    used, compact = np.unique(kept_faces, return_inverse=True)
    return vertices[used], compact.reshape(-1, 3).astype(np.int32)


def _crop_bounds(axes, partition):
    pairs = tuple(_bound_pairs(partition.bounds))
    lower = np.asarray([axes[axis][pair[0]] for axis, pair in enumerate(pairs)])
    upper = np.asarray([axes[axis][pair[1]] for axis, pair in enumerate(pairs)])
    lower_active = np.asarray([position > 0 for position in partition.position])
    upper_active = np.asarray([
        position < count - 1 for position, count in zip(partition.position, partition.counts)
    ])
    return lower, upper, lower_active, upper_active


def _bounded_center_mask(centers, axes, partition):
    mask = np.ones(len(centers), dtype=bool)
    for axis, (start, stop) in enumerate(_bound_pairs(partition.bounds)):
        if partition.position[axis] > 0:
            mask &= centers[:, axis] >= axes[axis][start]
        if partition.position[axis] < partition.counts[axis] - 1:
            mask &= centers[:, axis] < axes[axis][stop]
    return mask


def _bound_pairs(bounds):
    return zip(bounds[::2], bounds[1::2])


def _empty_mesh():
    return np.empty((0, 3), np.float32), np.empty((0, 3), np.int32)
