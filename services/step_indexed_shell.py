"""Build faceted CAD shells with shared edges instead of proximity sewing."""

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.TopoDS import TopoDS_Shell
from OCP.gp import gp_Dir, gp_Pln

from core.triangle_geometry import triangle_cross_products

from services.step_geometry_constants import (
    STEP_INDEXED_BUILD_ERROR,
)
from services.step_solid_export_constants import (
    STEP_STAGE_FACES, STEP_STAGE_SEWING, STEP_WORKER_PROGRESS_INTERVAL,
)
from services.step_indexed_topology import cad_point, indexed_cad_nodes, indexed_polygon_wire
from services.step_shape_normalization import normalized_coordinates, restore_shell_coordinates


def build_indexed_step_shell(vertices: np.ndarray, faces: np.ndarray, progress):
    """Preserve mesh connectivity and undo temporary CAD construction scaling."""
    points, center = normalized_coordinates(vertices)
    shell = _indexed_shell(points, faces, progress)
    return restore_shell_coordinates(shell, center, progress)


def _indexed_shell(vertices, faces, progress):
    nodes = indexed_cad_nodes(vertices)
    normals = triangle_cross_products(vertices[faces])
    shell, builder, edges = TopoDS_Shell(), BRep_Builder(), {}
    builder.MakeShell(shell)
    for index, (face, normal) in enumerate(zip(faces, normals)):
        if index % STEP_WORKER_PROGRESS_INTERVAL == 0:
            progress(STEP_STAGE_FACES.format(current=index, total=len(faces)))
        wire = indexed_polygon_wire(face, nodes, edges, builder)
        builder.Add(shell, _planar_face(vertices[face[0]], normal, wire))
    progress(STEP_STAGE_SEWING)
    return shell


def _planar_face(point, normal, wire):
    plane = gp_Pln(cad_point(point), gp_Dir(*(float(value) for value in normal)))
    maker = BRepBuilderAPI_MakeFace(plane, wire, True)
    if not maker.IsDone():
        raise ValueError(STEP_INDEXED_BUILD_ERROR)
    return maker.Face()

