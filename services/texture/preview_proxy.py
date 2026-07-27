"""Low-cost proxy meshes for responsive Texture previews."""

from __future__ import annotations

from dataclasses import dataclass

from services.result import Result
from services.texture.face_selection import valid_face_indices
from services.texture.visible_displacement_preparation import ensure_visible_displacement_mesh


@dataclass(frozen=True)
class TexturePreviewSource:
    """Contain a preview mesh and face ids valid for that mesh."""

    mesh: object
    selected_faces: set[int]
    is_proxy: bool


def build_texture_preview_source(mesh, selected_faces, max_faces: int) -> Result[TexturePreviewSource]:
    """Build an exact preview source without reducing the input mesh."""
    selected = valid_face_indices(mesh, selected_faces)
    if not selected:
        return Result.fail("Select one or more valid surface faces.")
    try:
        preview = TexturePreviewSource(mesh.copy(deep=True), selected, False)
        return _ensure_visible_preview(preview, max_faces)
    except (RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def _ensure_visible_preview(preview: TexturePreviewSource, max_faces: int) -> Result[TexturePreviewSource]:
    result = ensure_visible_displacement_mesh(preview.mesh, preview.selected_faces, max_faces)
    if not result.is_success:
        return Result.fail(result.error)
    value = result.value
    return Result.ok(TexturePreviewSource(value.mesh, value.selected_faces, preview.is_proxy or value.refined))
