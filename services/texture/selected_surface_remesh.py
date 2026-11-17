"""Selected Texture Studio surface remeshing."""

from __future__ import annotations

from services.texture.adaptive_preparation import prepare_adaptive_texture_mesh
from services.texture.processing_constants import TEXTURE_APPLY_MAX_FACES


def remesh_selected_surface(mesh, selected_face_indices: set[int], target_size_mm: float):
    """Refine a selected patch without disconnecting it from the base mesh."""
    if not selected_face_indices:
        return mesh.copy(), set()
    result = prepare_adaptive_texture_mesh(mesh, selected_face_indices, target_size_mm, TEXTURE_APPLY_MAX_FACES)
    if not result.is_success:
        raise ValueError(result.error)
    return result.value.mesh, result.value.selected_faces
