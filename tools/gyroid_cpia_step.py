"""Create, exchange, and independently inspect Gyroid B-spline STEP faces."""

import numpy as np
from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing
from OCP.Geom import Geom_BSplineSurface
from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.gp import gp_Pnt

from services.step_geometry_reader import _load_step_shape
from services.step_solid_kernel import export_native_step
from tools.gyroid_cpia_constants import CAD_FACE_TOLERANCE_MM, SPLINE_DEGREE


def build_surface(poles, knots):
    """Build an Open CASCADE float64 B-spline surface from fitted poles."""
    cad_poles = _cad_poles(poles)
    cad_knots, multiplicities = _cad_knots(knots)
    return Geom_BSplineSurface(cad_poles, cad_knots, cad_knots, multiplicities,
                               multiplicities, SPLINE_DEGREE, SPLINE_DEGREE)


def export_patch_pair(path, left_poles, right_poles, knots):
    """Sew two fitted surfaces, write STEP, and return exchange metadata."""
    faces = [_face(build_surface(poles, knots)) for poles in (left_poles, right_poles)]
    sewing = BRepBuilderAPI_Sewing(CAD_FACE_TOLERANCE_MM)
    for face in faces:
        sewing.Add(face)
    sewing.Perform()
    shape = sewing.SewedShape() if not sewing.SewedShape().IsNull() else _compound(faces)
    report = export_native_step(path, shape)
    report["bytes"] = path.stat().st_size
    return report


def readback_distances(path, reference_points):
    """Project independent analytic samples onto every reimported STEP face."""
    surfaces = _shape_surfaces(_load_step_shape(path))
    distances = [_point_distance(point, surfaces) for point in reference_points.reshape(-1, 3)]
    values = np.asarray(distances, dtype=np.float64)
    return {"maximum_mm": float(values.max()), "rms_mm": float(np.sqrt(np.mean(values**2)))}


def _cad_poles(poles):
    rows, columns = poles.shape[:2]
    result = TColgp_Array2OfPnt(1, rows, 1, columns)
    for row in range(rows):
        for column in range(columns):
            result.SetValue(row + 1, column + 1, gp_Pnt(*map(float, poles[row, column])))
    return result


def _cad_knots(knots):
    values, counts = np.unique(knots, return_counts=True)
    cad_values = TColStd_Array1OfReal(1, len(values))
    multiplicities = TColStd_Array1OfInteger(1, len(values))
    for index, (value, count) in enumerate(zip(values, counts), start=1):
        cad_values.SetValue(index, float(value))
        multiplicities.SetValue(index, int(count))
    return cad_values, multiplicities


def _face(surface):
    return BRepBuilderAPI_MakeFace(surface, CAD_FACE_TOLERANCE_MM).Face()


def _compound(faces):
    builder, compound = BRep_Builder(), TopoDS_Compound()
    builder.MakeCompound(compound)
    for face in faces:
        builder.Add(compound, face)
    return compound


def _shape_surfaces(shape):
    surfaces, explorer = [], TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        surfaces.append(BRep_Tool.Surface_s(TopoDS.Face_s(explorer.Current())))
        explorer.Next()
    return surfaces


def _point_distance(point, surfaces):
    cad_point = gp_Pnt(*map(float, point))
    distances = [GeomAPI_ProjectPointOnSurf(cad_point, surface).LowerDistance() for surface in surfaces]
    return min(distances)

