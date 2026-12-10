"""Surface extraction and ownership cropping for streamed grid partitions."""

from __future__ import annotations

import numpy as np

from core.analysis import extract_solid_mesh_partition, extract_solid_mesh_region
from core.acceleration_warning_state import set_rust_acceleration_warning
from core.rust_backend import RustGridBackend
from core.analysis import _seal_padding, _contour_buffer, _partition_image, _partition_origin
from core.precise_surface_contour import precise_contour_mesh
from core.generated_mesh_cleanup import clean_generated_mesh
from services.grid_partitioning import GridPartition
from services.model_grid_builder import ModelGrid

GridAxes = tuple[np.ndarray, np.ndarray, np.ndarray]
_RUST_MESH_BACKEND = RustGridBackend()


class RustTpmsContourError(RuntimeError):
    """Require one contour backend for all partitions in a solid mesh."""


def extract_partition_surface(
    signed: np.ndarray,
    grid: ModelGrid,
    axes: GridAxes,
    partition: GridPartition,
    precise: bool = False,
    *,
    contour_cache=None,
    raw_contour=False,
    rust_contour=None,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract and crop one halo-backed partition to its owned cell bounds."""
    if precise or rust_contour is not None:
        coordinates = _global_extraction_coordinates(grid, axes)
        padding = _seal_padding(partition.seal_flags())
        spacing = tuple(float(axis[1] - axis[0]) for axis in axes)
        padded = _contour_buffer(signed, padding, order="C" if rust_contour is not None else "F")
        origin = _partition_origin(coordinates, padding, spacing)
        contour = None
        if rust_contour is not None:
            try:
                contour = rust_contour(padded, origin, spacing)
            except (ValueError, RuntimeError, MemoryError) as exc:
                message = f"Rust TPMS contour failed: {exc}"
                set_rust_acceleration_warning(message)
                if partition.total > 1:
                    raise RustTpmsContourError(message) from exc
        if contour is None:
            def image():
                return _partition_image(padded, coordinates, padding, spacing)

            contour = (precise_contour_mesh(image()) if contour_cache is None else
                       contour_cache.extract(padded, image, origin, spacing, padding))
        if raw_contour:
            return contour
        vertices, faces = clean_generated_mesh(*contour)
    else:
        vertices, faces = _raw_partition_surface(signed, grid, partition, axes)
    return crop_partition_surface(vertices, faces, axes, partition)


def _raw_partition_surface(signed, grid, partition, axes):
    coordinates = _global_extraction_coordinates(grid, axes)
    if partition.counts[:2] != (1, 1):
        return extract_solid_mesh_partition(
            signed, *coordinates, partition.seal_flags(),
        )
    flags = partition.seal_flags()
    return extract_solid_mesh_region(
        signed, *coordinates, seal_zmin=flags[4], seal_zmax=flags[5],
    )


def _global_extraction_coordinates(grid, axes):
    """Use the full-grid origin and spacing consistently across every block."""
    coordinates = []
    shape = grid.real_x.shape
    for index, (real, axis) in enumerate(zip((grid.real_x, grid.real_y, grid.real_z), axes)):
        step = float(axis[1] - axis[0])
        start = int(round((float(real.flat[0]) - float(axis[0])) / step))
        values = float(axis[0]) + np.arange(start, start + shape[index], dtype=np.float64) * step
        local_shape = [1, 1, 1]
        local_shape[index] = shape[index]
        coordinates.append(np.broadcast_to(values.reshape(local_shape), shape))
    return tuple(coordinates)


def crop_partition_surface(vertices, faces, axes, partition):
    """Crop a pre-extracted mesh to the partition's owned cell bounds."""
    if len(faces) == 0 or partition.total == 1:
        return vertices, faces
    if vertices.dtype != np.dtype(np.float32):
        return _numpy_crop_partition_surface(vertices, faces, axes, partition)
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
