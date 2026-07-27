"""Extract stable numeric arrays from tetrahedral mesh objects."""

from __future__ import annotations

import numpy as np

from services.result import Result
from services.solid_volume_constants import VTK_TETRA_CELL_TYPE


def tetrahedral_mesh_arrays(mesh: object | None) -> Result[tuple[np.ndarray, np.ndarray]]:
    """Return contiguous points and four-node tetrahedral connectivity."""
    if mesh is None:
        return Result.ok((_empty_points(), _empty_cells()))
    points = np.asarray(getattr(mesh, "points", []), dtype=np.float32).reshape(-1, 3)
    cells = _tetrahedral_cells(mesh)
    if points.size == 0 or cells.size == 0:
        return Result.fail("Tetrahedral volume mesh contains no cells.")
    return Result.ok((np.ascontiguousarray(points), np.ascontiguousarray(cells)))


def _tetrahedral_cells(mesh: object) -> np.ndarray:
    raw = np.asarray(getattr(mesh, "cells", []), dtype=np.int64).reshape(-1)
    cell_types = np.asarray(getattr(mesh, "celltypes", []), dtype=np.int32)
    cells, offset = [], 0
    for cell_type in cell_types:
        size = int(raw[offset])
        if int(cell_type) == VTK_TETRA_CELL_TYPE and size == 4:
            cells.append(raw[offset + 1:offset + 5])
        offset += size + 1
    return np.asarray(cells, dtype=np.uint32).reshape(-1, 4)


def _empty_points() -> np.ndarray:
    return np.empty((0, 3), dtype=np.float32)


def _empty_cells() -> np.ndarray:
    return np.empty((0, 4), dtype=np.uint32)

