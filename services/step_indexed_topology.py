"""Shared exact vertices and edges for triangle and quad CAD construction."""

import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeVertex
from OCP.TopoDS import TopoDS_Wire
from OCP.gp import gp_Pnt


def cad_point(point):
    """Convert stored double coordinates to a CAD point."""
    return gp_Pnt(*(float(value) for value in point))


def indexed_cad_nodes(vertices):
    """Build one CAD vertex for each exact mesh vertex."""
    return tuple(BRepBuilderAPI_MakeVertex(cad_point(point)).Vertex() for point in vertices)


def indexed_polygon_wire(face, nodes, edges, builder):
    """Reuse shared edge objects and preserve a polygon's directed boundary."""
    wire = TopoDS_Wire()
    builder.MakeWire(wire)
    for start, end in zip(face, np.roll(face, -1)):
        key = (min(int(start), int(end)), max(int(start), int(end)))
        if key not in edges:
            edges[key] = BRepBuilderAPI_MakeEdge(nodes[key[0]], nodes[key[1]]).Edge()
        edge = edges[key] if int(start) == key[0] else edges[key].Reversed()
        builder.Add(wire, edge)
    wire.Closed(True)
    return wire

