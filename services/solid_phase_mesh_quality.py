from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from services.model_entities import GeneratedModel
from services.result import Result
from services.solid_phase_mesh_quality_constants import (
    SOLID_PHASE_AREA_EPSILON,
    SOLID_PHASE_EMPTY_MESSAGE,
    SOLID_PHASE_OPEN_MESSAGE_TEMPLATE,
    SOLID_PHASE_PROFILE_DEGENERATE_FACES_KEY,
    SOLID_PHASE_PROFILE_NON_MANIFOLD_EDGES_KEY,
    SOLID_PHASE_PROFILE_OPEN_EDGES_KEY,
    SOLID_PHASE_PROFILE_READY_KEY,
)


@dataclass(frozen=True)
class SolidPhaseMeshStats:
    """Quality metrics for the material-phase surface mesh."""

    open_edges: int
    non_manifold_edges: int
    degenerate_faces: int
    vertices: int
    faces: int


@dataclass(frozen=True)
class SolidPhaseMeshResult:
    """Prepared Solid Phase model and its quality metrics."""

    model: GeneratedModel
    stats: SolidPhaseMeshStats


def prepare_solid_phase_model(model: GeneratedModel) -> Result[SolidPhaseMeshResult]:
    """Return a cleaned model when the material phase is closed and manifold."""
    vertices, faces, degenerate_faces = _clean_mesh_arrays(model.vertices, model.faces)
    stats = _solid_phase_stats(vertices, faces, degenerate_faces)
    if stats.faces <= 0 or stats.vertices <= 0:
        return Result.fail(SOLID_PHASE_EMPTY_MESSAGE)
    if stats.open_edges or stats.non_manifold_edges:
        return Result.fail(_open_mesh_message(stats))
    return Result.ok(SolidPhaseMeshResult(_model_with_solid_phase(model, vertices, faces, stats), stats))


def _clean_mesh_arrays(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    clean_vertices = np.asarray(vertices, dtype=np.float32)
    clean_faces = np.asarray(faces, dtype=np.int32).reshape(-1, 3)
    face_count = int(len(clean_faces))
    clean_vertices, clean_faces = _merge_duplicate_vertices(clean_vertices, clean_faces)
    clean_faces = _non_degenerate_faces(clean_vertices, clean_faces)
    vertices, faces = _remove_unreferenced_vertices(clean_vertices, clean_faces)
    return vertices, faces, face_count - int(len(faces))


def _merge_duplicate_vertices(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if vertices.size == 0 or faces.size == 0:
        return vertices.reshape(-1, 3), faces.reshape(-1, 3)
    unique_vertices, inverse = np.unique(vertices, axis=0, return_inverse=True)
    return unique_vertices.astype(np.float32, copy=False), inverse[faces].astype(np.int32, copy=False)


def _remove_unreferenced_vertices(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if faces.size == 0:
        return vertices[:0].reshape(-1, 3), faces.reshape(-1, 3)
    used, inverse = np.unique(faces.reshape(-1), return_inverse=True)
    return vertices[used].astype(np.float32, copy=False), inverse.reshape(-1, 3).astype(np.int32, copy=False)


def _non_degenerate_faces(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    if faces.size == 0:
        return faces.reshape(-1, 3)
    distinct = np.logical_and.reduce((faces[:, 0] != faces[:, 1], faces[:, 1] != faces[:, 2], faces[:, 0] != faces[:, 2]))
    areas = _face_double_areas(vertices, faces)
    return faces[np.logical_and(distinct, areas > SOLID_PHASE_AREA_EPSILON)]


def _face_double_areas(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    return np.linalg.norm(np.cross(edge_a, edge_b), axis=1)


def _solid_phase_stats(vertices: np.ndarray, faces: np.ndarray, degenerate_faces: int) -> SolidPhaseMeshStats:
    edge_counts = _edge_counts(faces)
    open_edges = int(np.count_nonzero(edge_counts == 1))
    non_manifold_edges = int(np.count_nonzero(edge_counts > 2))
    return SolidPhaseMeshStats(open_edges, non_manifold_edges, degenerate_faces, int(len(vertices)), int(len(faces)))


def _edge_counts(faces: np.ndarray) -> np.ndarray:
    if faces.size == 0:
        return np.empty(0, dtype=np.int32)
    edges = np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    edges = np.sort(edges, axis=1)
    return np.unique(edges, axis=0, return_counts=True)[1]


def _model_with_solid_phase(
    model: GeneratedModel, vertices: np.ndarray, faces: np.ndarray, stats: SolidPhaseMeshStats
) -> GeneratedModel:
    profile = dict(model.profile)
    profile.update(_profile_values(stats))
    return replace(model, vertices=vertices, faces=faces, profile=profile)


def _profile_values(stats: SolidPhaseMeshStats) -> dict[str, float]:
    return {
        SOLID_PHASE_PROFILE_READY_KEY: 1.0,
        SOLID_PHASE_PROFILE_OPEN_EDGES_KEY: float(stats.open_edges),
        SOLID_PHASE_PROFILE_NON_MANIFOLD_EDGES_KEY: float(stats.non_manifold_edges),
        SOLID_PHASE_PROFILE_DEGENERATE_FACES_KEY: float(stats.degenerate_faces),
    }


def _open_mesh_message(stats: SolidPhaseMeshStats) -> str:
    return SOLID_PHASE_OPEN_MESSAGE_TEMPLATE.format(
        open_edges=stats.open_edges,
        non_manifold_edges=stats.non_manifold_edges,
    )
