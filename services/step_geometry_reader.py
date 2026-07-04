from __future__ import annotations

"""Read STEP (BREP) files and tessellate them into a triangle surface."""

from pathlib import Path

import numpy as np
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader

from services.brep_tessellation import BREP_IMPORT_LINEAR_DEFLECTION_MM, tessellate_shape


def read_step_geometry(
    path: Path,
    linear_deflection: float = BREP_IMPORT_LINEAR_DEFLECTION_MM,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (vertices, triangle faces) tessellated from a STEP file."""
    return tessellate_shape(_load_step_shape(path), linear_deflection)


def _load_step_shape(path: Path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError("STEP reader could not open the file.")
    reader.TransferRoots()
    shape = reader.OneShape()
    if shape.IsNull():
        raise ValueError("STEP file did not contain a transferable shape.")
    return shape
