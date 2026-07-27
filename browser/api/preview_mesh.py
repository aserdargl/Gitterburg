from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from browser.api.mesh_topology import MeshTopology
from browser.api.mesh_orientation import outward_faces
from browser.api.preview_scalar_values import scalar_label, scalar_values_for_vertices
from services.mesh_representation import SURFACE_MESH, TETRAHEDRAL_VOLUME
from services.tetrahedral_mesh_arrays import tetrahedral_mesh_arrays

MeshTopologyAnalyzer = Callable[[np.ndarray, np.ndarray], MeshTopology]


@dataclass(frozen=True)
class PreviewMesh:
    """Serializable triangle mesh returned to the browser viewport."""

    vertices: np.ndarray
    indices: np.ndarray
    metrics: dict[str, float]
    title: str
    compute_backend: str
    is_solid: bool
    is_watertight: bool
    is_manifold: bool
    body_count: int
    gradient_values: np.ndarray
    gradient_label: str
    field_values: np.ndarray
    field_label: str
    volume_vertices: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.float32))
    tetrahedra: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.uint32))
    mesh_representation: str = SURFACE_MESH


def preview_mesh_from_model(model: object, analyzer: MeshTopologyAnalyzer) -> PreviewMesh:
    """Convert the shared generated model into a compact web mesh."""
    vertices = np.asarray(getattr(model, "vertices"), dtype=np.float32).reshape(-1, 3)
    faces = np.asarray(getattr(model, "faces"), dtype=np.int32).reshape(-1, 3)
    topology = analyzer(vertices, faces)
    faces = outward_faces(vertices, faces) if topology.is_solid else faces
    volume_vertices, tetrahedra = _volume_arrays(model)
    return _preview_mesh(model, vertices, faces, topology, volume_vertices, tetrahedra)


def _preview_mesh(model, vertices, faces, topology, volume_vertices, tetrahedra):
    return PreviewMesh(
        *_surface_arguments(model, vertices, faces, topology),
        *_scalar_arguments(model),
        volume_vertices, tetrahedra, _representation(tetrahedra),
    )


def _surface_arguments(model, vertices, faces, topology) -> tuple:
    return (
        vertices.reshape(-1),
        faces.reshape(-1).astype(np.uint32, copy=False),
        _metrics(model),
        str(getattr(model, "title", "Preview")),
        str(getattr(model, "profile", {}).get("field_backend", "CPU")),
        topology.is_solid,
        topology.is_watertight,
        topology.is_manifold,
        topology.body_count,
    )


def _scalar_arguments(model) -> tuple:
    return (
        scalar_values_for_vertices(model, "visualization_field"),
        scalar_label(model, "visualization_label", "Gradient"),
        scalar_values_for_vertices(model, "field_view_field"),
        scalar_label(model, "field_view_label", "Field"),
    )


def _representation(tetrahedra: np.ndarray) -> str:
    return TETRAHEDRAL_VOLUME if tetrahedra.size else SURFACE_MESH


def _volume_arrays(model: object) -> tuple[np.ndarray, np.ndarray]:
    result = tetrahedral_mesh_arrays(getattr(model, "volume_mesh", None))
    if not result.is_success or result.value is None:
        return np.empty(0, dtype=np.float32), np.empty(0, dtype=np.uint32)
    points, cells = result.value
    return points.reshape(-1), cells.reshape(-1)


def _metrics(model: object) -> dict[str, float]:
    stats = getattr(model, "stats")
    profile = getattr(model, "profile", {})
    return {
        "relativeDensity": float(getattr(stats, "relative_density")),
        "porosity": float(getattr(stats, "porosity")),
        "solidVolume": float(getattr(stats, "solid_volume")),
        "surfaceArea": float(getattr(stats, "surface_area")),
        "requestedMeshSize": float(profile.get("resolution_requested_spacing_mm", 0.0)),
        "appliedMeshSize": float(profile.get("resolution_applied_spacing_mm", 0.0)),
        "resolutionLimited": float(profile.get("resolution_budget_limited", 0.0)),
        "tetrahedronCount": _tetrahedron_count(model),
    }


def _tetrahedron_count(model: object) -> float:
    volume_mesh = getattr(model, "volume_mesh", None)
    return float(volume_mesh.n_cells) if volume_mesh is not None else 0.0
