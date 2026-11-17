"""Minimal local tessellation required for visible Texture displacement."""

from __future__ import annotations

from dataclasses import dataclass

from services.result import Result
from services.texture.face_selection import valid_face_indices
from services.texture.mask_falloff import selected_vertex_weights
from services.texture.processing_constants import (
    TEXTURE_MIN_VISIBLE_FACE_MULTIPLIER,
    TEXTURE_MIN_VISIBLE_SUBDIVISION_PASSES,
    TEXTURE_VISIBLE_SELECTION_ARRAY,
)


@dataclass(frozen=True)
class VisibleDisplacementMesh:
    """Contain geometry with at least one movable selected vertex."""

    mesh: object
    selected_faces: set[int]
    refined: bool


def ensure_visible_displacement_mesh(mesh, selected_faces, max_faces: int) -> Result[VisibleDisplacementMesh]:
    """Locally tessellate a coarse patch only when displacement would be invisible."""
    selected = valid_face_indices(mesh, selected_faces)
    if not selected:
        return Result.fail("Select one or more valid surface faces.")
    vertices, _weights = selected_vertex_weights(mesh, selected, 1)
    if len(vertices) > 0:
        return Result.ok(VisibleDisplacementMesh(mesh, selected, False))
    if mesh.n_cells * TEXTURE_MIN_VISIBLE_FACE_MULTIPLIER > max_faces:
        return Result.fail("Selected surface needs subdivision. Increase the Texture face budget or select a larger surface.")
    try:
        return Result.ok(_subdivide_mesh(mesh, selected))
    except (RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def _subdivide_mesh(mesh, selected: set[int]) -> VisibleDisplacementMesh:
    import numpy as np

    source = mesh.copy(deep=True)
    flags = np.zeros(source.n_cells, dtype=np.uint8)
    flags[list(selected)] = 1
    source.cell_data[TEXTURE_VISIBLE_SELECTION_ARRAY] = flags
    refined = source.subdivide(TEXTURE_MIN_VISIBLE_SUBDIVISION_PASSES, subfilter="linear")
    inherited = np.asarray(refined.cell_data[TEXTURE_VISIBLE_SELECTION_ARRAY]) > 0
    del refined.cell_data[TEXTURE_VISIBLE_SELECTION_ARRAY]
    return VisibleDisplacementMesh(refined, set(np.flatnonzero(inherited).tolist()), True)
