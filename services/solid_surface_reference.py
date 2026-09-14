"""Build immutable support references from analytic planes or mesh faces."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from services.result import Result
from services.solid_primitive_constants import (
    SOLID_SURFACE_SELECTED,
    SOLID_SURFACE_XY,
    SOLID_SURFACE_XZ,
    SOLID_SURFACE_YZ,
)

_MIN_VECTOR_LENGTH = 1.0e-9


@dataclass(frozen=True)
class SolidSurfaceReference:
    """Describe the origin and orthonormal frame of one support surface."""

    surface: str
    origin: tuple[float, float, float]
    normal: tuple[float, float, float]
    x_axis: tuple[float, float, float]


def plane_surface_reference(surface: str) -> SolidSurfaceReference:
    """Return the canonical local frame for a global construction plane."""
    frames = {
        SOLID_SURFACE_XY: ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
        SOLID_SURFACE_YZ: ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
        SOLID_SURFACE_XZ: ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0)),
    }
    normal, x_axis = frames[surface]
    return SolidSurfaceReference(surface, (0.0, 0.0, 0.0), normal, x_axis)


def mesh_surface_reference(mesh, cell_id: int, point) -> Result[SolidSurfaceReference]:
    """Return a stable tangent frame from one picked triangle or polygon."""
    try:
        vertices = np.asarray(mesh.get_cell(int(cell_id)).points, dtype=float)
        origin = _vector(point)
        normal = _surface_normal(vertices)
        x_axis = _surface_x_axis(vertices, normal)
        return Result.ok(_reference(origin, normal, x_axis))
    except (AttributeError, IndexError, TypeError, ValueError) as exc:
        return Result.fail(f"Selected surface is invalid: {exc}")


def solid_with_surface_reference(spec, reference: SolidSurfaceReference):
    """Return a Solid specification placed on the supplied support frame."""
    return spec.updated(
        surface=reference.surface,
        support_origin=reference.origin,
        support_normal=reference.normal,
        support_x_axis=reference.x_axis,
        support_selected=reference.surface == SOLID_SURFACE_SELECTED,
    )


def surface_reference_toward_view(
    reference: SolidSurfaceReference, view_position,
) -> SolidSurfaceReference:
    """Orient a picked support normal toward the visible side of the surface."""
    view_direction = _vector(view_position) - np.asarray(reference.origin, dtype=float)
    normal = np.asarray(reference.normal, dtype=float)
    if float(np.dot(normal, view_direction)) >= 0.0:
        return reference
    return SolidSurfaceReference(
        reference.surface, reference.origin,
        tuple(float(-value) for value in normal), reference.x_axis,
    )


def _surface_normal(vertices: np.ndarray) -> np.ndarray:
    if len(vertices) < 3:
        raise ValueError("at least three face points are required")
    for index in range(1, len(vertices) - 1):
        normal = np.cross(vertices[index] - vertices[0], vertices[index + 1] - vertices[0])
        if np.linalg.norm(normal) > _MIN_VECTOR_LENGTH:
            return _normalized(normal)
    raise ValueError("the selected face has no usable normal")


def _surface_x_axis(vertices: np.ndarray, normal: np.ndarray) -> np.ndarray:
    edges = np.roll(vertices, -1, axis=0) - vertices
    edge = edges[int(np.argmax(np.linalg.norm(edges, axis=1)))]
    projected = edge - np.dot(edge, normal) * normal
    if np.linalg.norm(projected) <= _MIN_VECTOR_LENGTH:
        raise ValueError("the selected face has no usable tangent")
    return _normalized(projected)


def _normalized(vector: np.ndarray) -> np.ndarray:
    length = float(np.linalg.norm(vector))
    if length <= _MIN_VECTOR_LENGTH:
        raise ValueError("zero-length surface direction")
    return vector / length


def _vector(values) -> np.ndarray:
    vector = np.asarray(values, dtype=float)
    if vector.shape != (3,) or not np.all(np.isfinite(vector)):
        raise ValueError("the picked position must contain three finite coordinates")
    return vector


def _reference(origin, normal, x_axis) -> SolidSurfaceReference:
    return SolidSurfaceReference(
        SOLID_SURFACE_SELECTED,
        tuple(float(value) for value in origin),
        tuple(float(value) for value in normal),
        tuple(float(value) for value in x_axis),
    )
