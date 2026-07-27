from __future__ import annotations

import numpy as np

from core.analysis import MeshStats
from core.rust_backend import RustGridBackend
from services.mesh_chunk import MeshChunk
from services.model_partition_plan import ModelPartitionPlan

_RUST_MESH_BACKEND = RustGridBackend()


def combine_mesh_chunks(chunks: list[MeshChunk]) -> MeshChunk | None:
    """Combine ordered mesh chunks into one indexed mesh."""
    if not chunks:
        return None
    vertices = np.concatenate([chunk.vertices for chunk in chunks])
    return MeshChunk(vertices, offset_chunk_faces(chunks))


def offset_chunk_faces(chunks: list[MeshChunk]) -> np.ndarray:
    """Offset ordered chunk faces into one vertex index space."""
    parts: list[np.ndarray] = []
    offset = 0
    for chunk in chunks:
        parts.append(chunk.faces + offset)
        offset += len(chunk.vertices)
    return np.concatenate(parts)


def surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    """Calculate triangle surface area using float64 accumulation."""
    native = _RUST_MESH_BACKEND.calculate_surface_area(vertices, faces)
    if native is not None:
        return native
    return _numpy_surface_area(vertices, faces)


def _numpy_surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    cross = np.cross(a, b)
    squared = np.sum(cross.astype(np.float64) ** 2, axis=1)
    return float(np.sum(0.5 * np.sqrt(squared)))


def mesh_stats(
    solid_count: int,
    total_valid: int,
    surface_area_value: float,
    plan: ModelPartitionPlan,
) -> MeshStats:
    """Build physical mesh statistics for a partition plan."""
    porosity = 1.0 - (solid_count / total_valid) if total_valid else 1.0
    voxel_volume = _voxel_volume(plan)
    return MeshStats(
        relative_density=1.0 - porosity,
        porosity=porosity,
        solid_volume=solid_count * voxel_volume,
        surface_area=surface_area_value,
    )


def _voxel_volume(plan: ModelPartitionPlan) -> float:
    return float(np.prod([
        cell_size * dimension / point_count
        for cell_size, dimension, point_count
        in zip(plan.cell_size, plan.dims, plan.point_counts)
    ]))
