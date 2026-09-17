"""Build a bounded topology-neutral faceted B-Rep from source triangles."""

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeVertex
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.TopoDS import TopoDS_Compound
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt

from services.step_geometry_constants import STEP_INDEXED_BUILD_ERROR
from services.generated_brep_constants import (
    GENERATED_BREP_DEGENERATE_REASON,
    GENERATED_BREP_LOOSE_REASON,
    GENERATED_BREP_MAX_SLIVER_AREA_MM2,
    GENERATED_BREP_MIN_EDGE_MM,
)


def build_independent_face_compound(vertices: np.ndarray, faces: np.ndarray):
    """Return independent faces plus explicit vertices for kernel-small slivers."""
    return build_independent_face_product(vertices, faces)[0]


def build_independent_face_product(vertices: np.ndarray, faces: np.ndarray):
    """Build exchangeable faces and retain kernel-resolution slivers as vertices."""
    compound, builder = TopoDS_Compound(), BRep_Builder()
    builder.MakeCompound(compound)
    retained, omitted_area = _add_triangles(compound, builder, vertices, faces)
    if not retained or not BRepCheck_Analyzer(compound).IsValid():
        raise ValueError(STEP_INDEXED_BUILD_ERROR)
    return compound, retained, len(faces) - retained, omitted_area


def _add_triangles(compound, builder, vertices, faces):
    retained, omitted_area = 0, 0.0
    for face in faces:
        points = vertices[face]
        try:
            builder.Add(compound, _triangle_face(points))
            retained += 1
        except Exception:
            if not _is_kernel_sliver(points):
                raise
            omitted_area += _triangle_area(points)
            _add_vertices(compound, builder, points)
    return retained, omitted_area


def _add_vertices(compound, builder, points):
    for point in points:
        builder.Add(compound, BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, point))).Vertex())


def _triangle_area(points):
    return float(np.linalg.norm(np.cross(points[1] - points[0], points[2] - points[0])) * 0.5)


def _is_kernel_sliver(points):
    edges = np.roll(points, -1, axis=0) - points
    minimum_edge = float(np.min(np.linalg.norm(edges, axis=1)))
    return minimum_edge <= GENERATED_BREP_MIN_EDGE_MM and _triangle_area(points) <= GENERATED_BREP_MAX_SLIVER_AREA_MM2


def independent_face_metadata(face_count: int, retained: int, omitted_area: float,
                              reason: str | None = None) -> dict:
    """Describe an exact triangle-face compound without claiming solid topology."""
    reasons = [GENERATED_BREP_LOOSE_REASON]
    if reason:
        reasons.insert(0, reason)
    if retained != face_count:
        reasons.append(GENERATED_BREP_DEGENERATE_REASON)
    return {"representation": "faceted", "open_components": retained,
            "curved_quad_faces": 0, "planar_quad_faces": 0,
            "retained_triangle_faces": retained, "source_triangle_faces": face_count,
            "omitted_kernel_sliver_faces": face_count - retained,
            "omitted_kernel_sliver_area_mm2": omitted_area,
            "max_mesh_distance_bound_mm": 0.0, "faceted_reasons": reasons}


def _triangle_face(points):
    polygon = BRepBuilderAPI_MakePolygon()
    for point in points:
        polygon.Add(gp_Pnt(*(float(value) for value in point)))
    polygon.Close()
    normal = np.cross(points[1] - points[0], points[2] - points[0])
    plane = gp_Pln(gp_Pnt(*map(float, points[0])), gp_Dir(*map(float, normal)))
    maker = BRepBuilderAPI_MakeFace(plane, polygon.Wire(), True)
    if not polygon.IsDone() or not maker.IsDone():
        raise ValueError(STEP_INDEXED_BUILD_ERROR)
    return maker.Face()
