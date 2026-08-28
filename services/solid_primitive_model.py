"""Build renderable domain models for solid primitives."""

from __future__ import annotations

import math

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.result import Result
from services.solid_primitive_constants import (
    SOLID_BOX,
    SOLID_CYLINDER,
    SOLID_CYLINDER_RESOLUTION,
    SOLID_SPHERE,
    SOLID_SPHERE_PHI_RESOLUTION,
    SOLID_SPHERE_THETA_RESOLUTION,
    SOLID_Z_CENTERED,
    SOLID_Z_NEGATIVE,
)
from services.solid_primitive_spec import SolidPrimitiveSpec


def build_solid_primitive_model(spec: SolidPrimitiveSpec) -> Result[GeneratedModel]:
    """Build one closed surface model from a validated primitive specification."""
    try:
        mesh = _primitive_mesh(spec)
        return Result.ok(_generated_model(spec, mesh))
    except (TypeError, ValueError, RuntimeError) as exc:
        return Result.fail(str(exc))


def _primitive_mesh(spec: SolidPrimitiveSpec):
    import pyvista as pv

    if spec.kind == SOLID_BOX:
        return pv.Box(bounds=_box_bounds(spec)).triangulate().clean()
    if spec.kind == SOLID_CYLINDER:
        center = (0.0, 0.0, _z_center(spec.height, spec.z_mode))
        return pv.Cylinder(center=center, direction=(0, 0, 1), radius=spec.radius,
                           height=spec.height, resolution=SOLID_CYLINDER_RESOLUTION).triangulate().clean()
    return pv.Sphere(radius=spec.radius, center=_sphere_center(spec),
                     theta_resolution=SOLID_SPHERE_THETA_RESOLUTION,
                     phi_resolution=SOLID_SPHERE_PHI_RESOLUTION).triangulate().clean()


def _box_bounds(spec: SolidPrimitiveSpec) -> tuple[float, ...]:
    half_x, half_y = spec.length * 0.5, spec.width * 0.5
    z_min, z_max = _z_bounds(spec.height, spec.z_mode)
    return (-half_x, half_x, -half_y, half_y, z_min, z_max)


def _sphere_center(spec: SolidPrimitiveSpec) -> tuple[float, float, float]:
    return (0.0, 0.0, _z_center(spec.radius * 2.0, spec.z_mode))


def _z_bounds(height: float, mode: str) -> tuple[float, float]:
    if mode == SOLID_Z_CENTERED:
        return (-height * 0.5, height * 0.5)
    if mode == SOLID_Z_NEGATIVE:
        return (-height, 0.0)
    return (0.0, height)


def _z_center(height: float, mode: str) -> float:
    lower, upper = _z_bounds(height, mode)
    return (lower + upper) * 0.5


def _generated_model(spec: SolidPrimitiveSpec, mesh) -> GeneratedModel:
    vertices = np.asarray(mesh.points, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:]
    bounds = tuple(float(value) for value in mesh.bounds)
    return GeneratedModel(vertices, faces, _mesh_stats(spec), 0.0, None, "", spec.name,
                          _description(spec), _profile(spec), _grid_min(bounds), _grid_max(bounds), (2, 2, 2))


def _mesh_stats(spec: SolidPrimitiveSpec) -> MeshStats:
    volume, area = _analytic_metrics(spec)
    return MeshStats(1.0, 0.0, volume, area)


def _analytic_metrics(spec: SolidPrimitiveSpec) -> tuple[float, float]:
    if spec.kind == SOLID_BOX:
        return _box_metrics(spec.length, spec.width, spec.height)
    if spec.kind == SOLID_CYLINDER:
        return _cylinder_metrics(spec.radius, spec.height)
    return _sphere_metrics(spec.radius)


def _box_metrics(length: float, width: float, height: float) -> tuple[float, float]:
    return length * width * height, 2.0 * (length * width + length * height + width * height)


def _cylinder_metrics(radius: float, height: float) -> tuple[float, float]:
    return math.pi * radius * radius * height, 2.0 * math.pi * radius * (radius + height)


def _sphere_metrics(radius: float) -> tuple[float, float]:
    return 4.0 * math.pi * radius ** 3 / 3.0, 4.0 * math.pi * radius * radius


def _description(spec: SolidPrimitiveSpec) -> str:
    return f"Solid {spec.kind.title()} | Z placement: {spec.z_mode}"


def _profile(spec: SolidPrimitiveSpec) -> dict[str, object]:
    return {"solid_primitive": spec.kind, "z_placement": spec.z_mode}


def _grid_min(bounds: tuple[float, ...]) -> tuple[float, float, float]:
    return (bounds[0], bounds[2], bounds[4])


def _grid_max(bounds: tuple[float, ...]) -> tuple[float, float, float]:
    return (bounds[1], bounds[3], bounds[5])
