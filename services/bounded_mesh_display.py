"""Exact completed geometry and bounded transient progress previews."""

import numpy as np

from services.disk_mesh_chunks import DiskMeshChunks
from services.mesh_chunk import MeshChunk
from services.model_mesh_parts import iter_model_mesh_parts

DISPLAY_FACE_BUDGET = 200_000


def sampled_progress_chunk(chunk: MeshChunk, face_budget: int) -> MeshChunk:
    """Sample transient progress with work bounded by budget, not block size.

    Quadric decimation of production blocks can take minutes on the GUI thread.
    Progress needs only a bounded indication of occupied space; the completed
    viewport uses every production face once generation completes.
    """
    count = min(max(0, int(face_budget)), len(chunk.faces))
    if not count:
        return MeshChunk(np.empty((0, 3), np.float32), np.empty((0, 3), np.int32))
    indices = np.linspace(0, len(chunk.faces) - 1, count, dtype=np.int64)
    vertices, inverse = np.unique(chunk.faces[indices], return_inverse=True)
    return MeshChunk(np.array(chunk.vertices[vertices]), inverse.reshape(-1, 3).astype(np.int32))


def iter_display_mesh_parts(model):
    """Display every production face, owning arrays borrowed by VTK actors."""
    chunks = getattr(model, "mesh_chunks", ())
    if not isinstance(chunks, DiskMeshChunks):
        yield from iter_model_mesh_parts(model)
        return
    for chunk in chunks:
        # Actors may outlive materialization or explicit closure of disk blocks.
        yield MeshChunk(np.array(chunk.vertices), np.array(chunk.faces))
