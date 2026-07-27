from __future__ import annotations

from dataclasses import dataclass

from services.mesh_chunk import MeshChunk


@dataclass(frozen=True)
class MeshChunkProgress:
    """One completed XYZ brick ready for incremental viewport rendering."""

    generation_index: int
    generation_total: int
    chunk: MeshChunk
    model_bounds: tuple[float, float, float, float, float, float]
