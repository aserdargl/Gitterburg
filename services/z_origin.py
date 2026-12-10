from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np

from services.beam_preview_geometry import BeamPreviewGeometry
from services.mesh_chunk import MeshChunk
from services.disk_mesh_chunks import DiskMeshChunks
from services.z_origin_constants import (
    Z_ORIGIN_CENTERED,
    Z_ORIGIN_CENTERED_LABEL,
    Z_ORIGIN_MODE_KEY,
    Z_ORIGIN_POSITIVE,
    Z_ORIGIN_INPUT_SUFFIX,
)

Z_ORIGIN_APPLIED_PROFILE_KEY = "z_origin_applied"
Z_ORIGIN_DESCRIPTION = "Z centered at 0"
Z_VECTOR_INDEX = 2
BEAM_Z_MIN_INDEX = 4
BEAM_Z_MAX_INDEX = 5
CENTER_SCALE = 0.5


def normalized_z_origin(value: object) -> str:
    """Return a supported Z-origin mode, defaulting to the legacy positive range."""
    text = str(value or "").strip()
    if text in {Z_ORIGIN_CENTERED, Z_ORIGIN_CENTERED_LABEL}:
        return Z_ORIGIN_CENTERED
    return Z_ORIGIN_POSITIVE


def z_origin_input_key(mode: str) -> str:
    """Return the shared input key for one generation mode."""
    return f"{mode}{Z_ORIGIN_INPUT_SUFFIX}"


def apply_model_z_origin(model: Any, values: dict[str, Any], *, chunks_already_centered=False) -> Any:
    """Place a generated model in the selected Z coordinate range."""
    if normalized_z_origin(values.get(Z_ORIGIN_MODE_KEY)) != Z_ORIGIN_CENTERED:
        return model
    if _origin_already_applied(model):
        return model
    return _centered_model(model, center_z_shift(model.grid_min, model.grid_max), chunks_already_centered)


def _origin_already_applied(model: Any) -> bool:
    profile = getattr(model, "profile", {})
    return profile.get(Z_ORIGIN_APPLIED_PROFILE_KEY) == Z_ORIGIN_CENTERED


def center_z_shift(grid_min, grid_max) -> float:
    lower = float(grid_min[Z_VECTOR_INDEX])
    upper = float(grid_max[Z_VECTOR_INDEX])
    return (lower + upper) * CENTER_SCALE


def _centered_model(model: Any, shift: float, chunks_already_centered: bool) -> Any:
    return replace(
        model,
        vertices=shift_mesh_vertices_z(model.vertices, shift),
        grid_min=_shift_bound(model.grid_min, shift),
        grid_max=_shift_bound(model.grid_max, shift),
        profile=_origin_profile(model.profile),
        description=_origin_description(model.description),
        wall_layer_parts=_shift_wall_parts(model.wall_layer_parts, shift),
        mesh_chunks=model.mesh_chunks if chunks_already_centered else _shift_chunks(model.mesh_chunks, shift),
        display_mesh=_shift_display_mesh(getattr(model, "display_mesh", None), shift),
        beam_preview_geometry=_shift_beam_geometry(model.beam_preview_geometry, shift),
    )


def shift_mesh_vertices_z(vertices: np.ndarray, shift: float) -> np.ndarray:
    shifted = np.asarray(vertices, dtype=np.float64).copy()
    if shifted.size:
        shifted[:, Z_VECTOR_INDEX] -= shift
    return shifted


def _shift_bound(bound: tuple[float, float, float], shift: float) -> tuple[float, float, float]:
    values = list(float(value) for value in bound)
    values[Z_VECTOR_INDEX] -= shift
    return tuple(values)


def _origin_profile(profile: dict[str, Any]) -> dict[str, Any]:
    return {**profile, Z_ORIGIN_APPLIED_PROFILE_KEY: Z_ORIGIN_CENTERED}


def _origin_description(description: str) -> str:
    return f"{description} | {Z_ORIGIN_DESCRIPTION}"


def _shift_chunks(chunks: tuple[MeshChunk, ...], shift: float) -> tuple[MeshChunk, ...]:
    if isinstance(chunks, DiskMeshChunks):
        shifted = DiskMeshChunks()
        for chunk in chunks:
            shifted.append(MeshChunk(shift_mesh_vertices_z(chunk.vertices, shift), chunk.faces))
        return shifted
    return tuple(MeshChunk(shift_mesh_vertices_z(chunk.vertices, shift), chunk.faces) for chunk in chunks)


def _shift_wall_parts(parts: dict | None, shift: float) -> dict | None:
    if parts is None:
        return None
    return {name: _shift_wall_part(part, shift) for name, part in parts.items()}


def _shift_wall_part(part: dict, shift: float) -> dict:
    shifted = dict(part)
    if "vertices" in shifted:
        shifted["vertices"] = shift_mesh_vertices_z(shifted["vertices"], shift)
    return shifted


def _shift_beam_geometry(geometry: object | None, shift: float) -> object | None:
    if not isinstance(geometry, BeamPreviewGeometry):
        return geometry
    return replace(
        geometry,
        centers=shift_mesh_vertices_z(geometry.centers, shift),
        nodes=shift_mesh_vertices_z(geometry.nodes, shift),
        bounds=_shift_beam_bounds(geometry.bounds, shift),
    )


def _shift_beam_bounds(bounds: tuple[float, ...], shift: float) -> tuple[float, ...]:
    values = list(float(value) for value in bounds)
    values[BEAM_Z_MIN_INDEX] -= shift
    values[BEAM_Z_MAX_INDEX] -= shift
    return tuple(values)


def _shift_display_mesh(chunk, shift):
    if chunk is None:
        return None
    return MeshChunk(shift_mesh_vertices_z(chunk.vertices, shift), chunk.faces)
