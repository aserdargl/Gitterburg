from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import numpy as np

from core.analysis import weld_vertices
from core.mesh_extraction_constants import STREAMED_VERTEX_WELD_DECIMALS
from services.mesh_chunk import MeshChunk
from services.disk_mesh_chunks import DiskMeshChunks
from services.mesh_chunk_constants import (
    MESH_CHUNK_DEFAULT_SPACING_MM,
    MESH_CHUNK_VECTOR_SIZE,
)
from services.streamed_mesh_stitcher import stitch_streamed_mesh

PRECISE_VERTEX_WELD_DECIMALS = 12
PRECISE_VERTEX_WELD_TOLERANCE_MM = 1e-12


def iter_model_mesh_parts(model: Any) -> Iterator[MeshChunk]:
    """Yield stored mesh chunks, or the model's conventional single mesh."""
    chunks = getattr(model, "mesh_chunks", ()) or ()
    if chunks:
        yield from chunks
        return
    vertices = np.asarray(model.vertices)
    faces = np.asarray(model.faces, dtype=np.int32)
    if len(vertices) and len(faces):
        yield MeshChunk(vertices, faces)


def model_uses_mesh_chunks(model: Any) -> bool:
    """Return whether a model retains independently renderable mesh parts."""
    return bool(getattr(model, "mesh_chunks", ()))


def model_mesh_bounds(model):
    lower,upper=np.full(3,np.inf),np.full(3,-np.inf)
    for part in iter_model_mesh_parts(model):
        if len(part.vertices):
            lower=np.minimum(lower,part.vertices.min(axis=0))
            upper=np.maximum(upper,part.vertices.max(axis=0))
    return (lower,upper) if np.isfinite(lower).all() else (np.asarray(model.grid_min),np.asarray(model.grid_max))


def translate_model_mesh(model,offset):
    offset=np.asarray(offset,dtype=np.float64)
    if model_uses_mesh_chunks(model):
        shifted=DiskMeshChunks()
        try:
            for part in iter_model_mesh_parts(model):
                shifted.append(MeshChunk(np.asarray(part.vertices,np.float64)+offset,part.faces))
            model.mesh_chunks=shifted
        except BaseException:
            shifted.close()
            raise
    else:
        model.vertices=np.asarray(model.vertices)+offset
    model.grid_min=tuple(np.asarray(model.grid_min)+offset)
    model.grid_max=tuple(np.asarray(model.grid_max)+offset)


def materialize_model_mesh(model: Any) -> tuple[np.ndarray, np.ndarray]:
    """Consolidate model chunks only when an operation requires one mesh."""
    precise = isinstance(getattr(model, "mesh_chunks", None), DiskMeshChunks)
    chunks = tuple(iter_model_mesh_parts(model))
    if not model_uses_mesh_chunks(model):
        return _stored_arrays(model)
    vertices = np.concatenate([chunk.vertices for chunk in chunks])
    faces = _offset_faces(chunks)
    setattr(model, "mesh_chunks", ())
    del chunks
    decimals = PRECISE_VERTEX_WELD_DECIMALS if precise else STREAMED_VERTEX_WELD_DECIMALS
    vertices, faces = weld_vertices(vertices, faces, decimals)
    tolerance = PRECISE_VERTEX_WELD_TOLERANCE_MM if precise else None
    vertices, faces = stitch_streamed_mesh(vertices, faces, _mesh_spacing(model), tolerance_mm=tolerance)
    setattr(model, "vertices", vertices)
    setattr(model, "faces", faces)
    return vertices, faces


def _stored_arrays(model: Any) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.asarray(model.vertices),
        np.asarray(model.faces, dtype=np.int32),
    )


def _offset_faces(chunks: tuple[MeshChunk, ...]) -> np.ndarray:
    offset = 0
    parts: list[np.ndarray] = []
    for chunk in chunks:
        parts.append(np.asarray(chunk.faces, dtype=np.int32) + offset)
        offset += len(chunk.vertices)
    return np.concatenate(parts) if parts else np.empty((0, MESH_CHUNK_VECTOR_SIZE), dtype=np.int32)


def _mesh_spacing(model: Any) -> float:
    profile = getattr(model, "profile", {})
    return float(profile.get("resolution_applied_spacing_mm", MESH_CHUNK_DEFAULT_SPACING_MM))
