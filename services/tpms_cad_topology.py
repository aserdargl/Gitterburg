"""Create a closed CAD cell from compatible TPMS B-spline patches."""

import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepLib import BRepLib
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
from OCP.TopAbs import TopAbs_EDGE, TopAbs_WIRE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from services.tpms_cad_constants import TPMS_CAD_EXPECTED_BOUNDARY_LOOPS


def build_tpms_cell(surfaces, cell_size: float, face_tolerance: float, sewing_tolerance: float):
    """Sew analytic patches, cap only cube boundaries, and return one solid."""
    faces = _surface_faces(surfaces, face_tolerance)
    interface, _ = _sew_faces(faces, sewing_tolerance)
    wires = _boundary_wires(interface)
    if len(wires) != TPMS_CAD_EXPECTED_BOUNDARY_LOOPS:
        raise ValueError("TPMS cell does not expose six closed cube-boundary loops.")
    caps = tuple(_boundary_cap(wire, cell_size, sewing_tolerance) for wire in wires)
    shell, diagnostics = _sew_faces(faces + caps, sewing_tolerance)
    return _solid_from_shell(shell, diagnostics)


def _surface_faces(surfaces, tolerance):
    return tuple(BRepBuilderAPI_MakeFace(surface, tolerance).Face() for surface in surfaces)


def _sew_faces(faces, tolerance):
    sewing = BRepBuilderAPI_Sewing(tolerance)
    for face in faces:
        sewing.Add(face)
    sewing.Perform()
    diagnostics = (sewing.NbFreeEdges(), sewing.NbMultipleEdges())
    return sewing.SewedShape(), diagnostics


def _boundary_wires(shape):
    bounds = ShapeAnalysis_FreeBounds(shape, False, True, False)
    if TopExp_Explorer(bounds.GetOpenWires(), TopAbs_WIRE).More():
        raise ValueError("TPMS cell has unresolved open boundary chains.")
    explorer, wires = TopExp_Explorer(bounds.GetClosedWires(), TopAbs_WIRE), []
    while explorer.More():
        wires.append(TopoDS.Wire_s(explorer.Current()))
        explorer.Next()
    return tuple(wires)


def _boundary_cap(wire, cell_size, tolerance):
    if not _lies_on_cell_boundary(wire, cell_size, tolerance):
        raise ValueError("TPMS free loop is not on a cell boundary.")
    return BRepBuilderAPI_MakeFace(wire, True).Face()


def _lies_on_cell_boundary(wire, cell_size, tolerance):
    explorer, points = TopExp_Explorer(wire, TopAbs_EDGE), []
    while explorer.More():
        curve = BRepAdaptor_Curve(TopoDS.Edge_s(explorer.Current()))
        points.extend(curve.Value(float(t)).Coord() for t in np.linspace(curve.FirstParameter(), curve.LastParameter(), 9))
        explorer.Next()
    samples = np.asarray(points)
    return any(np.max(np.abs(samples[:, axis] - boundary)) <= tolerance
               for axis in range(3) for boundary in (0.0, cell_size))


def _solid_from_shell(shell, diagnostics):
    if diagnostics != (0, 0) or not BRepCheck_Analyzer(shell).IsValid():
        raise ValueError(f"TPMS shell failed closure validation: {diagnostics}.")
    solid = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(shell)).Solid()
    BRepLib.OrientClosedSolid_s(solid)
    if not BRepCheck_Analyzer(solid).IsValid():
        raise ValueError("TPMS cell solid is invalid.")
    return solid

