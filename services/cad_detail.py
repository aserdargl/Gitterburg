"""Open CASCADE profile interpolation and edge dressing."""

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.GeomAPI import GeomAPI_Interpolate
from OCP.TColgp import TColgp_HArray1OfPnt
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

DRESS = ("Fillet", "Chamfer")


def spline_edge(points, *, closed=True):
    if len(points) < (3 if closed else 2):
        raise ValueError("Add more spline points.")
    array = TColgp_HArray1OfPnt(1, len(points))
    for i, point in enumerate(points):
        if point.Distance(points[i-1]) < 1e-6:
            raise ValueError("Do not repeat spline points.")
        array.SetValue(i+1, point)
    interpolator = GeomAPI_Interpolate(array, closed, 1e-7)
    interpolator.Perform()
    if not interpolator.IsDone():
        raise ValueError("Spline interpolation failed.")
    return BRepBuilderAPI_MakeEdge(interpolator.Curve()).Edge()


def sample_edge(edge):
    samples = GCPnts_QuasiUniformDeflection(BRepAdaptor_Curve(edge), .025)
    if not samples.IsDone():
        raise ValueError("Cannot sample edge.")
    return [samples.Value(i).Coord() for i in range(1, samples.NbPoints()+1)]


def spline_outline(points, *, closed=True):
    edge = spline_edge([gp_Pnt(x, y, 0) for x, y in points], closed=closed)
    return [(x, y) for x, y, _ in sample_edge(edge)]


def native_edges(shape):
    edges = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, TopAbs_EDGE, edges)
    for k in range(1, edges.Extent()+1):
        edge = TopoDS.Edge_s(edges.FindKey(k))
        if not BRep_Tool.Degenerated_s(edge):
            yield k, edge


def sharp_edges(shape):
    """Exclude seams and smooth joins from the selectable edges."""
    from OCP.GeomAbs import GeomAbs_C0
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape

    faces = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndUniqueAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, faces)
    for k, edge in native_edges(shape):
        adjacent = faces.FindFromKey(edge)
        if adjacent.Size() != 2:
            continue
        first, last = TopoDS.Face_s(adjacent.First()), TopoDS.Face_s(adjacent.Last())
        if BRep_Tool.Continuity_s(edge, first, last) == GeomAbs_C0:
            yield k, edge


def dress(body, feature):
    if body is None:
        raise ValueError("Create a solid before selecting edges.")
    edges = dict(sharp_edges(body))
    if feature.edge_count and feature.edge_count != len(edges):
        raise ValueError("The edge count changed. Remove and reselect the edge feature.")
    if not feature.edges or not set(feature.edges).issubset(edges):
        raise ValueError("Select valid edges on the previous solid.")
    factory = BRepFilletAPI_MakeFillet if feature.operation == "Fillet" else BRepFilletAPI_MakeChamfer
    builder = factory(body)
    for index in feature.edges:
        edge = edges[index]
        if not builder.Contour(edge):
            builder.Add(feature.size, edge)
        if not builder.Contour(edge):
            raise ValueError(f"Cannot dress edge {index}. Select a sharp edge.")
    builder.Build()
    if not builder.IsDone():
        raise ValueError("Check the selected edges or reduce the radius or distance.")
    return builder.Shape()
