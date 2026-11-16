"""Central geometric displacement engine for Texture Studio."""

from __future__ import annotations

from functools import partial

import numpy as np

from services.texture.image_height_map import load_height_map, sample_height_map
from services.texture.mask_falloff import selected_vertex_weights
from services.texture.height_sampler_catalog import HEIGHT_SAMPLERS
from services.texture.face_selection import valid_face_indices
from services.texture.procedural_height import brick_height, fur_height, stone_height, striped_height
from services.texture.volume_height import VOLUME_PROJECTION, sample_volume_height
from services.texture.projection import TextureTransform, sample_projected_height


NORMALS_ARRAY_NAME = "Normals"
ORIGINAL_POINT_IDS_ARRAY_NAME = "vtkOriginalPointIds"
SURFACE_EXTRACTION_ALGORITHM = "dataset_surface"


def apply_displacement(
    mesh,
    selected_face_indices,
    texture_type: str = "noise",
    proj_mode: str = "triplanar",
    strength: float = 1.0,
    scale: float = 3.0,
    direction: str = "Both",
    custom_img_path: str | None = None,
    scale_u: float = 1.0,
    scale_v: float = 1.0,
    offset_u: float = 0.0,
    offset_v: float = 0.0,
    rotation_degrees: float = 0.0,
    texture_smoothing: float = 0.0,
    transition_smoothing: float = 0.5,
    mask_smoothing: int = 1,
    feature_size_mm: float | None = None,
    gap_mm: float = 1.0,
):
    """Displace selected mesh vertices through the canonical texture pipeline."""
    parameters = (strength, scale, scale_u, scale_v, offset_u, offset_v,
                  rotation_degrees, texture_smoothing, transition_smoothing, mask_smoothing, gap_mm)
    if not np.isfinite(parameters).all():
        raise ValueError("Texture parameters must be finite.")
    if strength < 0 or scale <= 0 or scale_u <= 0 or scale_v <= 0 or texture_smoothing < 0 or gap_mm < 0:
        raise ValueError("Depth, blur and gap must be nonnegative; texture scales must be positive.")
    if direction not in {"Raised", "Engraved", "Both"}:
        raise ValueError(f"Unsupported texture direction: {direction}")
    if feature_size_mm is not None and (not np.isfinite(feature_size_mm) or feature_size_mm <= 0):
        raise ValueError("Feature size must be finite and positive.")
    displaced = mesh.copy()
    selected_faces = valid_face_indices(displaced, selected_face_indices)
    vertex_ids, mask_weights = selected_vertex_weights(
        displaced, selected_faces, mask_smoothing, allow_boundary_fallback=True
    )
    if len(vertex_ids) == 0:
        return displaced
    normals = _surface_normals(displaced, selected_faces)
    heights = _sample_heights(displaced, vertex_ids, normals, texture_type, proj_mode, scale, custom_img_path, _transform(scale_u, scale_v, offset_u, offset_v, rotation_degrees), texture_smoothing, transition_smoothing, feature_size_mm, gap_mm)
    if not np.isfinite(heights).all():
        raise ValueError("Texture produced non-finite heights.")
    heights = np.clip(heights, 0.0, 1.0)
    points = np.asarray(displaced.points, dtype=float).copy()
    points[vertex_ids] += normals[vertex_ids] * (_directed_offsets(heights, strength, direction) * mask_weights)[:, None]
    displaced.points = points
    displaced.compute_normals(cell_normals=False, point_normals=True, inplace=True)
    return displaced


def _surface_normals(mesh, selected_faces) -> np.ndarray:
    """Return current normals perpendicular to the selected surface patch."""
    if len(selected_faces) >= mesh.n_cells:
        return _geometry_normals(mesh)
    selected_cells = mesh.extract_cells(sorted(selected_faces))
    original_ids = np.asarray(selected_cells.point_data[ORIGINAL_POINT_IDS_ARRAY_NAME], dtype=int)
    patch = selected_cells.extract_surface(
        algorithm=SURFACE_EXTRACTION_ALGORITHM,
    )
    surface_ids = np.asarray(patch.point_data[ORIGINAL_POINT_IDS_ARRAY_NAME], dtype=int)
    point_ids = original_ids[surface_ids]
    normals = np.zeros((mesh.n_points, 3), dtype=float)
    normals[point_ids] = _geometry_normals(patch)
    return normals


def _geometry_normals(mesh) -> np.ndarray:
    """Rebuild a coherent normal field without trusting cached arrays."""
    normal_source = mesh.copy()
    for attributes in (normal_source.point_data, normal_source.cell_data):
        if NORMALS_ARRAY_NAME in attributes:
            del attributes[NORMALS_ARRAY_NAME]
    normalized = normal_source.compute_normals(
        cell_normals=False, point_normals=True, consistent_normals=True,
        auto_orient_normals=False, split_vertices=False, inplace=False,
    )
    return np.asarray(normalized.point_normals, dtype=float).copy()


def _sample_heights(mesh, vertex_ids, normals, texture_type, mode, scale, image_path, transform, smoothing, transition, feature_size_mm=None, gap_mm=1.0):
    points = np.asarray(mesh.points)[vertex_ids]
    if feature_size_mm is not None:
        from services.texture.physical_height import sample_physical_height
        return sample_physical_height(points, normals[vertex_ids], mesh.bounds, texture_type, mode, feature_size_mm, gap_mm, image_path, transform, smoothing, transition)
    if mode == VOLUME_PROJECTION:
        return sample_volume_height(points * scale * 0.5, texture_type, image_path, smoothing)
    sampler = _height_sampler(texture_type, scale, image_path, smoothing)
    return sample_projected_height(points, normals[vertex_ids], mesh.bounds, mode, sampler, transform, transition)


def _height_sampler(texture_type: str, scale: float, image_path: str | None, smoothing: float):
    if texture_type == "custom":
        if not image_path:
            raise ValueError("Select a custom texture image first.")
        return partial(_sample_scaled_image, height_map=load_height_map(image_path, smoothing), scale=float(scale))
    sampler = HEIGHT_SAMPLERS.get(texture_type)
    if sampler is None:
        raise ValueError(f"Unsupported texture type: {texture_type}")
    return partial(sampler, scale=float(scale))


def _sample_scaled_image(u_values, v_values, height_map, scale):
    return sample_height_map(u_values * scale, v_values * scale, height_map)


def _transform(scale_u, scale_v, offset_u, offset_v, rotation_degrees) -> TextureTransform:
    return TextureTransform(float(scale_u), float(scale_v), float(offset_u), float(offset_v), float(rotation_degrees))


def _directed_offsets(heights, depth_mm: float, direction: str):
    """Map normalized heights to raised, engraved, or balanced offsets."""
    if direction == "Raised":
        return heights * float(depth_mm)
    if direction == "Engraved":
        return -heights * float(depth_mm)
    return (heights - 0.5) * (2.0 * float(depth_mm))


def get_height_procedural_stripes(u_values, v_values, scale):
    """Preserve the public stripe sampler used by existing integrations."""
    return striped_height(u_values, v_values, scale)


def get_height_procedural_bricks(u_values, v_values, scale):
    """Preserve the public brick sampler used by existing integrations."""
    return brick_height(u_values, v_values, scale)


def get_height_procedural_stone(u_values, v_values, scale):
    """Preserve the public stone sampler used by existing integrations."""
    return stone_height(u_values, v_values, scale)


def get_height_procedural_fur(u_values, v_values, scale):
    """Preserve the public fur sampler used by existing integrations."""
    return fur_height(u_values, v_values, scale)
