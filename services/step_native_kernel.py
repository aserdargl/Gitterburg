"""Reconstruct exact primitive or imported CAD geometry inside the worker."""

from io import BytesIO

from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
from OCP.BRepTools import BRepTools
from OCP.TopoDS import TopoDS_Shape
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf

from services.solid_primitive_constants import SOLID_BOX, SOLID_CYLINDER
from services.solid_primitive_orientation import solid_normal, solid_origin, solid_rotation
from services.solid_primitive_spec import SolidPrimitiveSpec


def native_step_shape(kind, payload):
    """Restore a CAD snapshot or build a supported analytic primitive."""
    if kind == "brep":
        shape = TopoDS_Shape()
        BRepTools.Read_s(shape, BytesIO(bytes.fromhex(payload)), BRep_Builder())
        return shape
    if kind != "primitive":
        raise ValueError("Unsupported native STEP source.")
    return _primitive(SolidPrimitiveSpec(**payload))


def snapshot_brep(shape) -> str:
    """Capture native geometry independently of subsequent source-file edits."""
    stream = BytesIO()
    BRepTools.Write_s(shape, stream)
    return stream.getvalue().hex()


def _primitive(spec):
    origin = solid_origin(spec)
    if spec.kind == SOLID_BOX:
        return _box(spec, origin)
    if spec.kind == SOLID_CYLINDER:
        normal = solid_normal(spec)
        base = tuple(value - axis * spec.height / 2 for value, axis in zip(origin, normal))
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*base), gp_Dir(*normal)), spec.radius, spec.height).Shape()
    return BRepPrimAPI_MakeSphere(gp_Pnt(*origin), spec.radius).Shape()


def _box(spec, origin):
    corner = gp_Pnt(-spec.length / 2, -spec.width / 2, -spec.height / 2)
    shape = BRepPrimAPI_MakeBox(corner, spec.length, spec.width, spec.height).Shape()
    transform = gp_Trsf()
    rotation = solid_rotation(spec)
    transform.SetValues(*(value for row, offset in zip(rotation, origin) for value in (*row, offset)))
    return BRepBuilderAPI_Transform(shape, transform, True).Shape()
