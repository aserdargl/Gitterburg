"""Preserve enclosed void shells when assembling disconnected mesh boundaries."""

import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.TopAbs import TopAbs_IN, TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt

from services.step_solid_export_constants import STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM


def assemble_nested_solids(components, shapes) -> tuple:
    """Attach oppositely oriented enclosed boundaries as cavity shells."""
    closed = [index for index, mesh in enumerate(components) if mesh.is_watertight]
    parents = {index: _parent(index, closed, components, shapes) for index in closed}
    result = [shape for index, shape in enumerate(shapes) if index not in parents]
    for index in closed:
        if _depth(index, parents) % 2 == 0:
            children = [child for child in closed if parents[child] == index]
            result.append(_with_cavities(shapes[index], [shapes[child] for child in children]))
    return tuple(result)


def _parent(index, closed, components, shapes):
    bounds = components[index].bounds
    candidates = [other for other in closed if other != index
                  and components[other].volume * components[index].volume < 0
                  and np.all(components[other].bounds[0] < bounds[0])
                  and np.all(components[other].bounds[1] > bounds[1])]
    point = gp_Pnt(*(float(value) for value in components[index].vertices[0]))
    containers = [other for other in candidates if BRepClass3d_SolidClassifier(
        shapes[other], point, STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM).State() == TopAbs_IN]
    return min(containers, key=lambda other: abs(components[other].volume)) if containers else None


def _depth(index, parents):
    depth = 0
    while parents[index] is not None:
        index = parents[index]
        depth += 1
    return depth


def _with_cavities(outer, cavities):
    if not cavities:
        return outer
    builder = BRepBuilderAPI_MakeSolid(_shell(outer))
    for cavity in cavities:
        builder.Add(TopoDS.Shell_s(_shell(cavity).Reversed()))
    solid = builder.Solid()
    if not BRepCheck_Analyzer(solid).IsValid():
        raise ValueError("Nested STEP shells could not form a valid hollow solid.")
    return solid


def _shell(solid):
    return TopoDS.Shell_s(TopExp_Explorer(solid, TopAbs_SHELL).Current())
