"""Attach a validated mesh-derived B-Rep product to a generated model."""

import numpy as np
from services.generated_brep_constants import (
    GENERATED_BREP_BACKEND_LABEL, GENERATED_BREP_DESCRIPTION, GENERATED_BREP_FAILURE,
    GENERATED_BREP_NATIVE_REASON_KEY, GENERATED_BREP_REPRESENTATION_KEY,
)
from services.result import Result
from services.model_mesh_parts import materialize_model_mesh
from services.step_geometry_constants import STEP_VALIDATION_ABSOLUTE_TOLERANCE, STEP_VALIDATION_RELATIVE_TOLERANCE
from services.step_export_progress import ignore_step_progress
from services.step_face_compound import build_independent_face_product, independent_face_metadata
from services.step_mesh_validation import validated_step_mesh
from services.step_native_kernel import snapshot_brep
from services.step_native_source import StepNativeSource, mesh_fingerprint
from services.step_roundtrip_validation import shape_metrics


def attach_generated_brep(model, native_reason: str | None = None) -> Result:
    """Attach native STEP provenance built from the model's unchanged surface."""
    vertices, faces = materialize_model_mesh(model)
    built = _build_generated_brep(vertices, faces)
    if not built.is_success:
        return built
    shape, metadata = built.value
    model.step_native_source = StepNativeSource(
        "brep", snapshot_brep(shape), mesh_fingerprint(vertices, faces), metadata,
    )
    _record_profile(model, metadata, native_reason)
    model.description = f"{model.description} | {GENERATED_BREP_DESCRIPTION}"
    return Result.ok(model)


def _build_generated_brep(vertices, faces) -> Result:
    mesh = validated_step_mesh(vertices, faces)
    if not mesh.is_success:
        return Result.fail(GENERATED_BREP_FAILURE.format(error=mesh.error))
    shared = _shared_brep(vertices, faces)
    if shared.is_success:
        return shared
    return _independent_brep(mesh.value)


def _shared_brep(vertices, faces) -> Result:
    try:
        from services.step_surface_export import build_export_surfaces

        shape, metadata = build_export_surfaces(vertices, faces, ignore_step_progress, True)
        return Result.ok((shape, metadata))
    except Exception as error:
        return Result.fail(str(error))


def _independent_brep(mesh) -> Result:
    try:
        shape, retained, _omitted, omitted_area = build_independent_face_product(mesh.vertices, mesh.faces)
        if not _independent_geometry_matches(shape, mesh, retained):
            return Result.fail(GENERATED_BREP_FAILURE.format(error="Faceted B-Rep changed source geometry."))
        metadata = independent_face_metadata(len(mesh.faces), retained, omitted_area)
        return Result.ok((shape, metadata))
    except Exception as error:
        return Result.fail(GENERATED_BREP_FAILURE.format(error=error))


def _independent_geometry_matches(shape, mesh, retained) -> bool:
    metrics = shape_metrics(shape)
    area = np.isclose(metrics["area"], mesh.area, rtol=STEP_VALIDATION_RELATIVE_TOLERANCE)
    bounds = np.allclose(metrics["bounds"], mesh.bounds.ravel(), rtol=STEP_VALIDATION_RELATIVE_TOLERANCE,
                         atol=STEP_VALIDATION_ABSOLUTE_TOLERANCE)
    return bool(area and bounds and metrics["faces"] == retained)


def _record_profile(model, metadata, native_reason):
    profile = dict(getattr(model, "profile", {}))
    profile["geometry_backend"] = GENERATED_BREP_BACKEND_LABEL
    profile[GENERATED_BREP_REPRESENTATION_KEY] = metadata["representation"]
    if native_reason:
        profile[GENERATED_BREP_NATIVE_REASON_KEY] = native_reason
    model.profile = profile
