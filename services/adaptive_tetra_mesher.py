"""Constrained surface-preserving adaptive-interior tetrahedral meshing."""

from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import Any

import numpy as np
import pyvista as pv
import tetgen

from services.model_service_fields import GenerationCancelledError
from services.result import Result
from services.mesh_diagnostic_log import record_mesh_diagnostic
from services.solid_volume_constants import VTK_TETRA_CELL_TYPE
from services.tetra_interior_policy import (
    ADAPTIVE_TETRA_BACKEND,
    ADAPTIVE_TETRA_TARGET_SIZE_PROFILE_KEY,
    tetra_maximum_volume,
)
from services.volume_mesh_constants import (
    VOLUME_MESH_BACKEND_ATTRIBUTE,
    VOLUME_MESH_BACKEND_PROFILE_KEY,
    VOLUME_MESH_CELLS_PROFILE_KEY,
    VOLUME_MESH_SECONDS_PROFILE_KEY,
)

TETGEN_MIN_RADIUS_EDGE_RATIO = 2.0
TETGEN_MIN_DIHEDRAL_DEGREES = 5.0
TRIANGLE_POINT_COUNT = 3


def tetrahedralize_surface(
    vertices: np.ndarray,
    faces: np.ndarray,
    target_size: float,
    cancel_check: Callable[[], bool] | None = None,
) -> Result[Any]:
    """Fill a closed triangle surface with graded constrained tetrahedra."""
    _raise_if_cancelled(cancel_check)
    topology = record_mesh_diagnostic("tetra_input", vertices, faces, {"target_size": target_size})
    surface = _surface_mesh(vertices, faces)
    error = _surface_validation_error(surface)
    if error:
        return Result.fail(_topology_error(error, topology))
    return _run_tetgen(surface, target_size, cancel_check)


def _topology_error(error: str, topology: dict) -> str:
    details = "; ".join(f"{key}={topology[key]}" for key in (
        "zero_area_faces", "boundary_edges", "nonmanifold_edges") if key in topology)
    return f"{error} {details}" if details else error


def _surface_mesh(vertices: np.ndarray, faces: np.ndarray) -> pv.PolyData:
    points = np.asarray(vertices, dtype=np.float64)
    triangles = np.asarray(faces, dtype=np.int64)
    padding = np.full((len(triangles), 1), TRIANGLE_POINT_COUNT, dtype=np.int64)
    return pv.PolyData(points, np.hstack((padding, triangles)).ravel())


def _surface_validation_error(surface: pv.PolyData) -> str | None:
    if surface.n_points <= 0 or surface.n_cells <= 0:
        return "Adaptive tetrahedralization requires a non-empty surface mesh."
    if int(surface.n_open_edges) > 0:
        return "Adaptive tetrahedralization requires a watertight surface mesh."
    return None


def _run_tetgen(
    surface: pv.PolyData,
    target_size: float,
    cancel_check: Callable[[], bool] | None,
) -> Result[Any]:
    started = perf_counter()
    try:
        grid = _tetgen_grid(surface, target_size, cancel_check)
    except GenerationCancelledError:
        raise
    except Exception as exc:
        return Result.fail(f"Adaptive tetrahedralization failed: {exc}")
    _raise_if_cancelled(cancel_check)
    _attach_profile(grid, target_size, perf_counter() - started)
    return _validated_result(grid)


def _tetgen_grid(
    surface: pv.PolyData,
    target_size: float,
    cancel_check: Callable[[], bool] | None,
) -> Any:
    seeds = _region_seeds(_preliminary_grid(surface))
    _raise_if_cancelled(cancel_check)
    generator = tetgen.TetGen(surface)
    maximum_volume = tetra_maximum_volume(target_size)
    for region_id, seed in enumerate(seeds, start=1):
        generator.add_region(region_id, seed, maximum_volume)
    generator.tetrahedralize(
        order=1,
        quality=True,
        nobisect=True,
        varvolume=True,
        regionattrib=True,
        minratio=TETGEN_MIN_RADIUS_EDGE_RATIO,
        mindihedral=TETGEN_MIN_DIHEDRAL_DEGREES,
    )
    return generator.grid


def _preliminary_grid(surface: pv.PolyData) -> Any:
    generator = tetgen.TetGen(surface)
    generator.tetrahedralize(order=1, quality=False, nobisect=True)
    return generator.grid


def _region_seeds(grid: Any) -> list[np.ndarray]:
    connected = grid.connectivity()
    region_ids = np.asarray(connected.cell_data["RegionId"], dtype=np.int32)
    centers = np.asarray(connected.cell_centers().points, dtype=np.float64)
    return [
        centers[np.flatnonzero(region_ids == region_id)[0]]
        for region_id in np.unique(region_ids)
    ]


def _raise_if_cancelled(cancel_check: Callable[[], bool] | None) -> None:
    if cancel_check is not None and cancel_check():
        raise GenerationCancelledError("Model generation cancelled.")


def _attach_profile(mesh: Any, target_size: float, seconds: float) -> None:
    profile = {
        VOLUME_MESH_BACKEND_PROFILE_KEY: ADAPTIVE_TETRA_BACKEND,
        VOLUME_MESH_SECONDS_PROFILE_KEY: float(seconds),
        VOLUME_MESH_CELLS_PROFILE_KEY: float(getattr(mesh, "n_cells", 0)),
        ADAPTIVE_TETRA_TARGET_SIZE_PROFILE_KEY: float(target_size),
    }
    setattr(mesh, VOLUME_MESH_BACKEND_ATTRIBUTE, profile)


def _validated_result(mesh: Any) -> Result[Any]:
    cell_types = np.asarray(getattr(mesh, "celltypes", []), dtype=np.int32)
    if int(getattr(mesh, "n_cells", 0) or 0) <= 0:
        return Result.fail("Adaptive tetrahedralization produced no cells.")
    if cell_types.size == 0 or np.any(cell_types != VTK_TETRA_CELL_TYPE):
        return Result.fail("Adaptive tetrahedralization produced non-tetra cells.")
    return Result.ok(mesh)
