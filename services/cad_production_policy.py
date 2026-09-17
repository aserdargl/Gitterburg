"""Validate the explicitly supported native CAD production domain."""

from services.beam_lattice_catalog import classic_beam_edges
from math import ceil
from services.cad_production_diagnostics import cad_request_problem
from services.production_model_constants import (
    CAD_LIMIT_NOTICE, CAD_MAX_SEGMENTS, CAD_PRODUCTION,
    MESH_PRODUCTION, PRODUCTION_MODEL_KEY,
)
from services.tpms_cad_constants import TPMS_CAD_CELL_LIMIT_NOTICE, TPMS_CAD_MAX_CELLS
from services.result import Result


def cad_production_requested(values: dict) -> bool:
    """Return whether this request explicitly selects native CAD."""
    return values.get(PRODUCTION_MODEL_KEY, MESH_PRODUCTION) == CAD_PRODUCTION


def validate_cad_production(mode: str, values: dict) -> Result:
    """Reject unsupported requests instead of silently changing geometry."""
    problem = cad_request_problem(mode, values)
    if problem:
        return Result.fail(problem)
    counts = tuple(ceil(float(values[key]) / float(values["cell"])) for key in ("length", "width", "height"))
    if values.get("lattice_family") == "tpms":
        cell_count = counts[0] * counts[1] * counts[2]
        return Result.fail(TPMS_CAD_CELL_LIMIT_NOTICE) if cell_count > TPMS_CAD_MAX_CELLS else Result.ok(counts)
    segments = len(classic_beam_edges(values["tpms"])) * counts[0] * counts[1] * counts[2]
    return Result.fail(CAD_LIMIT_NOTICE) if segments > CAD_MAX_SEGMENTS else Result.ok(counts)
