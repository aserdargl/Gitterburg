from __future__ import annotations

"""Export triangle meshes through the Open CASCADE STEP writer."""

from pathlib import Path

import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Sewing
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.gp import gp_Pnt

from services.mesh_export_constants import STEP_EXPORT_PRODUCT_NAME, STEP_EXPORT_SEWING_TOLERANCE_MM


def export_step_mesh(path: Path, vertices: np.ndarray, faces: np.ndarray) -> None:
    """Write triangle faces as a sewn Open CASCADE STEP shape."""
    shape = _sewn_shape(vertices, faces)
    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.product.name", STEP_EXPORT_PRODUCT_NAME)
    if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone:
        raise ValueError("STEP writer could not transfer the generated mesh.")
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError("STEP writer could not write the output file.")


def _sewn_shape(vertices: np.ndarray, faces: np.ndarray):
    sewing = BRepBuilderAPI_Sewing(STEP_EXPORT_SEWING_TOLERANCE_MM)
    for face in faces:
        sewing.Add(_triangle_face(vertices, face))
    sewing.Perform()
    shape = sewing.SewedShape()
    if shape.IsNull():
        raise ValueError("Triangle mesh could not be converted to a STEP shape.")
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
