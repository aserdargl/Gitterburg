"""Common reversible normalization for short-edge CAD construction."""

import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec

from services.step_geometry_constants import STEP_MESH_CONSTRUCTION_SCALE
from services.step_solid_export_constants import STEP_STAGE_TRANSFORMING


def normalized_coordinates(vertices):
    """Center and scale without changing mesh connectivity or physical placement."""
    center = np.min(vertices, axis=0) / 2 + np.max(vertices, axis=0) / 2
    return (np.asarray(vertices, dtype=np.float64) - center) * STEP_MESH_CONSTRUCTION_SCALE, center


def restore_shell_coordinates(shell, center, progress):
    """Restore the original physical size and placement before geometry validation."""
    progress(STEP_STAGE_TRANSFORMING)
    transform = gp_Trsf()
    transform.SetScale(gp_Pnt(), 1 / STEP_MESH_CONSTRUCTION_SCALE)
    transform.SetTranslationPart(gp_Vec(*(float(value) for value in center)))
    return TopoDS.Shell_s(BRepBuilderAPI_Transform(shell, transform, True).Shape())

