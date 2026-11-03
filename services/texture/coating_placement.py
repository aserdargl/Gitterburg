"""Deterministic physical grids projected onto selected triangle charts."""

import numpy as np

from services.result import Result


MAX_COATING_INSTANCES = 1500
MAX_GRID_CANDIDATES = 200_000
BARYCENTRIC_TOLERANCE = 1e-8


def coating_frames(surface, pitch_mm, rotation_degrees=0.0):
    """Return surface anchors and rotated tangent frames, including curved faces."""
    pitch_mm = np.broadcast_to(np.asarray(pitch_mm, dtype=float), (2,))
    if not np.isfinite(pitch_mm).all() or np.any(pitch_mm <= 0):
        return Result.fail("Coating spacing must be positive and finite.")
    faces = np.asarray(surface.faces).reshape(-1, 4)[:, 1:]
    normals = np.asarray(surface.face_normals)
    charts = np.argmax(np.abs(normals), axis=1)
    frames, anchors = [], set()
    angle = np.deg2rad(rotation_degrees)
    for axis in range(3):
        for sign in (-1, 1):
            indices = np.flatnonzero((charts == axis) & (normals[:, axis] * sign > 0))
            normal = np.eye(3)[axis] * sign
            u = np.eye(3)[(axis + 1) % 3]
            v = np.cross(normal, u)
            u, v = u * np.cos(angle) + v * np.sin(angle), -u * np.sin(angle) + v * np.cos(angle)
            for index in indices:
                result = _triangle_anchors(surface.points[faces[index]], u, v, pitch_mm)
                if not result.is_success:
                    return result
                for anchor in result.value:
                    key = tuple(np.round(anchor / (pitch_mm.min() * 1e-6)).astype(np.int64))
                    if key in anchors:
                        continue
                    anchors.add(key)
                    local_normal = normals[index]
                    tangent = u - np.dot(u, local_normal) * local_normal
                    tangent /= np.linalg.norm(tangent)
                    frames.append((anchor, tangent, np.cross(local_normal, tangent), local_normal))
                    if len(frames) > MAX_COATING_INSTANCES:
                        return Result.fail("Too many coating elements. Increase size or gap.")
    if not frames:
        return Result.fail("No elements fit the selection. Reduce size or gap.")
    return Result.ok(frames)


def _triangle_anchors(triangle, u, v, pitch):
    uv = np.column_stack((triangle @ u, triangle @ v))
    lower = np.ceil(uv.min(axis=0) / pitch - 0.5).astype(int)
    upper = np.floor(uv.max(axis=0) / pitch - 0.5).astype(int)
    counts = np.maximum(upper - lower + 1, 0)
    if int(counts[0]) * int(counts[1]) > MAX_GRID_CANDIDATES:
        return Result.fail("Coating grid is too dense. Increase size or gap.")
    x, y = np.meshgrid(np.arange(lower[0], upper[0] + 1), np.arange(lower[1], upper[1] + 1))
    samples = (np.column_stack((x.ravel(), y.ravel())) + 0.5) * pitch
    weights = np.linalg.solve(np.column_stack((uv[1] - uv[0], uv[2] - uv[0])), (samples - uv[0]).T).T
    weights = np.column_stack((1.0 - weights.sum(axis=1), weights))
    inside = np.all(weights >= -BARYCENTRIC_TOLERANCE, axis=1)
    return Result.ok(weights[inside] @ triangle)
