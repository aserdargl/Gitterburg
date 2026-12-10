"""Choose bounded curved quad conversion consistently for every mesh family."""

import numpy as np

from services.step_exchange_adapter import checked_step_exchange
from services.step_quad_constants import (
    QUAD_INTEGRAL_REASON, QUAD_NO_CURVES_REASON, QUAD_PLANAR_DISTANCE_MM, QUAD_STAGE_FALLBACK, QUAD_STAGE_PLANNING,
)
from services.step_quad_kernel_adapter import try_quad_shape
from services.step_quad_planner import plan_step_quads
from services.step_quad_validation import quad_volume_exceeds_tolerance
from services.step_shell_nesting import assemble_nested_solids
from services.step_solid_kernel import _component_shape, _compound_shape, _geometry_shape, _mesh_components, _shell_solid


def export_mesh_surfaces(path, vertices, faces, progress, allow_open, writer):
    """Require valid STEP exchange and retry original geometry if a spline exchange fails."""
    shape, metadata = build_export_surfaces(vertices, faces, progress, allow_open)
    result = checked_step_exchange(path, shape, progress, writer)
    if not result.is_success and metadata["curved_quad_faces"]:
        result, metadata = _original_exchange(path, vertices, faces, progress, allow_open, writer, result.error)
    if not result.is_success:
        raise ValueError(result.error)
    result.value.update(metadata)
    return result.value


def _original_exchange(path, vertices, faces, progress, allow_open, writer, reason):
    progress(QUAD_STAGE_FALLBACK.format(reason=reason))
    shape, open_count = _geometry_shape(vertices, faces, progress, allow_open)
    metadata = dict(representation="faceted", open_components=open_count, curved_quad_faces=0,
                    planar_quad_faces=0, retained_triangle_faces=len(faces), max_mesh_distance_bound_mm=0.,
                    faceted_reasons=[reason])
    return checked_step_exchange(path, shape, progress, writer), metadata


def build_export_surfaces(vertices, faces, progress, allow_open):
    """Apply the same conversion to TPMS, truss, porous, fusion and edited meshes."""
    components = _mesh_components(vertices, faces, allow_open)
    converted = tuple(_convert_component(mesh, progress) for mesh in components)
    shapes = assemble_nested_solids(components, tuple(item[0] for item in converted))
    metadata = _metadata(tuple(item[1] for item in converted))
    metadata["open_components"] = sum(not mesh.is_watertight for mesh in components)
    return (shapes[0] if len(shapes) == 1 else _compound_shape(shapes)), metadata


def _convert_component(mesh, progress):
    progress(QUAD_STAGE_PLANNING)
    oriented = mesh.copy()
    if mesh.is_watertight:
        oriented.fix_normals()
    plan = plan_step_quads(oriented)
    curved = int(np.sum(plan.bounds_mm > QUAD_PLANAR_DISTANCE_MM))
    if not curved:
        return _original_component(mesh, progress, QUAD_NO_CURVES_REASON)
    if quad_volume_exceeds_tolerance(oriented, plan):
        return _original_component(mesh, progress, QUAD_INTEGRAL_REASON)
    result = try_quad_shape(oriented, plan, progress, _shell_solid)
    if not result.is_success:
        return _original_component(mesh, progress, result.error)
    return result.value, dict(curved_quad_faces=curved, planar_quad_faces=len(plan.quads) - curved,
                              retained_triangle_faces=len(plan.triangles), max_mesh_distance_bound_mm=plan.maximum_distance_mm)


def _original_component(mesh, progress, reason):
    progress(QUAD_STAGE_FALLBACK.format(reason=reason))
    return _component_shape(mesh, progress), dict(curved_quad_faces=0, planar_quad_faces=0,
                                                 retained_triangle_faces=len(mesh.faces),
                                                 max_mesh_distance_bound_mm=0., faceted_reason=reason)


def _metadata(reports):
    metadata = {key: sum(report[key] for report in reports)
                for key in ("curved_quad_faces", "planar_quad_faces", "retained_triangle_faces")}
    metadata["max_mesh_distance_bound_mm"] = max(report["max_mesh_distance_bound_mm"] for report in reports)
    metadata["faceted_reasons"] = sorted({report["faceted_reason"] for report in reports if "faceted_reason" in report})
    metadata["representation"] = "spline" if metadata["curved_quad_faces"] else "faceted"
    return metadata

