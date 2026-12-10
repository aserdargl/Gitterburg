"""Keep the existing source-integral limits when accepting quad approximations."""

import numpy as np
from OCP.BRepCheck import BRepCheck_Analyzer

from services.result import Result
from services.step_geometry_constants import STEP_VALIDATION_ABSOLUTE_TOLERANCE, STEP_VALIDATION_RELATIVE_TOLERANCE
from services.step_quad_constants import QUAD_INTEGRAL_REASON, QUAD_INVALID_REASON, QUAD_PLANAR_DISTANCE_MM
from services.step_roundtrip_validation import shape_metrics


def quad_volume_exceeds_tolerance(mesh, plan) -> bool:
    """Reject clear volume mismatches before constructing a closed spline B-Rep."""
    if not mesh.is_watertight or not len(plan.quads) or np.any(plan.bounds_mm <= QUAD_PLANAR_DISTANCE_MM):
        return False

    # The bilinear patch has the mean signed volume of the two triangulations.
    # The planner orders each quad so the source diagonal joins corners 1 and 3.
    points = mesh.vertices[plan.quads]
    offsets = points[:, 1:] - points[:, :1]
    determinants = np.einsum("ij,ij->i", np.cross(offsets[:, 0], offsets[:, 2]), offsets[:, 1])
    volume = mesh.volume
    predicted_volume = volume + float(determinants.sum()) / 12
    change = abs(abs(predicted_volume) - abs(volume))
    # Leave borderline cases and ill-conditioned volume sums to the CAD check.
    scale = np.max(np.abs(mesh.bounds))
    with np.errstate(over="ignore"):
        roundoff = np.finfo(np.float64).eps * len(mesh.faces) * scale ** 3
    limit = 2 * STEP_VALIDATION_RELATIVE_TOLERANCE * abs(volume) + roundoff
    return bool(np.isfinite(change) and np.isfinite(limit) and change > limit)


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

