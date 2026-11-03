"""Parameters and local-frame helpers for advanced brick patterns."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from core.mesh_edge_incidence import unique_edge_counts


SURFACE_NORMAL_TOLERANCE = 1e-8
ADVANCED_BRICK_ANGLE_MIN = -180.0
ADVANCED_BRICK_ANGLE_MAX = 180.0
ADVANCED_BRICK_QUARTER_TURN = 90.0


@dataclass(frozen=True)
class AdvancedBrickPattern:
    """Describe one physical brick pattern without creating geometry."""

    width_mm: float
    height_mm: float
    joint_mm: float
    relief_mm: float
    kind: str = "brick"

    def horizontal_period_mm(self) -> float:
        """Return the repeating width of one brick and its joint."""
        return self.width_mm + self.joint_mm

    def vertical_period_mm(self) -> float:
        """Return the repeating height of one brick and its joint."""
        return self.height_mm + self.joint_mm


@dataclass(frozen=True)
class AdvancedBrickAlignment:
    """Describe a rotation applied to each patch-local brick frame."""

    angle_degrees: float = 0.0

    def frame_for(self, mesh, anchor_to_corner: bool = True):
        """Return a corner-anchored coordinate frame inferred from one patch."""
        surface_normal = _area_weighted_surface_normal(mesh)
        if np.linalg.norm(surface_normal) <= SURFACE_NORMAL_TOLERANCE:
            raise ValueError("Select one continuous feature surface, not multiple opposing walls.")
        surface_normal /= np.linalg.norm(surface_normal)
        if anchor_to_corner:
            center, axis_u, axis_v = _corner_frame(mesh, surface_normal)
        else:
            center, axis_u, axis_v = _smooth_patch_frame(mesh, surface_normal)
        angle = np.deg2rad(self.angle_degrees)
        rotated_u = axis_u * np.cos(angle) + axis_v * np.sin(angle)
        rotated_v = -axis_u * np.sin(angle) + axis_v * np.cos(angle)
        return surface_normal, rotated_u, rotated_v, center


def _corner_frame(mesh, normal):
    """Infer a deterministic local frame from one real boundary corner."""
    points = np.asarray(mesh.points, dtype=float)
    edges = _frame_edges(mesh)
    origin_id = _corner_vertex(points, edges)
    incident = edges[np.any(edges == origin_id, axis=1)]
    axis_u = _primary_edge_vector(points, origin_id, incident, normal)
    axis_v = _oriented_secondary_axis(points, origin_id, incident, normal, axis_u)
    return points[origin_id].copy(), axis_u, axis_v


def _smooth_patch_frame(mesh, normal):
    """Infer a stable tangent frame for a curved patch without a true corner."""
    center = np.asarray(mesh.points.mean(axis=0), dtype=float)
    bases = np.eye(3, dtype=float)
    reference = bases[int(np.argmin(np.abs(bases @ normal)))]
    axis_u = _project_to_plane(reference, normal)
    return center, axis_u, np.cross(normal, axis_u)


def _project_to_plane(vector, normal):
    """Normalize a vector after projecting it into the patch tangent plane."""
    projected = vector - normal * np.dot(vector, normal)
    if np.linalg.norm(projected) <= SURFACE_NORMAL_TOLERANCE:
        raise ValueError("The selected surface has no stable local tangent direction.")
    return projected / np.linalg.norm(projected)


def _frame_edges(mesh):
    """Return boundary edges, falling back to mesh edges for a closed patch."""
    faces = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    directed = np.vstack((faces[:, (0, 1)], faces[:, (1, 2)], faces[:, (2, 0)]))
    edges, counts = unique_edge_counts(directed)
    boundary = edges[counts == 1]
    return boundary if len(boundary) else edges


def _corner_vertex(points, edges) -> int:
    """Choose a stable real corner independent of triangle ordering."""
    vertex_ids = np.unique(edges)
    return int(min(vertex_ids, key=lambda index: tuple(points[index])))


def _primary_edge_vector(points, origin_id, incident, normal):
    """Use the longest incident boundary edge as the local horizontal axis."""
    vectors = np.asarray([points[_other_vertex(edge, origin_id)] - points[origin_id] for edge in incident])
    vectors -= np.outer(vectors @ normal, normal)
    usable = vectors[np.linalg.norm(vectors, axis=1) > SURFACE_NORMAL_TOLERANCE]
    if not len(usable):
        raise ValueError("The selected surface has no usable local boundary edge.")
    longest = usable[int(np.argmax(np.linalg.norm(usable, axis=1)))]
    return longest / np.linalg.norm(longest)


def _oriented_secondary_axis(points, origin_id, incident, normal, axis_u):
    """Point the local vertical axis toward the second boundary direction."""
    axis_v = np.cross(normal, axis_u)
    vectors = [points[_other_vertex(edge, origin_id)] - points[origin_id] for edge in incident]
    secondary = max(vectors, key=lambda vector: abs(float(np.dot(vector, axis_v))))
    return -axis_v if np.dot(secondary, axis_v) < 0.0 else axis_v


def _other_vertex(edge, origin_id) -> int:
    """Return the endpoint opposite the selected corner."""
    return int(edge[1] if int(edge[0]) == origin_id else edge[0])


def _area_weighted_surface_normal(mesh):
    faces = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    points = np.asarray(mesh.points, dtype=float)[faces]
    areas = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
    return np.average(np.asarray(mesh.face_normals, dtype=float), axis=0, weights=areas)


def rotated_advanced_brick_angle(angle_degrees: float, direction: int) -> float:
    """Return a signed quarter-turn inside the supported UI range."""
    rotated = float(angle_degrees) + direction * ADVANCED_BRICK_QUARTER_TURN
    if rotated > ADVANCED_BRICK_ANGLE_MAX:
        return rotated - 360.0
    if rotated < ADVANCED_BRICK_ANGLE_MIN:
        return rotated + 360.0
    return rotated
