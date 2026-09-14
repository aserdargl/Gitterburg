"""Keep the existing source-integral limits when accepting quad approximations."""

import numpy as np
from OCP.BRepCheck import BRepCheck_Analyzer

from services.result import Result
from services.step_geometry_constants import STEP_VALIDATION_ABSOLUTE_TOLERANCE, STEP_VALIDATION_RELATIVE_TOLERANCE
from services.step_quad_constants import QUAD_INTEGRAL_REASON, QUAD_INVALID_REASON
from services.step_roundtrip_validation import shape_metrics


def validated_quad_shape(shape, mesh) -> Result[object]:
    """Reject invalid CAD, source area/volume changes, or shifted physical bounds."""
    if shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
        return Result.fail(QUAD_INVALID_REASON)
    metrics = shape_metrics(shape)
    area = np.isclose(metrics["area"], mesh.area, rtol=STEP_VALIDATION_RELATIVE_TOLERANCE, atol=0)
    volume = not mesh.is_watertight or np.isclose(metrics["volume"], abs(mesh.volume), rtol=STEP_VALIDATION_RELATIVE_TOLERANCE, atol=0)
    bounds = np.allclose(metrics["bounds"], mesh.bounds.ravel(), rtol=STEP_VALIDATION_RELATIVE_TOLERANCE,
                         atol=STEP_VALIDATION_ABSOLUTE_TOLERANCE)
    if not area or not volume or not bounds:
        return Result.fail(QUAD_INTEGRAL_REASON)
    return Result.ok(shape)

