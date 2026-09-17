"""Native CAD primitives for selectable lattice junction geometry."""

from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_MakeSolid,
    BRepBuilderAPI_Sewing,
)
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeSphere
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from services.cad_geometry_operations import checked_solid
from services.node_sphere_constants import (
    NODE_JUNCTION_OCTAHEDRON, NODE_JUNCTION_ROUNDED_CUBE,
    NODE_ROUNDED_CUBE_RADIUS_RATIO, NODE_SPHERE_HALF,
)


def cad_junction_shape(point, size: float, shape: str):
    """Build one checked CAD junction primitive centered at point."""
    if shape == NODE_JUNCTION_ROUNDED_CUBE:
        return _rounded_cube(point, size)
    if shape == NODE_JUNCTION_OCTAHEDRON:
        return _octahedron(point, size)
    return BRepPrimAPI_MakeSphere(gp_Pnt(*point), size * NODE_SPHERE_HALF).Shape()


def _rounded_cube(point, size):
    half = size * NODE_SPHERE_HALF
    corner = tuple(float(value) - half for value in point)
    box = BRepPrimAPI_MakeBox(gp_Pnt(*corner), size, size, size).Shape()
    operation = BRepFilletAPI_MakeFillet(box)
    explorer = TopExp_Explorer(box, TopAbs_EDGE)
    while explorer.More():
        operation.Add(size * NODE_ROUNDED_CUBE_RADIUS_RATIO, TopoDS.Edge_s(explorer.Current()))
        explorer.Next()
    operation.Build()
    return checked_solid(operation.Shape())


def _octahedron(point, size):
    vertices = _octahedron_vertices(point, size * NODE_SPHERE_HALF)
    sewing = BRepBuilderAPI_Sewing()
    for indices in _octahedron_faces():
        sewing.Add(_triangle_face(*(vertices[index] for index in indices)))
    sewing.Perform()
    shell = TopoDS.Shell_s(sewing.SewedShape())
    return checked_solid(BRepBuilderAPI_MakeSolid(shell).Solid())


def _triangle_face(first, second, third):
    polygon = BRepBuilderAPI_MakePolygon()
    for point in (first, second, third):
        polygon.Add(gp_Pnt(*point))
    polygon.Close()
    return BRepBuilderAPI_MakeFace(polygon.Wire()).Face()


def _octahedron_vertices(point, radius):
    x, y, z = (float(value) for value in point)
    return ((x + radius, y, z), (x - radius, y, z), (x, y + radius, z),
            (x, y - radius, z), (x, y, z + radius), (x, y, z - radius))


def _octahedron_faces():
    return ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4),
            (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))
