"""Reopen STEP files and compare topology and integral geometry."""

import math

from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer

from services.step_geometry_constants import (
    STEP_VALIDATION_ABSOLUTE_TOLERANCE, STEP_VALIDATION_RELATIVE_TOLERANCE,
    STEP_INTEGRAL_ABSOLUTE_TOLERANCE,
)
from services.step_geometry_reader import _load_step_shape


def shape_metrics(shape) -> dict:
    """Return topology counts, area and signed volume of a CAD shape."""
    area, volume = GProp_GProps(), GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, area)
    BRepGProp.VolumeProperties_s(shape, volume, True)
    return dict(solids=_count(shape, TopAbs_SOLID), shells=_count(shape, TopAbs_SHELL),
                faces=_count(shape, TopAbs_FACE), area=area.Mass(), volume=volume.Mass(), bounds=_bounds(shape))


def validate_step_roundtrip(path, expected) -> dict:
    """Reject unreadable, invalid or geometrically changed STEP output."""
    restored = _load_step_shape(path)
    if not BRepCheck_Analyzer(restored).IsValid():
        raise ValueError("STEP round-trip returned invalid geometry.")
    before, after = shape_metrics(expected), shape_metrics(restored)
    if any(before[key] != after[key] for key in ("solids", "faces")):
        raise ValueError("STEP round-trip changed topology counts.")
    for key in ("area", "volume"):
        if not _integral_close(before[key], after[key]):
            raise ValueError(f"STEP round-trip changed {key}.")
    if not all(_close(a, b) for a, b in zip(before["bounds"], after["bounds"])):
        raise ValueError("STEP round-trip changed geometric bounds.")
    return after


def _close(first, second):
    return math.isclose(first, second, rel_tol=STEP_VALIDATION_RELATIVE_TOLERANCE,
                        abs_tol=STEP_VALIDATION_ABSOLUTE_TOLERANCE)


def _integral_close(first, second):
    return math.isclose(first, second, rel_tol=STEP_VALIDATION_RELATIVE_TOLERANCE,
                        abs_tol=STEP_INTEGRAL_ABSOLUTE_TOLERANCE)


def shapes_have_same_geometry(first, second) -> bool:
    """Check optional CAD optimization without requiring unchanged face counts."""
    before, after = shape_metrics(first), shape_metrics(second)
    same_integrals = all(_integral_close(before[key], after[key]) for key in ("area", "volume"))
    same_bounds = all(_close(a, b) for a, b in zip(before["bounds"], after["bounds"]))
    return same_integrals and same_bounds


def _bounds(shape):
    bounds = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, bounds, False, False)
    return bounds.Get()


def _count(shape, kind) -> int:
    explorer, count = TopExp_Explorer(shape, kind), 0
    while explorer.More():
        count += 1
        explorer.Next()
    return count
