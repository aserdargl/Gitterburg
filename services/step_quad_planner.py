"""Pair adjacent triangles only when their convex projected quad is bounded."""

import numpy as np

from services.step_quad_constants import QUAD_CANDIDATE_BATCH_SIZE, QUAD_MAX_DISTANCE_MM, QUAD_MIN_NORMAL_DOT
from services.step_quad_plan import StepQuadPlan


def plan_step_quads(mesh, tolerance_mm=QUAD_MAX_DISTANCE_MM) -> StepQuadPlan:
    """Preserve all input faces and pair only smooth, convex, bounded neighbours."""
    candidates = _candidates(mesh, tolerance_mm)
    used = np.zeros(len(mesh.faces), dtype=bool)
    quads, bounds = [], []
    for pairs, polygons, distances in candidates:
        for index in np.argsort(distances, kind="stable"):
            pair = pairs[index]
            if not used[pair].any():
                used[pair] = True
                quads.append(polygons[index])
                bounds.append(distances[index])
    return StepQuadPlan(np.asarray(quads, dtype=np.int64).reshape(-1, 4),
                        mesh.faces[~used], np.asarray(bounds, dtype=float))


def _candidates(mesh, tolerance):
    pairs, edges = mesh.face_adjacency, mesh.face_adjacency_edges
    for start in range(0, len(pairs), QUAD_CANDIDATE_BATCH_SIZE):
        selected = pairs[start:start + QUAD_CANDIDATE_BATCH_SIZE]
        shared = edges[start:start + QUAD_CANDIDATE_BATCH_SIZE]
        smooth = np.einsum("ij,ij->i", mesh.face_normals[selected[:, 0]], mesh.face_normals[selected[:, 1]])
        selected, shared = selected[smooth >= QUAD_MIN_NORMAL_DOT], shared[smooth >= QUAD_MIN_NORMAL_DOT]
        if not len(selected):
            continue
        quads = _oriented_quads(mesh.faces, selected, shared)
        convex, bounds = quad_distance_envelopes(mesh.vertices[quads])
        valid = convex & (bounds <= tolerance)
        yield selected[valid], quads[valid], bounds[valid]


def _oriented_quads(faces, pairs, shared):
    first, second = faces[pairs[:, 0]], faces[pairs[:, 1]]
    outside = (first != shared[:, :1]) & (first != shared[:, 1:])
    pivot = np.argmax(outside, axis=1)
    opposite = (second != shared[:, :1]) & (second != shared[:, 1:])
    other = second[np.arange(len(pairs)), np.argmax(opposite, axis=1)]
    rows = np.arange(len(first))
    return np.column_stack((first[rows, pivot], first[rows, (pivot + 1) % 3], other,
                            first[rows, (pivot + 2) % 3]))


def quad_distance_envelopes(points):
    """Bound both graph surfaces by vertex height range over a strictly convex chart."""
    centered = points - points.mean(axis=1, keepdims=True)
    _, _, frames = np.linalg.svd(centered, full_matrices=False)
    normals = frames[:, -1]
    heights = np.einsum("nki,ni->nk", centered, normals)
    projected = centered - heights[..., None] * normals[:, None]
    edges = np.roll(projected, -1, axis=1) - projected
    turns = np.einsum("nki,ni->nk", np.cross(edges, np.roll(edges, -1, axis=1)), normals)
    convex = np.all(turns > 0, axis=1) | np.all(turns < 0, axis=1)
    return convex, np.ptp(heights, axis=1)

