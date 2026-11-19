from __future__ import annotations

from collections.abc import Sequence

from dataclasses import dataclass

import numpy as np

from core.analysis import MeshStats
from services.gradient_density_field import CoordinateBounds, GradientAxis
from services.mesh_chunk import MeshChunk


@dataclass(frozen=True)
class MeshAccumulation:
    """Complete streamed mesh accumulation result."""

    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    field_view: np.ndarray
    compute_backend: str
    mesh_chunks: Sequence[MeshChunk]
    display_mesh: MeshChunk | None = None
    tpms_support_section: np.ndarray | None = None


@dataclass(frozen=True)
class GradientSamples:
    """Sampled gradient values and their coordinate contract."""

    values: np.ndarray
    axes: tuple[GradientAxis, ...]
    bounds: CoordinateBounds


@dataclass
class GradientSampleAccumulator:
    """Mutable accumulation state for streamed gradient samples."""

    samples: list[np.ndarray]
    bounds: CoordinateBounds
    axes: tuple[GradientAxis, ...] = ()


@dataclass
class FullMeshAccumulator:
    """Mutable state for a materialized streamed mesh."""

    vertices: list[np.ndarray]
    faces: list[np.ndarray]
    field_view: np.ndarray
    vertex_offset: int = 0
    solid_count: int = 0
    total_valid: int = 0
    accelerator_fallback: bool = False
    tpms_support_section: np.ndarray | None = None


@dataclass(frozen=True)
class FullPartitionResult:
    """Mesh and sampled field produced by one full partition."""

    vertices: np.ndarray
    faces: np.ndarray
    field_sample: np.ndarray | None
    output_indices: tuple[np.ndarray, np.ndarray, np.ndarray]
    solid_count: int
    total_valid: int
    used_accelerator: bool
    tpms_support_section: np.ndarray | None = None


@dataclass
class ChunkAccumulator:
    """Mutable state for retained streamed mesh chunks."""

    chunks: list[MeshChunk]
    pending_chunks: list[MeshChunk]
    field_view: np.ndarray
    solid_count: int = 0
    total_valid: int = 0
    surface_area: float = 0.0
    accelerator_fallback: bool = False
    tpms_support_section: np.ndarray | None = None


@dataclass(frozen=True)
class ChunkedPartition:
    """Mesh chunk and field sample produced by one partition."""

    chunk: MeshChunk | None
    field_sample: np.ndarray | None
    output_indices: tuple[np.ndarray, np.ndarray, np.ndarray]
    solid_count: int
    total_valid: int
    used_accelerator: bool
    signed_sample: np.ndarray | None = None
    boundary_sample: np.ndarray | None = None
    tpms_support_section: np.ndarray | None = None

