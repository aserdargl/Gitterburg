"""Direct OpenCascade implementation of the exact CAD kernel."""

from __future__ import annotations

from collections.abc import Callable
from math import hypot, radians

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_MakeWire, BRepBuilderAPI_Transform,
)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipe, BRepOffsetAPI_MakeThickSolid, BRepOffsetAPI_ThruSections
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism,
    BRepPrimAPI_MakeRevol, BRepPrimAPI_MakeSphere,
)
from OCP.Bnd import Bnd_Box
from OCP.GC import GC_MakeArcOfCircle
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopTools import TopTools_ListOfShape
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax1, gp_Ax2, gp_Circ, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

from services.brep_tessellation import tessellate_shape, tessellate_shape_with_face_ids
from services.result import Result

from .cad_boolean_operation import CadBooleanOperation
from .cad_topology_mesh import CadTopologyMesh
from .models import ProfileKind, SketchProfile


class OcpCadKernel:
    """Execute exact CAD operations directly through OpenCascade."""

    def warmup(self) -> None:
        """Keep the direct OCP backend ready without optional imports."""

    def create_box(self, width_mm: float, depth_mm: float, height_mm: float) -> Result[object]:
        """Create an exact rectangular BRep solid."""
        corner = gp_Pnt(-width_mm / 2.0, -depth_mm / 2.0, -height_mm / 2.0)
        return self._positive(
            (width_mm, depth_mm, height_mm),
            lambda: BRepPrimAPI_MakeBox(corner, width_mm, depth_mm, height_mm).Shape(),
        )

    def create_cylinder(self, radius_mm: float, height_mm: float) -> Result[object]:
        """Create an exact cylindrical BRep solid."""
        return self._positive((radius_mm, height_mm), lambda: BRepPrimAPI_MakeCylinder(radius_mm, height_mm).Shape())

    def create_sphere(self, radius_mm: float) -> Result[object]:
        """Create an exact spherical BRep solid."""
        return self._positive((radius_mm,), lambda: BRepPrimAPI_MakeSphere(radius_mm).Shape())

    def translate(self, shape: object, offset_mm: tuple[float, float, float]) -> Result[object]:
        """Translate an exact BRep solid in model coordinates."""
        return self._run(lambda: _translated(shape, offset_mm))

    def boolean(self, left: object, right: object, operation: CadBooleanOperation) -> Result[object]:
        """Apply an exact BRep Boolean operation to two solids."""
        return self._run(lambda: _boolean_shape(left, right, operation))

    def extrude(self, profile: SketchProfile, depth_mm: float, base_shape: object | None) -> Result[object]:
        """Create or add an extruded profile."""
        return self._positive((depth_mm,), lambda: _extruded(profile, depth_mm, base_shape))

    def cut(self, base_shape: object, profile: SketchProfile, depth_mm: float) -> Result[object]:
        """Subtract an extruded profile from a solid."""
        return self._positive((depth_mm,), lambda: _profile_cut(base_shape, profile, depth_mm))

    def fillet(self, base_shape: object, radius_mm: float) -> Result[object]:
        """Round all current solid edges."""
        return self._positive((radius_mm,), lambda: _filleted(base_shape, radius_mm))

    def chamfer(self, base_shape: object, distance_mm: float) -> Result[object]:
        """Chamfer all current solid edges."""
        return self._positive((distance_mm,), lambda: _chamfered(base_shape, distance_mm))

    def revolve(self, profile: SketchProfile, angle_degrees: float) -> Result[object]:
        """Revolve a closed profile around the sketch Y axis."""
        if angle_degrees <= 0.0 or angle_degrees > 360.0:
            return Result.fail("Revolve angle must be greater than 0 and at most 360 degrees.")
        return self._run(lambda: _revolved(profile, angle_degrees))

    def sweep(self, profile: SketchProfile, path_length_mm: float, path_rise_mm: float) -> Result[object]:
        """Sweep a closed profile along a three-point arc."""
        return self._positive((path_length_mm, path_rise_mm), lambda: _swept(profile, path_length_mm, path_rise_mm))

    def loft(self, profile: SketchProfile, height_mm: float, scale: float) -> Result[object]:
        """Loft between the profile and a scaled offset profile."""
        return self._positive((height_mm, scale), lambda: _lofted(profile, height_mm, scale))

    def shell(self, shape: object, thickness_mm: float, face_identifier: int) -> Result[object]:
        """Remove one mapped BRep face and create an inward shell."""
        if thickness_mm <= 0.0 or face_identifier < 1:
            return Result.fail("Shell requires positive thickness and a selected BRep face.")
        return self._run(lambda: _shelled(shape, thickness_mm, face_identifier))

    def linear_pattern(self, shape: object, count: int, spacing_mm: tuple[float, float, float]) -> Result[object]:
        """Fuse translated copies of an exact BRep body."""
        if count < 2 or not any(spacing_mm):
            return Result.fail("Pattern requires at least two instances and non-zero spacing.")
        return self._run(lambda: _linear_pattern(shape, count, spacing_mm))

    def validate(self, shape: object) -> Result[None]:
        """Verify that a backend shape is a valid BRep."""
        if shape is None or shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
            return Result.fail("CAD kernel produced an invalid BRep shape.")
        return Result.ok(None)

    def tessellate(self, shape: object) -> Result[tuple[object, object]]:
        """Create an indexed display mesh while retaining the exact BRep."""
        return self._run_value(lambda: tessellate_shape(shape), "CAD tessellation")

    def tessellate_topology(self, shape: object) -> Result[CadTopologyMesh]:
        """Create a render mesh mapped to exact BRep face identifiers."""
        result = self._run_value(lambda: tessellate_shape_with_face_ids(shape), "CAD topology tessellation")
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "CAD topology tessellation failed.")
        return Result.ok(CadTopologyMesh(*result.value))

    def _positive(self, values: tuple[float, ...], operation: Callable[[], object]) -> Result[object]:
        if not values or min(values) <= 0.0:
            return Result.fail("CAD dimensions must be positive.")
        return self._run(operation)

    def _run(self, operation: Callable[[], object]) -> Result[object]:
        try:
            shape = operation()
        except Exception as error:
            return Result.fail(f"OpenCascade feature failed: {error}")
        validation = self.validate(shape)
        return Result.ok(shape) if validation.is_success else Result.fail(validation.error or "Invalid BRep.")

    @staticmethod
    def _run_value(operation: Callable[[], object], label: str) -> Result:
        try:
            return Result.ok(operation())
        except Exception as error:
            return Result.fail(f"{label} failed: {error}")


def _translated(shape: object, offset: tuple[float, float, float]) -> object:
    transform = gp_Trsf()
    transform.SetTranslation(gp_Vec(*offset))
    return BRepBuilderAPI_Transform(shape, transform, True).Shape()


def _boolean_shape(left: object, right: object, operation: CadBooleanOperation) -> object:
    algorithms = {
        CadBooleanOperation.UNION: BRepAlgoAPI_Fuse,
        CadBooleanOperation.INTERSECTION: BRepAlgoAPI_Common,
        CadBooleanOperation.DIFFERENCE: BRepAlgoAPI_Cut,
    }
    return algorithms[operation](left, right).Shape()


def _extruded(profile: SketchProfile, depth: float, base: object | None) -> object:
    start_z = _z_bounds(base)[1] if base is not None else 0.0
    tool = BRepPrimAPI_MakePrism(_profile_face(profile, start_z), gp_Vec(0.0, 0.0, depth)).Shape()
    return tool if base is None else BRepAlgoAPI_Fuse(base, tool).Shape()


def _profile_cut(base: object, profile: SketchProfile, depth: float) -> object:
    top = _z_bounds(base)[1]
    tool = BRepPrimAPI_MakePrism(_profile_face(profile, top - depth), gp_Vec(0.0, 0.0, depth)).Shape()
    return BRepAlgoAPI_Cut(base, tool).Shape()


def _filleted(shape: object, radius: float) -> object:
    maker = BRepFilletAPI_MakeFillet(shape)
    for edge in _subshapes(shape, TopAbs_EDGE):
        maker.Add(radius, TopoDS.Edge_s(edge))
    return maker.Shape()


def _chamfered(shape: object, distance: float) -> object:
    maker = BRepFilletAPI_MakeChamfer(shape)
    for edge in _subshapes(shape, TopAbs_EDGE):
        maker.Add(distance, TopoDS.Edge_s(edge))
    return maker.Shape()


def _revolved(profile: SketchProfile, angle_degrees: float) -> object:
    axis = gp_Ax1(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 1.0, 0.0))
    return BRepPrimAPI_MakeRevol(_profile_face(profile, 0.0), axis, radians(angle_degrees), True).Shape()


def _swept(profile: SketchProfile, length: float, rise: float) -> object:
    start, middle, end = gp_Pnt(0.0, 0.0, 0.0), gp_Pnt(length / 2.0, 0.0, rise), gp_Pnt(length, 0.0, 0.0)
    curve = GC_MakeArcOfCircle(start, middle, end).Value()
    path = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(curve).Edge()).Wire()
    return BRepOffsetAPI_MakePipe(path, _sweep_profile_wire(profile)).Shape()


def _lofted(profile: SketchProfile, height: float, scale: float) -> object:
    maker = BRepOffsetAPI_ThruSections(True, False, 1e-6)
    maker.AddWire(_profile_wire(profile, 0.0, 1.0))
    maker.AddWire(_profile_wire(profile, height, scale))
    maker.Build()
    return maker.Shape()


def _shelled(shape: object, thickness: float, face_identifier: int) -> object:
    faces = _subshapes(shape, TopAbs_FACE)
    if face_identifier > len(faces):
        raise ValueError("Selected BRep face no longer exists after recompute.")
    closing = TopTools_ListOfShape()
    closing.Append(faces[face_identifier - 1])
    maker = BRepOffsetAPI_MakeThickSolid()
    maker.MakeThickSolidByJoin(shape, closing, -thickness, 1e-4)
    return maker.Shape()


def _linear_pattern(shape: object, count: int, spacing: tuple[float, float, float]) -> object:
    result = shape
    for index in range(1, count):
        offset = tuple(index * value for value in spacing)
        result = BRepAlgoAPI_Fuse(result, _translated(shape, offset)).Shape()
    return result


def _profile_face(profile: SketchProfile, z: float) -> object:
    return BRepBuilderAPI_MakeFace(_profile_wire(profile, z, 1.0)).Face()


def _profile_wire(profile: SketchProfile, z: float, scale: float) -> object:
    if profile.kind is ProfileKind.CIRCLE:
        center, radius = profile.first, _profile_radius(profile) * scale
        return _circle_wire(gp_Pnt(center[0], center[1], z), gp_Dir(0.0, 0.0, 1.0), radius)
    return _rectangle_wire(profile, z, scale)


def _rectangle_wire(profile: SketchProfile, z: float, scale: float) -> object:
    cx = (profile.first[0] + profile.second[0]) / 2.0
    cy = (profile.first[1] + profile.second[1]) / 2.0
    hx = abs(profile.second[0] - profile.first[0]) * scale / 2.0
    hy = abs(profile.second[1] - profile.first[1]) * scale / 2.0
    points = [gp_Pnt(cx - hx, cy - hy, z), gp_Pnt(cx + hx, cy - hy, z),
              gp_Pnt(cx + hx, cy + hy, z), gp_Pnt(cx - hx, cy + hy, z)]
    return _polygon_wire(points)


def _sweep_profile_wire(profile: SketchProfile) -> object:
    if profile.kind is ProfileKind.CIRCLE:
        return _circle_wire(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(1.0, 0.0, 0.0), _profile_radius(profile))
    width = abs(profile.second[0] - profile.first[0])
    height = abs(profile.second[1] - profile.first[1])
    points = [gp_Pnt(0.0, -width / 2.0, -height / 2.0), gp_Pnt(0.0, width / 2.0, -height / 2.0),
              gp_Pnt(0.0, width / 2.0, height / 2.0), gp_Pnt(0.0, -width / 2.0, height / 2.0)]
    return _polygon_wire(points)


def _circle_wire(center: gp_Pnt, normal: gp_Dir, radius: float) -> object:
    edge = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(center, normal), radius)).Edge()
    return BRepBuilderAPI_MakeWire(edge).Wire()


def _polygon_wire(points: list[gp_Pnt]) -> object:
    polygon = BRepBuilderAPI_MakePolygon()
    for point in points:
        polygon.Add(point)
    polygon.Close()
    return polygon.Wire()


def _profile_radius(profile: SketchProfile) -> float:
    return hypot(profile.second[0] - profile.first[0], profile.second[1] - profile.first[1])


def _z_bounds(shape: object) -> tuple[float, float]:
    bounds = Bnd_Box()
    BRepBndLib.Add_s(shape, bounds)
    _xmin, _ymin, zmin, _xmax, _ymax, zmax = bounds.Get()
    return zmin, zmax


def _subshapes(shape: object, kind) -> list[object]:
    explorer, values = TopExp_Explorer(shape, kind), []
    while explorer.More():
        values.append(explorer.Current())
        explorer.Next()
    return values
