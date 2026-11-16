"""Topology-preserving adaptive preparation for Texture displacement."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from services.result import Result
from services.texture.face_selection import valid_face_indices
from services.texture.visible_displacement_preparation import ensure_visible_displacement_mesh


TEXTURE_SELECTION_ARRAY = "_gitterburg_texture_selected"
MAX_REFINEMENT_PASSES = 8
TRIANGLE_CHILDREN_PER_PASS = 4


@dataclass(frozen=True)
class PreparedTextureMesh:
    """Contain a prepared mesh and inherited selected face identifiers."""

    mesh: object
    selected_faces: set[int]
    refined: bool


def prepare_adaptive_texture_mesh(mesh, selected_faces, resolution_mm: float, max_faces: int) -> Result[PreparedTextureMesh]:
    """Subdivide the connected mesh while preserving the selected-cell mask."""
    selected = valid_face_indices(mesh, selected_faces)
    if not selected:
        return Result.fail("Select one or more valid surface faces.")
    if not np.isfinite(resolution_mm) or resolution_mm <= 0.0 or max_faces <= 0:
        return Result.fail("Adaptive Texture limits are invalid.")
    try:
        prepared = _unrefined(mesh, selected) if max_faces <= mesh.n_cells else _prepare(mesh, selected, resolution_mm, max_faces)
        return _ensure_visible(prepared, max_faces)
    except (RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def _prepare(mesh, selected: set[int], resolution_mm: float, max_faces: int) -> PreparedTextureMesh:
    source = mesh.copy(deep=True)
    source.cell_data[TEXTURE_SELECTION_ARRAY] = _selection_flags(source.n_cells, selected)
    refined = source
    for _ in range(MAX_REFINEMENT_PASSES):
        # VTK's triangle cap can truncate output; only start a complete bounded pass.
        upper_bound = refined.n_cells * TRIANGLE_CHILDREN_PER_PASS
        if upper_bound > max_faces:
            break
        next_mesh = refined.subdivide_adaptive(max_edge_len=float(resolution_mm), max_n_tris=upper_bound + 1, max_n_passes=1)
        if next_mesh.n_cells == refined.n_cells:
            break
        refined = next_mesh
    inherited = np.asarray(refined.cell_data[TEXTURE_SELECTION_ARRAY]) > 0
    selected_refined = set(np.flatnonzero(inherited).astype(int).tolist())
    del refined.cell_data[TEXTURE_SELECTION_ARRAY]
    return PreparedTextureMesh(refined, selected_refined, refined.n_cells > source.n_cells)


def _selection_flags(cell_count: int, selected: set[int]) -> np.ndarray:
    flags = np.zeros(cell_count, dtype=np.uint8)
    flags[list(selected)] = 1
    return flags


def _unrefined(mesh, selected: set[int]) -> PreparedTextureMesh:
    return PreparedTextureMesh(mesh.copy(deep=True), selected, False)


def _ensure_visible(prepared: PreparedTextureMesh, max_faces: int) -> Result[PreparedTextureMesh]:
    result = ensure_visible_displacement_mesh(prepared.mesh, prepared.selected_faces, max_faces)
    if not result.is_success:
        return Result.fail(result.error)
    value = result.value
    return Result.ok(PreparedTextureMesh(value.mesh, value.selected_faces, prepared.refined or value.refined))
