from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Sequence, Union

import numpy as np
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy

from core.mesh_extraction_constants import PARALLEL_SURFACE_MAX_WORKERS, PARALLEL_SURFACE_MIN_SLAB_CELLS
from core.rust_backend import RustGridBackend

_RUST_ANALYSIS_BACKEND = RustGridBackend()


@dataclass
class MeshStats:
    relative_density: float
    porosity: float
    solid_volume: float
    surface_area: float


def find_density_threshold(
    field_values: np.ndarray,
    mask: np.ndarray,
    density_pct: float,
) -> float:
    """Return the exact discrete threshold for *density_pct* % solid voxels."""
    if density_pct <= 0 or density_pct >= 100:
        raise ValueError("Relative density must be between 0 and 100.")
    rust_threshold = _RUST_ANALYSIS_BACKEND.find_density_threshold(field_values, mask, density_pct)
    if rust_threshold is not None:
        return rust_threshold
    return _find_density_threshold_numpy(field_values, mask, density_pct)


def _find_density_threshold_numpy(field_values: np.ndarray, mask: np.ndarray, density_pct: float) -> float:
    valid_values = np.abs(field_values[mask]).astype(np.float32, copy=False)
    if valid_values.size == 0:
        raise ValueError("Boundary mask contains no valid voxels.")

    target_count = int(np.ceil((density_pct / 100.0) * valid_values.size))
    target_index = min(max(target_count - 1, 0), valid_values.size - 1)
    partitioned = np.partition(valid_values, target_index)
    return float(partitioned[target_index])


def _inside_bounds(inside: np.ndarray) -> list[tuple[int, int]] | None:
    """Return per-axis ``(first, last)`` True indices, or None when empty.

    Three 1-D ``any`` reductions replace ``np.argwhere`` so the bounding box is
    found without materializing an ``(N, 3)`` index array for a dense solid.
    """
    bounds = []
    for axis in range(inside.ndim):
        other = tuple(a for a in range(inside.ndim) if a != axis)
        idx = np.flatnonzero(np.any(inside, axis=other))
        if idx.size == 0:
            return None
        bounds.append((int(idx[0]), int(idx[-1])))
    return bounds


def extract_solid_mesh(
    signed_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract a surface mesh with VTK FlyingEdges and return mm-space vertices/faces."""
    inside = signed_field <= 0
    bounds = _inside_bounds(inside)
    if bounds is None:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)

    (x0, x1), (y0, y1), (z0, z1) = bounds
    shape = signed_field.shape
    xs = slice(max(x0 - 1, 0), min(x1 + 2, shape[0]))
    ys = slice(max(y0 - 1, 0), min(y1 + 2, shape[1]))
    zs = slice(max(z0 - 1, 0), min(z1 + 2, shape[2]))
    signed_field = signed_field[xs, ys, zs]
    real_x = real_x[xs, ys, zs]
    real_y = real_y[xs, ys, zs]
    real_z = real_z[xs, ys, zs]

    padded = np.pad(signed_field.astype(np.float32, copy=False), pad_width=1, mode="constant", constant_values=1.0)
    dx = float(real_x[1, 0, 0] - real_x[0, 0, 0]) if real_x.shape[0] > 1 else 1.0
    dy = float(real_y[0, 1, 0] - real_y[0, 0, 0]) if real_y.shape[1] > 1 else 1.0
    dz = float(real_z[0, 0, 1] - real_z[0, 0, 0]) if real_z.shape[2] > 1 else 1.0

    image = vtk.vtkImageData()
    image.SetDimensions(*padded.shape)
    image.SetSpacing(dx, dy, dz)
    image.SetOrigin(float(real_x[0, 0, 0] - dx), float(real_y[0, 0, 0] - dy), float(real_z[0, 0, 0] - dz))

    vtk_array = numpy_to_vtk(padded.ravel(order="F"), deep=True)
    vtk_array.SetName("signed_field")
    image.GetPointData().SetScalars(vtk_array)

    extractor = vtk.vtkFlyingEdges3D()
    extractor.SetInputData(image)
    extractor.SetValue(0, 0.0)
    extractor.ComputeNormalsOff()
    extractor.ComputeGradientsOff()
    extractor.ComputeScalarsOff()
    extractor.Update()

    poly = extractor.GetOutput()
    if poly.GetNumberOfPoints() == 0 or poly.GetNumberOfPolys() == 0:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)

    vertices = vtk_to_numpy(poly.GetPoints().GetData()).astype(np.float32, copy=False)
    legacy_polys = vtk.vtkIdTypeArray()
    poly.GetPolys().ExportLegacyFormat(legacy_polys)
    polys = vtk_to_numpy(legacy_polys)
    faces = polys.reshape(-1, 4)[:, 1:4].astype(np.int32, copy=False)
    return vertices, faces


def extract_solid_mesh_region(
    signed_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    *,
    seal_zmin: bool = True,
    seal_zmax: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract a surface mesh for one z-slab of a volume.

    Like :func:`extract_solid_mesh` but the ``z`` faces can be left *open* so
    that adjacent slabs stitch together without an artificial interior wall.
    The ``x`` and ``y`` faces are always sealed (they are the global boundary
    for a z-partitioned grid).  Slabs must share their boundary z-plane so that
    coincident seam vertices can be welded by the caller.

    No bounding-box crop is performed in ``z`` (it would shift the shared plane
    and break welding); callers pass slabs that are already thin in ``z``.
    """
    inside = signed_field <= 0
    if not np.any(inside):
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)

    signed_field = signed_field.astype(np.float32, copy=False)
    nx, ny, nz = signed_field.shape
    dx = float(real_x[1, 0, 0] - real_x[0, 0, 0]) if nx > 1 else 1.0
    dy = float(real_y[0, 1, 0] - real_y[0, 0, 0]) if ny > 1 else 1.0
    dz = float(real_z[0, 0, 1] - real_z[0, 0, 0]) if nz > 1 else 1.0

    z_lo = 1 if seal_zmin else 0
    z_hi = 1 if seal_zmax else 0
    padded = np.pad(signed_field, pad_width=((1, 1), (1, 1), (z_lo, z_hi)), mode="constant", constant_values=1.0)

    image = vtk.vtkImageData()
    image.SetDimensions(*padded.shape)
    image.SetSpacing(dx, dy, dz)
    image.SetOrigin(
        float(real_x[0, 0, 0] - dx),
        float(real_y[0, 0, 0] - dy),
        float(real_z[0, 0, 0] - z_lo * dz),
    )

    vtk_array = numpy_to_vtk(padded.ravel(order="F"), deep=True)
    vtk_array.SetName("signed_field")
    image.GetPointData().SetScalars(vtk_array)

    extractor = vtk.vtkFlyingEdges3D()
    extractor.SetInputData(image)
    extractor.SetValue(0, 0.0)
    extractor.ComputeNormalsOff()
    extractor.ComputeGradientsOff()
    extractor.ComputeScalarsOff()
    extractor.Update()

    poly = extractor.GetOutput()
    if poly.GetNumberOfPoints() == 0 or poly.GetNumberOfPolys() == 0:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)

    vertices = vtk_to_numpy(poly.GetPoints().GetData()).astype(np.float32, copy=False)
    legacy_polys = vtk.vtkIdTypeArray()
    poly.GetPolys().ExportLegacyFormat(legacy_polys)
    polys = vtk_to_numpy(legacy_polys)
    faces = polys.reshape(-1, 4)[:, 1:4].astype(np.int32, copy=False)
    return vertices, faces


def extract_partitioned_solid_mesh(
    signed_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract a surface mesh through weldable z-partitions when useful."""
    slab_bounds = _surface_slab_bounds(signed_field.shape[2])
    if len(slab_bounds) <= 1:
        return extract_solid_mesh(signed_field, real_x, real_y, real_z)
    parts = _extract_surface_slab_parts(signed_field, real_x, real_y, real_z, slab_bounds)
    return _weld_surface_slab_parts(parts)


def _surface_slab_bounds(z_points: int) -> list[tuple[int, int]]:
    z_cells = max(0, int(z_points) - 1)
    workers = _surface_worker_count(z_cells)
    if workers <= 1:
        return []
    edges = np.linspace(0, z_points - 1, workers + 1, dtype=np.int32)
    return [(int(edges[index]), int(edges[index + 1]) + 1) for index in range(workers)]


def _surface_worker_count(z_cells: int) -> int:
    if z_cells < PARALLEL_SURFACE_MIN_SLAB_CELLS * 2:
        return 1
    cpu_workers = max(1, os.cpu_count() or 1)
    size_workers = max(1, z_cells // PARALLEL_SURFACE_MIN_SLAB_CELLS)
    return min(cpu_workers, size_workers, PARALLEL_SURFACE_MAX_WORKERS)


def _extract_surface_slab_parts(
    signed_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    slab_bounds: list[tuple[int, int]],
) -> list[tuple[np.ndarray, np.ndarray]]:
    with ThreadPoolExecutor(max_workers=len(slab_bounds)) as executor:
        return list(executor.map(lambda item: _extract_surface_slab_part(signed_field, real_x, real_y, real_z, item), enumerate(slab_bounds)))


def _extract_surface_slab_part(
    signed_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    indexed_bounds: tuple[int, tuple[int, int]],
) -> tuple[np.ndarray, np.ndarray]:
    index, (start, stop) = indexed_bounds
    return extract_solid_mesh_region(
        signed_field[:, :, start:stop],
        real_x[:, :, start:stop],
        real_y[:, :, start:stop],
        real_z[:, :, start:stop],
        seal_zmin=index == 0,
        seal_zmax=stop == signed_field.shape[2],
    )


def _weld_surface_slab_parts(parts: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    vertices, faces = _stack_surface_slab_parts(parts)
    return weld_vertices(vertices, faces)


def _stack_surface_slab_parts(parts: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    vertices = [part[0] for part in parts if len(part[0]) > 0]
    faces = _offset_surface_slab_faces(parts)
    if not vertices:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
    return np.concatenate(vertices, axis=0), faces


def _offset_surface_slab_faces(parts: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    offset = 0
    shifted = []
    for vertices, faces in parts:
        if len(faces) > 0:
            shifted.append(faces + offset)
        offset += len(vertices)
    return np.concatenate(shifted, axis=0) if shifted else np.empty((0, 3), dtype=np.int32)


def weld_vertices(
    vertices: np.ndarray,
    faces: np.ndarray,
    decimals: int = 4,
) -> tuple[np.ndarray, np.ndarray]:
    """Merge coincident vertices (rounded to *decimals*) and reindex *faces*.

    Used to stitch per-slab meshes whose shared seam planes contain duplicate
    vertices at identical coordinates.
    """
    if len(vertices) == 0:
        return vertices, faces
    # ``+ 0.0`` normalizes any ``-0.0`` to ``0.0`` so the byte-wise view groups
    # them together, matching numeric ``np.unique(axis=0)`` semantics.
    quantized = np.ascontiguousarray(np.round(vertices.astype(np.float64), decimals) + 0.0)
    # Collapse each XYZ row to a single composite key so ``np.unique`` runs one
    # sort over N scalars instead of an ``axis=0`` lexsort over three columns.
    keys = quantized.view([("", quantized.dtype)] * quantized.shape[1]).ravel()
    _, unique_index, inverse = np.unique(keys, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    welded_vertices = vertices[unique_index]
    welded_faces = inverse[faces].astype(np.int32, copy=False) if len(faces) else faces
    return welded_vertices, welded_faces


def calculate_mesh_stats(
    field_values: np.ndarray,
    thickness_field: Union[np.ndarray, float],
    mask: np.ndarray,
    cell_size: Union[float, np.ndarray],
    dims: Union[Sequence[float], np.ndarray],
    point_counts: np.ndarray,
    faces: np.ndarray,
    vertices: np.ndarray,
    signed_field_override: np.ndarray | None = None,
    include_surface_area: bool = True,
) -> MeshStats:
    """Compute porosity, relative density, solid volume, and surface area."""
    rust_stats = _calculate_mesh_stats_rust_when_enabled(
        include_surface_area,
        field_values,
        thickness_field,
        mask,
        cell_size,
        dims,
        point_counts,
        faces,
        vertices,
        signed_field_override,
    )
    if rust_stats is not None:
        return rust_stats
    return _calculate_mesh_stats_numpy(
        field_values,
        thickness_field,
        mask,
        cell_size,
        dims,
        point_counts,
        faces,
        vertices,
        signed_field_override,
        include_surface_area,
    )


def _calculate_mesh_stats_rust_when_enabled(
    include_surface_area: bool,
    field_values: np.ndarray,
    thickness_field: Union[np.ndarray, float],
    mask: np.ndarray,
    cell_size: Union[float, np.ndarray],
    dims: Union[Sequence[float], np.ndarray],
    point_counts: np.ndarray,
    faces: np.ndarray,
    vertices: np.ndarray,
    signed_field_override: np.ndarray | None,
) -> MeshStats | None:
    if not include_surface_area:
        return None
    return _calculate_mesh_stats_rust(field_values, thickness_field, mask, cell_size, dims, point_counts, faces, vertices, signed_field_override)


def _calculate_mesh_stats_rust(
    field_values: np.ndarray,
    thickness_field: Union[np.ndarray, float],
    mask: np.ndarray,
    cell_size: Union[float, np.ndarray],
    dims: Union[Sequence[float], np.ndarray],
    point_counts: np.ndarray,
    faces: np.ndarray,
    vertices: np.ndarray,
    signed_field_override: np.ndarray | None,
) -> MeshStats | None:
    stats = _RUST_ANALYSIS_BACKEND.calculate_mesh_stats(
        field_values,
        thickness_field,
        mask,
        _coerce_cell_size(cell_size),
        np.asarray(dims, dtype=float),
        point_counts,
        faces,
        vertices,
        signed_field_override,
    )
    return _mesh_stats_from_tuple(stats) if stats is not None else None


def _calculate_mesh_stats_numpy(
    field_values: np.ndarray,
    thickness_field: Union[np.ndarray, float],
    mask: np.ndarray,
    cell_size: Union[float, np.ndarray],
    dims: Union[Sequence[float], np.ndarray],
    point_counts: np.ndarray,
    faces: np.ndarray,
    vertices: np.ndarray,
    signed_field_override: np.ndarray | None = None,
    include_surface_area: bool = True,
) -> MeshStats:
    valid_mask = mask.ravel()
    field_flat = field_values.ravel()
    thickness_flat = (
        thickness_field.ravel()
        if isinstance(thickness_field, np.ndarray)
        else thickness_field
    )
    if signed_field_override is not None:
        solid_voxels = (signed_field_override.flatten() <= 0.0) & valid_mask
    else:
        solid_voxels = (np.abs(field_flat) <= thickness_flat) & valid_mask

    total_valid = np.sum(valid_mask)
    solid_count = np.sum(solid_voxels)
    porosity = 1.0 - (solid_count / total_valid) if total_valid else 1.0
    relative_density = 1.0 - porosity

    cs = _coerce_cell_size(cell_size)
    voxel_volume = (
        (cs[0] * dims[0] / point_counts[0])
        * (cs[1] * dims[1] / point_counts[1])
        * (cs[2] * dims[2] / point_counts[2])
    )
    solid_volume = solid_count * voxel_volume

    if not include_surface_area or len(faces) == 0 or len(vertices) == 0:
        surface_area = 0.0
    else:
        edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
        edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
        cross = np.cross(edge_a, edge_b)
        surface_area = float(0.5 * np.sum(np.sqrt(np.einsum("ij,ij->i", cross, cross))))

    return MeshStats(
        relative_density=relative_density,
        porosity=porosity,
        solid_volume=solid_volume,
        surface_area=surface_area,
    )


def _coerce_cell_size(cell_size: Union[float, np.ndarray]) -> np.ndarray:
    if np.isscalar(cell_size):
        return np.array([cell_size, cell_size, cell_size], dtype=float)
    return np.array(cell_size, dtype=float)


def _mesh_stats_from_tuple(stats: tuple[float, float, float, float]) -> MeshStats:
    return MeshStats(
        relative_density=stats[0],
        porosity=stats[1],
        solid_volume=stats[2],
        surface_area=stats[3],
    )
