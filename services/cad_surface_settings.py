"""User-owned surface approximation targets for CAD production."""

from math import isfinite

from services.result import Result
from services.cad_surface_constants import CAD_SURFACE_TOLERANCE_KEY, CAD_SURFACE_TOLERANCE_NOTICE


def cad_surface_tolerance(values):
    """Require an explicit finite positive user target for TPMS approximation."""
    raw = values.get(CAD_SURFACE_TOLERANCE_KEY)
    if not isinstance(raw, (float, int)) or not isfinite(raw) or raw <= 0:
        return Result.fail(CAD_SURFACE_TOLERANCE_NOTICE)
    return Result.ok(float(raw))
