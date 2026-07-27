from __future__ import annotations

"""Export triangle meshes through the Open CASCADE STEP writer."""

from pathlib import Path

import numpy as np
import trimesh
from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TopAbs import TopAbs_SHELL
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.gp import gp_Pnt

from services.step_solid_export_constants import (
    STEP_SOLID_EXPORT_PRODUCT_NAME,
    STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM,
)


def export_step_solid(path: Path, vertices: np.ndarray, faces: np.ndarray) -> None:
    """Write closed triangle bodies as validated STEP B-Rep solids."""
    shape = _solid_shape(vertices, faces)
    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.product.name", STEP_SOLID_EXPORT_PRODUCT_NAME)
    if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone:
        raise ValueError("STEP writer could not transfer the generated mesh.")
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError("STEP writer could not write the output file.")


def _solid_shape(vertices: np.ndarray, faces: np.ndarray):
    components = _mesh_components(vertices, faces)
    solids = tuple(_component_solid(component) for component in components)
    return solids[0] if len(solids) == 1 else _compound_shape(solids)


def _mesh_components(vertices: np.ndarray, faces: np.ndarray) -> tuple[trimesh.Trimesh, ...]:
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=True, validate=True)
    components = mesh.split(only_watertight=False)
    if not components:
        raise ValueError("STEP solid export requires a closed, valid surface mesh.")
    return tuple(components)


def _component_solid(component: trimesh.Trimesh):
    shell = _sewn_shell(component.vertices, component.faces)
    solid = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(shell)).Solid()
    if solid.IsNull() or not BRepCheck_Analyzer(solid).IsValid():
        raise ValueError("STEP solid export requires a closed, valid surface mesh.")
    return solid


def _compound_shape(solids: tuple):
    compound = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(compound)
    for solid in solids:
        builder.Add(compound, solid)
    return compound


def _sewn_shell(vertices: np.ndarray, faces: np.ndarray):
    sewing = BRepBuilderAPI_Sewing(STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM)
    for face in faces:
        sewing.Add(_triangle_face(vertices, face))
    sewing.Perform()
    shape = sewing.SewedShape()
    if shape.IsNull() or shape.ShapeType() != TopAbs_SHELL:
        raise ValueError("STEP solid export requires one closed surface shell.")
    return shape


def _triangle_face(vertices: np.ndarray, face: np.ndarray):
    polygon = BRepBuilderAPI_MakePolygon()
    for index in face[:3]:
        polygon.Add(_point(vertices[int(index)]))
    polygon.Close()
    result = BRepBuilderAPI_MakeFace(polygon.Wire(), True)
    if not result.IsDone():
        raise ValueError("Triangle mesh contains an invalid face.")
    return result.Face()


def _point(vertex: np.ndarray) -> gp_Pnt:
    return gp_Pnt(*(float(value) for value in vertex[:3]))
