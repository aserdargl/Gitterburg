from __future__ import annotations

"""Export triangle meshes through the Open CASCADE STEP writer."""

from pathlib import Path

import numpy as np
import trimesh
from core.triangle_geometry import triangle_cross_products
from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.Precision import Precision
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.BRepLib import BRepLib
from OCP.TopAbs import TopAbs_SHELL
from OCP.TopoDS import TopoDS, TopoDS_Compound

from services.step_solid_export_constants import (
    STEP_SOLID_EXPORT_PRODUCT_NAME,
    STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM,
    STEP_OPEN_MESH_ERROR,
    STEP_STAGE_CHECKING,
    STEP_STAGE_OPTIMIZING, STEP_STAGE_VALIDATING, STEP_STAGE_TRANSFER, STEP_STAGE_WRITING,
    STEP_STAGE_ORIENTING, STEP_STAGE_COMPARING,
)
from services.step_export_progress import ignore_step_progress
from services.step_mesh_validation import validated_step_mesh
from services.step_roundtrip_validation import validate_step_roundtrip, shapes_have_same_geometry
from services.step_geometry_constants import STEP_STAGE_READING, STEP_SURFACE_NOTICE, STEP_NONMANIFOLD_ERROR
from services.step_mesh_diagnostic_constants import STEP_DIAGNOSTIC_SAMPLE_LIMIT
from services.step_shell_nesting import assemble_nested_solids
from services.step_indexed_shell import build_indexed_step_shell
from services.step_shape_normalization import normalized_coordinates


def export_step_solid(path: Path, vertices: np.ndarray, faces: np.ndarray, progress=ignore_step_progress, *, allow_open=False) -> dict:
    """Write mesh products through shared bounded surface conversion and readback."""
    from services.step_surface_export import export_mesh_surfaces
    from services.step_quad_constants import QUAD_SURFACE_NOTICE

    report = export_mesh_surfaces(path, vertices, faces, progress, allow_open, _write_shape)
    notice = QUAD_SURFACE_NOTICE if report["representation"] == "spline" else STEP_SURFACE_NOTICE
    progress(notice.format(**report))
    return report


def _write_shape(path, shape, progress):
    progress(STEP_STAGE_TRANSFER)
    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.product.name", STEP_SOLID_EXPORT_PRODUCT_NAME)
    if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone:
        raise ValueError("STEP writer could not transfer the generated mesh.")
    progress(STEP_STAGE_WRITING)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError("STEP writer could not write the output file.")


def export_native_step(path, shape, progress=ignore_step_progress, metadata=None) -> dict:
    """Preserve original analytic or spline faces and verify their STEP exchange."""
    if shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
        raise ValueError("Native STEP source is not a valid CAD shape.")
    _write_shape(path, shape, progress)
    progress(STEP_STAGE_READING)
    report = validate_step_roundtrip(path, shape)
    report.update(open_components=0, representation="native")
    report.update(metadata or {})
    return report


def export_independent_step(path, vertices, faces, progress=ignore_step_progress, reason=None) -> dict:
    """Write every valid source triangle as an independent faceted B-Rep face."""
    from services.step_face_compound import build_independent_face_product, independent_face_metadata

    mesh = validated_step_mesh(vertices, faces)
    if not mesh.is_success:
        raise ValueError(mesh.error)
    shape, retained, _omitted, omitted_area = build_independent_face_product(mesh.value.vertices, mesh.value.faces)
    metadata = independent_face_metadata(len(mesh.value.faces), retained, omitted_area, reason)
    return export_native_step(path, shape, progress, metadata)


def _solid_shape(vertices: np.ndarray, faces: np.ndarray, progress=ignore_step_progress):
    return _geometry_shape(vertices, faces, progress, False)[0]


def _geometry_shape(vertices, faces, progress, allow_open):
    progress(STEP_STAGE_CHECKING)
    components = _mesh_components(vertices, faces, allow_open)
    shapes = tuple(_component_shape(component, progress) for component in components)
    shapes = assemble_nested_solids(components, shapes)
    open_count = sum(not component.is_watertight for component in components)
    return (shapes[0] if len(shapes) == 1 else _compound_shape(shapes)), open_count


def _mesh_components(vertices: np.ndarray, faces: np.ndarray, allow_open=False) -> tuple[trimesh.Trimesh, ...]:
    result = validated_step_mesh(vertices, faces)
    if not result.is_success:
        raise ValueError(result.error)
    mesh = result.value
    counts = np.bincount(mesh.edges_unique_inverse)
    _check_manifold_edges(mesh, counts)
    if not allow_open and not mesh.is_watertight:
        raise ValueError(STEP_OPEN_MESH_ERROR.format(boundary=np.sum(counts == 1), nonmanifold=np.sum(counts > 2)))
    components = mesh.split(only_watertight=False, repair=False)
    if sum(len(component.faces) for component in components) != len(mesh.faces):
        raise ValueError("STEP component extraction did not preserve every input face.")
    if not components:
        raise ValueError("STEP solid export requires a closed, valid surface mesh.")
    return tuple(components)


def _check_manifold_edges(mesh, counts):
    invalid = np.flatnonzero(counts > 2)
    if len(invalid):
        coordinates = mesh.vertices[mesh.edges_unique[invalid[:STEP_DIAGNOSTIC_SAMPLE_LIMIT]]].tolist()
        raise ValueError(STEP_NONMANIFOLD_ERROR.format(count=len(invalid), coordinates=coordinates))


def _component_shape(component, progress):
    if component.is_watertight:
        oriented = component.copy()
        oriented.fix_normals()
        return _component_solid(oriented, progress)
    shape = _mesh_shell(component.vertices, component.faces, progress, allow_open=True)
    if not BRepCheck_Analyzer(shape).IsValid():
        raise ValueError("STEP surface contains invalid geometry.")
    return shape


def _component_solid(component: trimesh.Trimesh, progress):
    shell = _mesh_shell(component.vertices, component.faces, progress)
    progress(STEP_STAGE_ORIENTING)
    original = _shell_solid(shell)
    progress(STEP_STAGE_VALIDATING)
    if not BRepCheck_Analyzer(original).IsValid():
        raise ValueError("STEP solid export requires a closed, valid surface mesh.")
    if not _has_nearly_parallel_neighbors(component):
        return original
    progress(STEP_STAGE_OPTIMIZING)
    merged = _merge_coplanar_faces(shell)
    if merged.IsSame(shell):
        return original
    optimized = _shell_solid(merged)
    progress(STEP_STAGE_VALIDATING)
    return _accepted_optimization(original, optimized, progress)


def _has_nearly_parallel_neighbors(component):
    """Cheap angular prefilter for merging the planar faces of an indexed shell."""
    first, second = component.face_adjacency.T
    vertices, _ = normalized_coordinates(component.vertices)
    normals = triangle_cross_products(vertices[component.faces])
    lengths = np.linalg.norm(normals, axis=1)
    if not np.all(np.isfinite(lengths) & (lengths > 0)):
        return True
    normals /= lengths[:, None]
    # A wider threshold than OCCT's angular tolerance absorbs floating-point noise.
    dot_slack = max(Precision.Angular_s(), np.finfo(np.float64).eps * 32)
    dots = np.einsum("ij,ij->i", normals[first], normals[second])
    return bool(np.any(np.abs(dots) >= 1 - dot_slack))


def _accepted_optimization(original, optimized, progress):
    if not BRepCheck_Analyzer(optimized).IsValid():
        return original
    progress(STEP_STAGE_COMPARING)
    return optimized if shapes_have_same_geometry(original, optimized) else original


def _shell_solid(shell):
    solid = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(shell)).Solid()
    BRepLib.OrientClosedSolid_s(solid)
    return solid


def _merge_coplanar_faces(shell):
    unifier = ShapeUpgrade_UnifySameDomain(shell, True, True, False)
    unifier.SetLinearTolerance(STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM)
    unifier.Build()
    merged = unifier.Shape()
    if merged.IsNull() or merged.ShapeType() != TopAbs_SHELL or not BRepCheck_Analyzer(merged).IsValid():
        return shell
    return merged


def _compound_shape(solids: tuple):
    compound = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(compound)
    for solid in solids:
        builder.Add(compound, solid)
    return compound


def _mesh_shell(vertices: np.ndarray, faces: np.ndarray, progress, allow_open=False):
    shape = build_indexed_step_shell(vertices, faces, progress)
    if shape.IsNull() or (not allow_open and shape.ShapeType() != TopAbs_SHELL):
        raise ValueError("STEP solid export requires one closed surface shell.")
    return shape
