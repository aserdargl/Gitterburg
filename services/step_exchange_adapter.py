"""Checked native STEP exchange with Result errors at the CAD I/O boundary."""

from OCP.Standard import Standard_Failure

from services.result import Result
from services.step_geometry_constants import STEP_STAGE_READING
from services.step_roundtrip_validation import validate_step_roundtrip


def checked_step_exchange(path, shape, progress, writer) -> Result[dict]:
    """Write and reopen CAD while containing native exchange failures."""
    try:
        writer(path, shape, progress)
        progress(STEP_STAGE_READING)
        return Result.ok(validate_step_roundtrip(path, shape))
    except (Standard_Failure, ValueError, RuntimeError) as error:
        return Result.fail(str(error))

