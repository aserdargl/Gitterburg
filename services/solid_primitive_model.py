"""Build renderable domain models for solid primitives."""

from __future__ import annotations

import math
from dataclasses import asdict

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.result import Result
from services.solid_primitive_constants import (
    SOLID_BOX,
    SOLID_CYLINDER,
    SOLID_CYLINDER_RESOLUTION,
    SOLID_SPHERE_PHI_RESOLUTION,
    SOLID_SPHERE_THETA_RESOLUTION,
    SOLID_SURFACE_LABELS,
)
from services.solid_primitive_orientation import solid_normal, solid_origin, solid_rotation
from services.solid_primitive_spec import SolidPrimitiveSpec
from services.step_native_source import StepNativeSource, mesh_fingerprint


def build_solid_primitive_model(spec: SolidPrimitiveSpec) -> Result[GeneratedModel]:
    """Build one closed surface model from a validated primitive specification."""
    result = build_solid_primitive_mesh(spec)
    if not result.is_success or result.value is None:
        return Result.fail(result.error or "Solid geometry could not be created.")
    return Result.ok(_generated_model(spec, result.value))


def build_solid_primitive_mesh(spec: SolidPrimitiveSpec) -> Result:
    """Build the renderable surface mesh for one Solid specification."""
    try:
        return Result.ok(_primitive_mesh(spec))
    except (TypeError, ValueError, RuntimeError) as exc:
        return Result.fail(str(exc))


def _primitive_mesh(spec: SolidPrimitiveSpec):
    import pyvista as pv

    if spec.kind == SOLID_BOX:
        mesh = pv.Box(bounds=_local_box_bounds(spec)).triangulate().clean()
        return _transform_mesh(mesh, spec)
    if spec.kind == SOLID_CYLINDER:
        return pv.Cylinder(center=solid_origin(spec), direction=solid_normal(spec), radius=spec.radius,
                           height=spec.height, resolution=SOLID_CYLINDER_RESOLUTION).triangulate().clean()
    return pv.Sphere(radius=spec.radius, center=solid_origin(spec),
                     theta_resolution=SOLID_SPHERE_THETA_RESOLUTION,
                     phi_resolution=SOLID_SPHERE_PHI_RESOLUTION).triangulate().clean()


def _local_box_bounds(spec: SolidPrimitiveSpec) -> tuple[float, ...]:
    half = (spec.length * 0.5, spec.width * 0.5, spec.height * 0.5)
    return (-half[0], half[0], -half[1], half[1], -half[2], half[2])


def _transform_mesh(mesh, spec: SolidPrimitiveSpec):
    points = np.asarray(mesh.points, dtype=float) @ solid_rotation(spec).T
    mesh.points = points + np.asarray(solid_origin(spec), dtype=float)
    return mesh


def _generated_model(spec: SolidPrimitiveSpec, mesh) -> GeneratedModel:
    vertices = np.asarray(mesh.points, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:]
    bounds = tuple(float(value) for value in mesh.bounds)
    source = StepNativeSource("primitive", asdict(spec), mesh_fingerprint(vertices, faces))
    return GeneratedModel(vertices, faces, _mesh_stats(spec), 0.0, None, "", spec.name,
                          _description(spec), _profile(spec), _grid_min(bounds), _grid_max(bounds), (2, 2, 2),
                          step_native_source=source)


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
    return f"Solid {spec.kind.title()} | Surface: {SOLID_SURFACE_LABELS[spec.surface]} | Center: support"


def _profile(spec: SolidPrimitiveSpec) -> dict[str, object]:
    return {"solid_primitive": spec.kind, "surface": spec.surface, "support_origin": spec.support_origin}


def _grid_min(bounds: tuple[float, ...]) -> tuple[float, float, float]:
    return (bounds[0], bounds[2], bounds[4])


def _grid_max(bounds: tuple[float, ...]) -> tuple[float, float, float]:
    return (bounds[1], bounds[3], bounds[5])
