"""Central topology analysis for browser preview and export meshes."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from browser.api.mesh_topology_constants import (
    MIN_SOLID_VOLUME_MM3,
    RELATIVE_SOLID_VOLUME_TOLERANCE,
)
from core.rust_backend import RustGridBackend

_RUST_MESH_BACKEND = RustGridBackend()


@dataclass(frozen=True)
class MeshTopology:
    """Describe whether a triangle mesh bounds one or more real volumes."""

    is_watertight: bool
    is_manifold: bool
    has_volume: bool
    body_count: int

    @property
    def is_solid(self) -> bool:
        """Return whether the mesh is a closed, consistently oriented volume."""
        return self.is_watertight and self.is_manifold and self.has_volume


def analyze_mesh_topology(vertices: np.ndarray, faces: np.ndarray) -> MeshTopology:
    """Measure physical solid validity from mesh topology, not UI metadata."""
    rust_result = _RUST_MESH_BACKEND.analyze_mesh_topology(
        vertices,
        faces,
        MIN_SOLID_VOLUME_MM3,
        RELATIVE_SOLID_VOLUME_TOLERANCE,
    )
    if rust_result is not None:
        return MeshTopology(*rust_result)
    return _analyze_mesh_topology_trimesh(vertices, faces)


def _analyze_mesh_topology_trimesh(vertices: np.ndarray, faces: np.ndarray) -> MeshTopology:
    """Preserve the trimesh topology fallback."""
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=True, validate=True)
    watertight = bool(mesh.is_watertight)
    manifold = watertight and bool(mesh.is_winding_consistent)
    has_volume = manifold and _has_volume(mesh)
    return MeshTopology(watertight, manifold, has_volume, int(mesh.body_count))


def _has_volume(mesh: trimesh.Trimesh) -> bool:
    return abs(float(mesh.volume)) > _volume_tolerance(mesh.extents)


def _volume_tolerance(extents: np.ndarray) -> float:
    scale_volume = abs(float(np.prod(np.asarray(extents, dtype=np.float64))))
    relative_tolerance = scale_volume * RELATIVE_SOLID_VOLUME_TOLERANCE
    return max(MIN_SOLID_VOLUME_MM3, relative_tolerance)
