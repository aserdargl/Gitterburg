from __future__ import annotations

from dataclasses import dataclass
from typing import Union

import numpy as np
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy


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

    valid_values = np.abs(field_values[mask]).astype(np.float32, copy=False)
    if valid_values.size == 0:
        raise ValueError("Boundary mask contains no valid voxels.")

    target_count = int(np.ceil((density_pct / 100.0) * valid_values.size))
    target_index = min(max(target_count - 1, 0), valid_values.size - 1)
    partitioned = np.partition(valid_values, target_index)
    return float(partitioned[target_index])


def extract_solid_mesh(
    signed_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract a surface mesh with VTK FlyingEdges and return mm-space vertices/faces."""
    inside = signed_field <= 0
    if not np.any(inside):
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)

    coords = np.argwhere(inside)
    mins = np.maximum(coords.min(axis=0) - 1, 0)
    maxs = np.minimum(coords.max(axis=0) + 2, np.array(signed_field.shape))
    xs = slice(int(mins[0]), int(maxs[0]))
    ys = slice(int(mins[1]), int(maxs[1]))
    zs = slice(int(mins[2]), int(maxs[2]))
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
    polys = vtk_to_numpy(poly.GetPolys().GetData())
    faces = polys.reshape(-1, 4)[:, 1:4].astype(np.int32, copy=False)
    return vertices, faces


def calculate_mesh_stats(
    field_values: np.ndarray,
    thickness_field: Union[np.ndarray, float],
    mask: np.ndarray,
    cell_size: Union[float, np.ndarray],
    dims: Union[list[int], np.ndarray],
    point_counts: np.ndarray,
    faces: np.ndarray,
    vertices: np.ndarray,
    signed_field_override: np.ndarray | None = None,
) -> MeshStats:
    """Compute porosity, relative density, solid volume, and surface area."""
    valid_mask = mask.flatten()
    field_flat = field_values.flatten()
    thickness_flat = (
        thickness_field.flatten()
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

    cs = (
        np.array([cell_size, cell_size, cell_size], dtype=float)
        if np.isscalar(cell_size)
        else np.array(cell_size, dtype=float)
    )
    voxel_volume = (
        (cs[0] * dims[0] / point_counts[0])
        * (cs[1] * dims[1] / point_counts[1])
        * (cs[2] * dims[2] / point_counts[2])
    )
    solid_volume = solid_count * voxel_volume

    if len(faces) == 0 or len(vertices) == 0:
        surface_area = 0.0
    else:
        edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
        edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
        cross = np.cross(edge_a, edge_b)
        surface_area = float(np.sum(0.5 * np.sqrt(np.sum(cross**2, axis=1))))

    return MeshStats(
        relative_density=relative_density,
        porosity=porosity,
        solid_volume=solid_volume,
        surface_area=surface_area,
    )
