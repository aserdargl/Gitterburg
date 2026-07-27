"""Central geometric displacement engine for Texture Studio."""

from __future__ import annotations

from functools import partial

import numpy as np

from services.texture.image_height_map import load_height_map, sample_height_map
from services.texture.mask_falloff import selected_vertex_weights
from services.texture.height_sampler_catalog import HEIGHT_SAMPLERS
from services.texture.procedural_height import NOISE_ENGINE, brick_height, fur_height, stone_height, striped_height
from services.texture.projection import TextureTransform, sample_projected_height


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
):
    """Displace selected mesh vertices through the canonical texture pipeline."""
    displaced = mesh.copy()
    vertex_ids, mask_weights = selected_vertex_weights(
        displaced, selected_face_indices, mask_smoothing, allow_boundary_fallback=True
    )
    if len(vertex_ids) == 0:
        return displaced
    heights = _sample_heights(displaced, vertex_ids, texture_type, proj_mode, scale, custom_img_path, _transform(scale_u, scale_v, offset_u, offset_v, rotation_degrees), texture_smoothing, transition_smoothing)
    points = np.asarray(displaced.points).copy()
    points[vertex_ids] += displaced.point_normals[vertex_ids] * (_directed_offsets(heights, strength, direction) * mask_weights)[:, None]
    displaced.points = points
    displaced.compute_normals(cell_normals=False, point_normals=True, inplace=True)
    return displaced


def _sample_heights(mesh, vertex_ids, texture_type, mode, scale, image_path, transform, smoothing, transition):
    points = np.asarray(mesh.points)[vertex_ids]
    if mode == "3d_procedural":
        return NOISE_ENGINE.noise(points[:, 0] * scale * 0.5, points[:, 1] * scale * 0.5, points[:, 2] * scale * 0.5)
    sampler = _height_sampler(texture_type, scale, image_path, smoothing)
    normals = np.asarray(mesh.point_normals)[vertex_ids]
    return sample_projected_height(points, normals, mesh.bounds, mode, sampler, transform, transition)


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
