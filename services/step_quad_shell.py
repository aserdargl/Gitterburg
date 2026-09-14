"""Construct quad and retained triangle faces through the same indexed CAD topology."""

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS_Face, TopoDS_Shell

from services.step_indexed_shell import _planar_face
from services.step_indexed_topology import indexed_cad_nodes, indexed_polygon_wire
from services.step_quad_constants import QUAD_PCURVE_TOLERANCE, QUAD_PLANAR_DISTANCE_MM
from services.step_quad_pcurves import attach_quad_pcurves
from services.step_quad_surface import bilinear_quad_surface
from services.step_shape_normalization import normalized_coordinates, restore_shell_coordinates
from services.step_solid_export_constants import STEP_STAGE_FACES, STEP_STAGE_SEWING, STEP_WORKER_PROGRESS_INTERVAL


def build_quad_step_shell(vertices, plan, progress):
    """Use shared exact edges for all faces and restore physical coordinates."""
    points, center = normalized_coordinates(vertices)
    shell, builder, edges = TopoDS_Shell(), BRep_Builder(), {}
    builder.MakeShell(shell)
    nodes = indexed_cad_nodes(points)
    polygons = [(face, bound > QUAD_PLANAR_DISTANCE_MM) for face, bound in zip(plan.quads, plan.bounds_mm)]
    polygons.extend((face, False) for face in plan.triangles)
    for index, (face, curved) in enumerate(polygons):
        if index % STEP_WORKER_PROGRESS_INTERVAL == 0:
            progress(STEP_STAGE_FACES.format(current=index, total=len(polygons)))
        wire = indexed_polygon_wire(face, nodes, edges, builder)
        builder.Add(shell, _polygon_face(points[face], wire, curved, face, edges, builder))
    progress(STEP_STAGE_SEWING)
    return restore_shell_coordinates(shell, center, progress)


def _polygon_face(points, wire, curved, indices, edges, builder):
    if curved:
        face = TopoDS_Face()
        builder.MakeFace(face, bilinear_quad_surface(points), QUAD_PCURVE_TOLERANCE)
        builder.Add(face, wire)
        attach_quad_pcurves(face, indices, points, edges, builder)
        return face
    normal = np.cross(points[1] - points[0], points[-1] - points[0])
    return _planar_face(points[0], normal, wire)

