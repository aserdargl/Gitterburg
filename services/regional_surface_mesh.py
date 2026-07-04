from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from constants import MESH_REGION_FAILED_PREFIX, MESH_REGION_NO_CELLS_MESSAGE, MESH_REGION_READY_MESSAGE
from services.mesh_workspace import MeshWorkspaceStats, mesh_workspace_stats, prepare_surface_mesh
from services.texture.subdivision import subdivide_selected_faces


AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}


@dataclass(frozen=True)
class RegionalSurfaceMeshSettings:
    """Settings for band-based regional surface mesh density."""

    axis: str
    center_percent: float
    width_percent: float
    refinement_passes: int


@dataclass(frozen=True)
class RegionalSurfaceMeshResult:
    """Result object for regional surface mesh density operations."""

    ok: bool
    message: str
    mesh: object | None = None
    stats: MeshWorkspaceStats | None = None
    selected_cells: int = 0


def apply_regional_surface_density(mesh: object | None, settings: RegionalSurfaceMeshSettings) -> RegionalSurfaceMeshResult:
    """Return a surface mesh with denser triangles inside the selected band."""
    surface = prepare_surface_mesh(mesh)
    if not surface.ok:
        return RegionalSurfaceMeshResult(False, surface.message)
    selected = _selected_cell_indices(surface.mesh, settings)
    if not selected:
        return RegionalSurfaceMeshResult(False, MESH_REGION_NO_CELLS_MESSAGE, surface.mesh, surface.stats)
    try:
        refined = _refine_mesh(surface.mesh, selected, settings.refinement_passes)
    except Exception as exc:
        return RegionalSurfaceMeshResult(False, f"{MESH_REGION_FAILED_PREFIX}: {exc}")
    return RegionalSurfaceMeshResult(True, MESH_REGION_READY_MESSAGE, refined, mesh_workspace_stats(refined), len(selected))


def _refine_mesh(mesh: object, selected: set[int], passes: int) -> object:
    refined = mesh
    active = selected
    for _index in range(max(1, int(passes))):
        refined, active = subdivide_selected_faces(refined, active)
    return refined


def _selected_cell_indices(mesh: object, settings: RegionalSurfaceMeshSettings) -> set[int]:
    centers = _cell_center_points(mesh)
    axis = AXIS_INDEX.get(settings.axis, 0)
    low, high = _axis_bounds(mesh, axis)
    center, half_width = _band_bounds(low, high, settings)
    return {index for index, point in enumerate(centers) if abs(float(point[axis]) - center) <= half_width}


def _cell_center_points(mesh: object) -> np.ndarray:
    centers = mesh.cell_centers()
    return np.asarray(getattr(centers, "points", []), dtype=float)


def _axis_bounds(mesh: object, axis: int) -> tuple[float, float]:
    bounds = [float(value) for value in getattr(mesh, "bounds", (0, 0, 0, 0, 0, 0))]
    return bounds[axis * 2], bounds[(axis * 2) + 1]


def _band_bounds(low: float, high: float, settings: RegionalSurfaceMeshSettings) -> tuple[float, float]:
    span = max(high - low, 0.0)
    center = low + span * _clamp_percent(settings.center_percent)
    half_width = span * max(_clamp_percent(settings.width_percent), 0.001) / 2.0
    return center, half_width


def _clamp_percent(value: float) -> float:
    return min(max(float(value), 0.0), 100.0) / 100.0
