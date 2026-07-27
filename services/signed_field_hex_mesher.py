from __future__ import annotations

from typing import Any

import numpy as np

from services.result import Result
from services.signed_field_volume_geometry import signed_field_grid_spacing
from services.signed_field_volume_input import SignedFieldVolumeInput
from services.signed_field_volume_validation import (
    signed_field_volume_validation_error,
)
from services.solid_volume_constants import (
    SIGNED_FIELD_ISO_VALUE,
    SOLID_VOLUME_EMPTY_MESSAGE,
    SOLID_VOLUME_NON_HEX_MESSAGE,
    VTK_HEXAHEDRON_CELL_TYPE,
)


def hexahedralize_signed_field(input_data: SignedFieldVolumeInput) -> Result[Any]:
    """Create a fast voxel/hexahedral volume mesh from a signed field."""
    validation_error = signed_field_volume_validation_error(input_data)
    if validation_error:
        return Result.fail(validation_error)
    try:
        mesh = _hex_mesh(input_data)
    except Exception as exc:
        return Result.fail(f"Fast hex mesh preparation failed: {exc}")
    return _validated_mesh_result(mesh)


def _hex_mesh(input_data: SignedFieldVolumeInput) -> Any:
    import pyvista as pv

    mask = _material_cell_mask(input_data.signed_field)
    if not np.any(mask):
        return pv.UnstructuredGrid()
    cells, point_ids = _hex_cells(mask)
    points = _grid_points(input_data, point_ids)
    celltypes = np.full(int(mask.sum()), VTK_HEXAHEDRON_CELL_TYPE, dtype=np.uint8)
    return pv.UnstructuredGrid(cells, celltypes, points)


def _material_cell_mask(field: np.ndarray) -> np.ndarray:
    values = np.asarray(field, dtype=np.float32)
    corner_sum = values[:-1, :-1, :-1] + values[1:, :-1, :-1]
    corner_sum += values[1:, 1:, :-1] + values[:-1, 1:, :-1]
    corner_sum += values[:-1, :-1, 1:] + values[1:, :-1, 1:]
    corner_sum += values[1:, 1:, 1:] + values[:-1, 1:, 1:]
    return (corner_sum / 8.0) <= SIGNED_FIELD_ISO_VALUE


def _grid_points(input_data: SignedFieldVolumeInput, point_ids: np.ndarray) -> np.ndarray:
    lower = np.asarray(input_data.grid_min, dtype=np.float64)
    spacing = np.asarray(signed_field_grid_spacing(input_data), dtype=np.float64)
    indices = _grid_indices(point_ids, input_data.signed_field.shape)
    return lower + indices * spacing


def _grid_indices(point_ids: np.ndarray, shape: tuple[int, int, int]) -> np.ndarray:
    ny, nz = shape[1], shape[2]
    i = point_ids // (ny * nz)
    remainder = point_ids % (ny * nz)
    j = remainder // nz
    k = remainder % nz
    return np.column_stack((i, j, k)).astype(np.float64, copy=False)


def _hex_cells(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    connectivity = _hex_connectivity(mask)
    point_ids, inverse = np.unique(connectivity.ravel(), return_inverse=True)
    cells = np.column_stack((_hex_size(connectivity.shape[0]), inverse.reshape(connectivity.shape)))
    return cells.astype(np.int64, copy=False).ravel(), point_ids.astype(np.int64, copy=False)


def _hex_connectivity(mask: np.ndarray) -> np.ndarray:
    i, j, k = np.nonzero(mask)
    ny, nz = mask.shape[1] + 1, mask.shape[2] + 1
    p000 = _point_index(i, j, k, ny, nz)
    return np.column_stack(_hex_corner_ids(p000, ny, nz)).astype(np.int64, copy=False)


def _hex_corner_ids(p000: np.ndarray, ny: int, nz: int) -> tuple[np.ndarray, ...]:
    x_step = ny * nz
    return (
        p000,
        p000 + x_step,
        p000 + x_step + nz,
        p000 + nz,
        p000 + 1,
        p000 + x_step + 1,
        p000 + x_step + nz + 1,
        p000 + nz + 1,
    )


def _point_index(i: np.ndarray, j: np.ndarray, k: np.ndarray, ny: int, nz: int) -> np.ndarray:
    return (i * ny + j) * nz + k


def _hex_size(count: int) -> np.ndarray:
    return np.full(count, 8, dtype=np.int64)


def _validated_mesh_result(mesh: Any) -> Result[Any]:
    if int(getattr(mesh, "n_cells", 0) or 0) <= 0:
        return Result.fail(SOLID_VOLUME_EMPTY_MESSAGE)
    cell_types = np.asarray(getattr(mesh, "celltypes", []), dtype=np.int32)
    if cell_types.size == 0 or np.any(cell_types != VTK_HEXAHEDRON_CELL_TYPE):
        return Result.fail(SOLID_VOLUME_NON_HEX_MESSAGE)
    return Result.ok(mesh)
