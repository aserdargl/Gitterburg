"""Exact geometric measurements for OpenCascade shapes."""

from OCP.BRepBndLib import BRepBndLib
from OCP.BRepGProp import BRepGProp
from OCP.Bnd import Bnd_Box
from OCP.GProp import GProp_GProps


def shape_volume(shape: object) -> float:
    """Return exact BRep volume in cubic model units."""
    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, properties)
    return float(properties.Mass())


def shape_bounds(shape: object) -> tuple[float, ...]:
    """Return exact-shape axis-aligned bounds."""
    bounds = Bnd_Box()
    BRepBndLib.Add_s(shape, bounds)
    return tuple(float(value) for value in bounds.Get())

