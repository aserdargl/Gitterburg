"""Shared checked Open CASCADE operations for native production."""

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopTools import TopTools_ListOfShape

from services.production_model_constants import CAD_INVALID_NOTICE


def checked_solid(shape):
    """Reject null, invalid, empty or non-volumetric CAD results."""
    if shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
        raise ValueError(CAD_INVALID_NOTICE)
    solids = TopExp_Explorer(shape, TopAbs_SOLID)
    if not solids.More():
        raise ValueError(CAD_INVALID_NOTICE)
    while solids.More():
        if solid_volume(solids.Current()) <= 0:
            raise ValueError(CAD_INVALID_NOTICE)
        solids.Next()
    return shape


def solid_volume(shape):
    """Measure signed native volume without display tessellation."""
    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, properties)
    return properties.Mass()


def intersect_solids(left, right):
    """Return a validated solid intersection."""
    return _boolean(BRepAlgoAPI_Common(left, right))


def subtract_solids(left, right):
    """Return a validated solid difference."""
    return _boolean(BRepAlgoAPI_Cut(left, right))


def fuse_solids(shapes):
    """Fuse all supplied solids using a single checked operation."""
    if len(shapes) == 1:
        return checked_solid(shapes[0])
    arguments, operands = TopTools_ListOfShape(), TopTools_ListOfShape()
    arguments.Append(shapes[0])
    for shape in shapes[1:]:
        operands.Append(shape)
    operation = BRepAlgoAPI_Fuse()
    operation.SetArguments(arguments)
    operation.SetTools(operands)
    return _boolean(operation)


def _boolean(operation):
    operation.Build()
    if not operation.IsDone():
        raise ValueError(CAD_INVALID_NOTICE)
    operation.SimplifyResult()
    return checked_solid(operation.Shape())

