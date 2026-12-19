"""Planar profiles and ordered solid features in millimetres."""

from dataclasses import dataclass, replace
from math import cos, hypot, isfinite, radians, sin

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_MakeWire, BRepBuilderAPI_RightCorner,
)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipeShell, BRepOffsetAPI_ThruSections
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.gp import gp_Ax1, gp_Ax2, gp_Circ, gp_Dir, gp_Pnt, gp_Vec

from services.cad_constraints import solve
from services.cad_detail import DRESS, dress, native_edges, sample_edge, spline_edge, spline_outline

PROFILES = ("Rectangle", "Circle", "Polygon", "Spline")
PLANES = {
    "XY": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "XZ": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    "YZ": ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
}


@dataclass(frozen=True)
class LoftSection:
    profile: str
    points: tuple
    height: float
    tilt_u: float = 0
    tilt_v: float = 0
    rules: tuple = ()

    def __post_init__(self):
        if not all(isfinite(a) and abs(a) <= 180 for a in (self.tilt_u, self.tilt_v)):
            raise ValueError("Invalid section angles.")
        checked = Feature(self.profile, self.points, depth=self.height, rules=self.rules)
        object.__setattr__(self, "points", checked.points)
        object.__setattr__(self, "rules", checked.rules)


def section_axes(plane, angles):
    """Rotate the sketch frame about local U, then the rotated V axis."""
    u, v, n = PLANES[plane]
    def rotate(a, b, angle):
        c, s = cos(radians(angle)), sin(radians(angle))
        return (tuple(c*i+s*j for i, j in zip(a, b)), tuple(c*j-s*i for i, j in zip(a, b)))
    v, n = rotate(v, n, angles[0])
    n, u = rotate(n, u, angles[1])
    return u, v, n


@dataclass(frozen=True)
class Feature:
    profile: str
    points: tuple
    operation: str = "Extrude"
    plane: str = "XY"
    offset: float = 0
    depth: float = 20
    angle: float = 360
    path: tuple = ()
    cut: bool = False
    end_profile: str = "Rectangle"
    end_points: tuple = ()
    rules: tuple = ()
    end_rules: tuple = ()
    edges: tuple = ()
    size: float = 1
    edge_count: int = 0
    end_angles: tuple = (0, 0)
    sections: tuple = ()
    spline_path: bool = False

    def __post_init__(self):
        if (self.profile not in PROFILES or self.end_profile not in PROFILES
                or self.operation not in ("Extrude", "Revolve", "Sweep", "Loft", "Open spline", *DRESS)
                or self.plane not in PLANES or type(self.cut) is not bool):
            raise ValueError("Unknown sketch settings.")
        if (len(self.end_angles) != 2 or not all(isfinite(a) and abs(a) <= 180 for a in self.end_angles)
                or type(self.spline_path) is not bool):
            raise ValueError("Invalid sketch parameters.")
        object.__setattr__(self, "end_angles", tuple(self.end_angles))
        object.__setattr__(self, "sections", tuple(
            item if isinstance(item, LoftSection) else LoftSection(**item) for item in self.sections))
        object.__setattr__(self, "edges", tuple(self.edges))
        if (any(type(k) is not int or k < 1 for k in self.edges)
                or not 0 < self.size <= 100000 or len(set(self.edges)) != len(self.edges)):
            raise ValueError("Invalid edge selection or size.")
        for field in ("rules", "end_rules"):
            object.__setattr__(self, field, tuple(map(tuple, getattr(self, field))))
        for name in ("points", "path", "end_points"):
            pairs = tuple((float(x), float(y)) for x, y in getattr(self, name))
            object.__setattr__(self, name, pairs)
        values = [v for pair in self.points + self.path + self.end_points for v in pair]
        if not all(isfinite(v) and abs(v) <= 100000 for v in [*values, self.offset, self.depth, self.angle]):
            raise ValueError("Coordinate out of range.")
        object.__setattr__(self, "points", solve(self.points, self.rules))
        object.__setattr__(self, "end_points", solve(self.end_points, self.end_rules))
        if not 0 < self.angle <= 360:
            raise ValueError("Angle must be in (0, 360].")

    def outline(self):
        if self.profile in ("Polygon", "Spline"):
            if len(self.points) < 3:
                raise ValueError("Pick at least three vertices.")
            return self.points
        if len(self.points) != 2:
            raise ValueError("Pick two points.")
        (x, y), (a, b) = self.points
        if self.profile == "Circle":
            return ((x, y), hypot(a-x, b-y))
        return ((x, y), (a, y), (a, b), (x, b))

    def preview_outline(self):
        from math import cos, sin, tau
        from services.cad_detail import spline_outline
        outline = self.outline()
        if self.profile == "Circle":
            (x, y), r = outline
            return [(x+r*cos(tau*i/120), y+r*sin(tau*i/120)) for i in range(121)]
        if self.profile == "Spline":
            return spline_outline(outline)
        return [*outline, outline[0]]

    def section(self, height=0, angles=(0, 0)):
        u, v, n = section_axes(self.plane, angles)
        base_normal = PLANES[self.plane][2]

        def point(x, y, z=0):
            return gp_Pnt(*(x*i + y*j + z*k + (self.offset+height)*b
                            for i, j, k, b in zip(u, v, n, base_normal)))

        outline = self.outline()
        if self.profile == "Circle":
            (cx, cy), radius = outline
            if radius < 1e-6:
                raise ValueError("Choose a positive radius.")
            circle = gp_Circ(gp_Ax2(point(cx, cy), gp_Dir(*n), gp_Dir(*u)), radius)
            wire = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(circle).Edge()).Wire()
            left, right = cx-radius, cx+radius
        else:
            xs, ys = zip(*outline)
            left, right = min(xs), max(xs)
            cx, cy = (left+right)/2, (min(ys)+max(ys))/2
            vertices = [point(*p) for p in outline]
            if self.profile == "Spline":
                wire = BRepBuilderAPI_MakeWire(spline_edge(vertices)).Wire()
            else:
                wire = _polyline(vertices, True)
        face = BRepBuilderAPI_MakeFace(wire, True).Face()
        if not BRepCheck_Analyzer(face).IsValid():
            raise ValueError("Check the profile for crossing or overlapping edges.")
        return wire, face, point, cx, cy, left, right

    def solid(self):
        _, v, n = PLANES[self.plane]
        wire, face, point, cx, cy, left, right = self.section()
        if self.operation == "Loft":
            if abs(self.depth) < 1e-6 and not any(self.end_angles):
                raise ValueError("Loft sections need a nonzero separation.")
            end = replace(self, profile=self.end_profile, points=self.end_points,
                          rules=self.end_rules)
            loft = BRepOffsetAPI_ThruSections(True, False, 1e-7)
            loft.AddWire(wire)
            loft.AddWire(end.section(self.depth, self.end_angles)[0])
            for item in self.sections:
                profile = replace(self, profile=item.profile, points=item.points, rules=item.rules)
                loft.AddWire(profile.section(item.height, (item.tilt_u, item.tilt_v))[0])
            loft.CheckCompatibility(True)
            loft.Build()
            if not loft.IsDone():
                raise ValueError("Cannot connect these profiles.")
            return loft.Shape()
        if self.operation == "Extrude":
            if abs(self.depth) < 1e-6:
                raise ValueError("Depth cannot be zero.")
            return BRepPrimAPI_MakePrism(face, gp_Vec(*(self.depth*k for k in n))).Shape()
        if self.operation == "Revolve":
            if left < 0 < right:
                raise ValueError("Keep the profile on one side of the vertical axis.")
            axis = gp_Ax1(point(0, 0), gp_Dir(*v))
            return BRepPrimAPI_MakeRevol(face, axis, radians(self.angle)).Shape()
        if not self.path:
            raise ValueError("Draw a path first.")
        vertices = [point(cx, cy)] + [point(cx+x, cy, z) for x, z in self.path]
        if self.spline_path:
            edge = spline_edge(vertices, closed=False)
            spine = BRepBuilderAPI_MakeWire(edge).Wire()
        else:
            if self.path[0][0] != 0 or self.path[0][1] == 0:
                raise ValueError("Start the path along the normal.")
            spine = _polyline(vertices, False)
        pipe = BRepOffsetAPI_MakePipeShell(spine)
        if self.spline_path:
            from OCP.TopExp import TopExp
            # Keep spline surface extrema stable across native STEP exchange.
            pipe.SetTolerance(1e-7, 1e-7, 1e-4)
            pipe.SetMaxSegments(100)
            pipe.Add(wire, TopExp.FirstVertex_s(edge), False, True)
        else:
            pipe.SetTransitionMode(BRepBuilderAPI_RightCorner)
            pipe.Add(wire)
        pipe.Build()
        if not pipe.IsDone() or not pipe.MakeSolid():
            raise ValueError("Check sweep bends and profile size.")
        return pipe.Shape()


def _polyline(points, closed):
    builder = BRepBuilderAPI_MakePolygon()
    for index, p in enumerate(points):
        if index and p.Distance(points[index-1]) < 1e-6:
            raise ValueError("Repeated vertex.")
        builder.Add(p)
    if closed:
        builder.Close()
    return builder.Wire()


def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


def projected_edges(shape, plane, centers=None):
    """Project native edges onto the sketch plane without triangle diagonals."""
    i, j = ("XYZ".index(axis) for axis in plane)
    for _, edge in native_edges(shape):
        if centers is not None:
            from OCP.BRepAdaptor import BRepAdaptor_Curve
            from OCP.GeomAbs import GeomAbs_Circle
            curve = BRepAdaptor_Curve(edge)
            if curve.GetType() == GeomAbs_Circle:
                c = curve.Circle().Location().Coord()
                centers.append((c[i], c[j]))
        yield [(p[i], p[j]) for p in sample_edge(edge)]


def apply_feature(body, feature):
    if feature.operation == "Open spline":
        spline_outline(feature.points, closed=False)
        return body
    if feature.operation in DRESS:
        result = dress(body, feature)
    else:
        if body is None and feature.cut:
            raise ValueError("Create a body before cutting.")
        tool = feature.solid()
        result = tool
        if body is not None:
            operation = BRepAlgoAPI_Cut if feature.cut else BRepAlgoAPI_Fuse
            result = operation(body, tool).Shape()
    if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise ValueError("Invalid solid. Check dimensions and intersections.")
    solids = TopExp_Explorer(result, TopAbs_SOLID)
    if not solids.More() or volume(result) <= 1e-9:
        raise ValueError("The operation leaves no solid.")
    if body is not None and abs(volume(body)-volume(result)) < 1e-9:
        raise ValueError("The operation does not change the body.")
    return result
