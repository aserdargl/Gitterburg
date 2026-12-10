"""Validate accelerated surface batches before streamed accumulation."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np

from services.mesh_chunk import MeshChunk
from services.mesh_edge_manifold import has_nonmanifold_edges
from services.streamed_mesh_geometry import offset_chunk_faces
from services.streamed_mesh_stitcher import stitch_streamed_mesh
from services.surface_compute_backend import SurfaceComputeBackend


def minimum_plan_spacing(plan: Any) -> float:
    """Return the smallest positive grid step of a partition plan."""
    spacings = (
        abs(float(axis[1] - axis[0]))
        for axis in (plan.x_mm, plan.y_mm, plan.z_mm)
        if len(axis) > 1
    )
    return min(spacings, default=1.0)


def surface_batch_fell_back(backend, results, plan) -> bool:
    """Return whether a surface-backend batch must be recomputed on the CPU."""
    return (
        isinstance(backend, SurfaceComputeBackend)
        and (
            any(not result.used_accelerator for result in results)
            or gpu_batch_is_nonmanifold(results, plan)
        )
    )


def gpu_batch_is_nonmanifold(results, plan) -> bool:
    """Return whether the stitched accelerated batch has non-manifold edges."""
    if len(results) < 2:
        return False
    chunks = tuple(result_chunk(result) for result in results)
    populated = tuple(chunk for chunk in chunks if chunk is not None)
    if not populated:
        return False
    vertices = np.concatenate(tuple(chunk.vertices for chunk in populated))
    faces = offset_chunk_faces(list(populated))
    vertices, faces = stitch_streamed_mesh(
        vertices, faces, minimum_plan_spacing(plan),
    )
    return has_nonmanifold_edges(faces)


def result_chunk(result) -> MeshChunk | None:
    """Return the mesh chunk carried by a chunked or full partition result."""
    if hasattr(result, "chunk"):
        return result.chunk
    if len(result.faces) == 0:
        return None
    return MeshChunk(result.vertices, result.faces)


def force_cpu_results(results):
    """Mark recomputed partition results as produced without an accelerator."""
    return tuple(
        replace(result, used_accelerator=False)
        for result in results
    )
