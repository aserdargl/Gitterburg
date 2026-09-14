"""Sew and inspect experimental CAD patch networks without changing app exports."""

import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepLib import BRepLib
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
from OCP.TopAbs import TopAbs_EDGE, TopAbs_WIRE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from tools.tpms_cell_experiment_constants import BOUNDARY_CHECK_SAMPLES, CELL_SIZE_MM, FACE_TOLERANCE_MM, SEWING_TOLERANCE_MM


def sew_faces(faces):
    """Join compatible boundaries and expose remaining free-edge counts."""
    sewing = BRepBuilderAPI_Sewing(SEWING_TOLERANCE_MM)
    for face in faces:
        sewing.Add(face)
    sewing.Perform()
    shape = sewing.SewedShape()
    return shape, dict(free_edges=sewing.NbFreeEdges(), multiple_edges=sewing.NbMultipleEdges(),
                       valid=BRepCheck_Analyzer(shape).IsValid())


def surface_faces(surfaces):
    """Create trimmed CAD faces from each four-sided fitted surface."""
    return tuple(BRepBuilderAPI_MakeFace(surface, FACE_TOLERANCE_MM).Face() for surface in surfaces)


def boundary_wires(shape):
    """Recover closed free-boundary loops without connecting across gaps."""
    bounds = ShapeAnalysis_FreeBounds(shape, False, True, False)
    explorer = TopExp_Explorer(bounds.GetClosedWires(), TopAbs_WIRE)
    wires = []
    while explorer.More():
        wires.append(TopoDS.Wire_s(explorer.Current()))
        explorer.Next()
    open_loops = TopExp_Explorer(bounds.GetOpenWires(), TopAbs_WIRE)
    if open_loops.More():
        raise RuntimeError("Unresolved open boundary chains remain")
    return tuple(wires)


def capped_solid(faces, wires):
    """Cap planar cube-boundary loops and require a valid closed CAD solid."""
    for wire in wires:
        require_cube_boundary(wire)
    caps = tuple(BRepBuilderAPI_MakeFace(wire, True).Face() for wire in wires)
    shell, diagnostics = sew_faces(faces + caps)
    if diagnostics["free_edges"] or diagnostics["multiple_edges"] or not diagnostics["valid"]:
        raise RuntimeError(f"Capped shell failed validation: {diagnostics}")
    solid = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(shell)).Solid()
    BRepLib.OrientClosedSolid_s(solid)
    if not BRepCheck_Analyzer(solid).IsValid():
        raise RuntimeError("Capped solid is invalid")
    return solid, diagnostics


def require_cube_boundary(wire):
    """Reject accidental interior holes rather than filling them as domain caps."""
    explorer, points = TopExp_Explorer(wire, TopAbs_EDGE), []
    while explorer.More():
        curve = BRepAdaptor_Curve(TopoDS.Edge_s(explorer.Current()))
        points.extend(curve.Value(float(t)).Coord() for t in np.linspace(curve.FirstParameter(), curve.LastParameter(), BOUNDARY_CHECK_SAMPLES))
        explorer.Next()
    samples = np.asarray(points)
    if not any(np.max(np.abs(samples[:, axis] - boundary)) <= SEWING_TOLERANCE_MM
               for axis in range(3) for boundary in (0., CELL_SIZE_MM)):
        raise RuntimeError("Free loop is not on a cube boundary; refusing an arbitrary cap")

