from __future__ import annotations

from typing import Any

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_project_interphase_bounds import (
    MIN_AXIS_EXTENT,
    axis_direction,
    center_tuple,
    cross_axes,
    interphase_axis_index,
)
from services.region_project_interphase_solid_constants import (
    CYLINDER_RESOLUTION,
    GRID_SHAPE_SINGLE_CELL,
    INTERPHASE_FIELD_LABEL,
    PROFILE_INTERPHASE_SHAPE_KEY,
    PROFILE_SECTION_CAP_SOLID_KEY,
    PROFILE_SOLID_KEY,
    SHAPE_CIRCULAR,
    SOLID_DESCRIPTION_TEMPLATE,
    SOLID_PROFILE_VALUE,
)
from services.region_project_mesh import _pv


def generate_solid_interphase_model(bounds: np.ndarray, title: str, shape: str) -> GeneratedModel:
    """Generate a solid interphase model from prepared bounds."""
    mesh = _solid_interphase_mesh(bounds, shape)
    vertices, faces = _mesh_arrays(mesh)
    return GeneratedModel(**_solid_model_payload(bounds, title, shape, mesh, vertices, faces))


def _solid_interphase_mesh(bounds: np.ndarray, shape: str) -> Any:
    return _circular_interphase_mesh(bounds) if shape == SHAPE_CIRCULAR else _box_interphase_mesh(bounds)


def _circular_interphase_mesh(bounds: np.ndarray) -> Any:
    axis_index = interphase_axis_index(bounds)
    extents = np.asarray(bounds[:, 1] - bounds[:, 0], dtype=np.float32)
    cross_axis_extents = np.take(extents, cross_axes(axis_index))
    radius = max(float(np.min(cross_axis_extents) * 0.5), MIN_AXIS_EXTENT)
    height = max(float(extents[axis_index]), MIN_AXIS_EXTENT)
    return _pv().Cylinder(
        center=center_tuple(bounds),
        direction=axis_direction(axis_index),
        radius=radius,
        height=height,
        resolution=CYLINDER_RESOLUTION,
    ).triangulate()


def _box_interphase_mesh(bounds: np.ndarray) -> Any:
    return _pv().Box(bounds=_box_bounds_tuple(bounds)).triangulate()


def _box_bounds_tuple(bounds: np.ndarray) -> tuple[float, float, float, float, float, float]:
    return (
        float(bounds[0, 0]),
        float(bounds[0, 1]),
        float(bounds[1, 0]),
        float(bounds[1, 1]),
        float(bounds[2, 0]),
        float(bounds[2, 1]),
    )


def _mesh_arrays(mesh: Any) -> tuple[np.ndarray, np.ndarray]:
    vertices = np.asarray(mesh.points, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
    return vertices, faces


def _solid_model_payload(
    bounds: np.ndarray,
    title: str,
    shape: str,
    mesh: Any,
    vertices: np.ndarray,
    faces: np.ndarray,
) -> dict[str, Any]:
    return {
        "vertices": vertices,
        "faces": faces,
        "stats": MeshStats(SOLID_PROFILE_VALUE, 0.0, abs(float(mesh.volume)), float(mesh.area)),
        **_solid_render_payload(bounds, title, shape),
    }


def _solid_render_payload(bounds: np.ndarray, title: str, shape: str) -> dict[str, Any]:
    return {
        "thickness_field": 0.0,
        "visualization_field": None,
        "visualization_label": INTERPHASE_FIELD_LABEL,
        "title": title,
        "description": SOLID_DESCRIPTION_TEMPLATE.format(shape=shape),
        "profile": _solid_profile(shape),
        "grid_min": _float3(bounds[:, 0]),
        "grid_max": _float3(bounds[:, 1]),
        "grid_shape": GRID_SHAPE_SINGLE_CELL,
    }


def _solid_profile(shape: str) -> dict[str, float | str]:
    return {
        PROFILE_SOLID_KEY: SOLID_PROFILE_VALUE,
        PROFILE_SECTION_CAP_SOLID_KEY: SOLID_PROFILE_VALUE,
        PROFILE_INTERPHASE_SHAPE_KEY: shape,
    }


def _float3(values: Any) -> tuple[float, float, float]:
    array = np.asarray(values, dtype=float).reshape(-1)
    return (float(array[0]), float(array[1]), float(array[2]))
