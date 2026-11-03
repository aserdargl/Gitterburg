"""Generate and attach requested model volume meshes."""

from __future__ import annotations

from collections.abc import Callable

from services.mesh_representation import tetrahedral_volume_requested
from services.result import Result
from services.tetra_interior_policy import (
    adaptive_tetra_interior_requested,
    tetra_interior_target_size,
)
from services.volume_mesh_constants import (
    VOLUME_MESH_BACKEND_ATTRIBUTE,
    VOLUME_MESH_PROGRESS_SPAN,
    VOLUME_MESH_PROGRESS_STAGE,
    VOLUME_MESH_PROGRESS_START,
)


def generate_tetrahedral_model_mesh(
    model: object,
    cancel_check: Callable[[], bool] | None = None,
    adaptive_interior: bool = False,
) -> Result[object]:
    """Generate a pore-preserving tetrahedral mesh for one model."""
    if adaptive_interior:
        return _generate_adaptive_tetrahedral_mesh(model, cancel_check)
    return _generate_dense_tetrahedral_mesh(model, cancel_check)


def _generate_dense_tetrahedral_mesh(
    model: object,
    cancel_check: Callable[[], bool] | None,
) -> Result[object]:
    from services.signed_field_volume_mesher import tetrahedralize_signed_field
    from services.solid_volume_source import solid_volume_input_from_model
    from services.solid_volume_transform import apply_solid_volume_transform

    source = solid_volume_input_from_model(model)
    if not source.is_success or source.value is None:
        return Result.fail(source.error or "Solid material field is unavailable.")
    result = tetrahedralize_signed_field(
        source.value, cancel_check, _report_volume_progress,
    )
    if not result.is_success or result.value is None:
        return Result.fail(result.error or "Tetrahedral volume generation failed.")
    mesh = apply_solid_volume_transform(result.value, model)
    _record_volume_profile(model, result.value)
    return Result.ok(mesh)


def _generate_adaptive_tetrahedral_mesh(
    model: object,
    cancel_check: Callable[[], bool] | None,
) -> Result[object]:
    from services.adaptive_tetra_mesher import tetrahedralize_surface
    from services.model_mesh_parts import materialize_model_mesh

    target = tetra_interior_target_size(model)
    if not target.is_success or target.value is None:
        return Result.fail(target.error or "Interior element size is unavailable.")
    vertices, faces = materialize_model_mesh(model)
    result = tetrahedralize_surface(vertices, faces, target.value, cancel_check)
    if result.is_success and result.value is not None:
        _record_volume_profile(model, result.value)
    return result


def attach_requested_volume_mesh(
    model: object,
    values: dict,
    is_preview: bool,
    cancel_check: Callable[[], bool] | None = None,
) -> Result[object]:
    """Attach tetrahedra for full generation when explicitly requested."""
    if is_preview or not tetrahedral_volume_requested(values):
        return Result.ok(model)
    result = generate_tetrahedral_model_mesh(
        model, cancel_check, adaptive_tetra_interior_requested(values),
    )
    if not result.is_success:
        return Result.fail(result.error or "Tetrahedral volume generation failed.")
    setattr(model, "volume_mesh", result.value)
    return Result.ok(model)


def _report_volume_progress(progress: float) -> None:
    from services.model_service_fields import set_generation_progress

    percent = VOLUME_MESH_PROGRESS_START + round(
        max(0.0, min(float(progress), 1.0)) * VOLUME_MESH_PROGRESS_SPAN,
    )
    set_generation_progress(VOLUME_MESH_PROGRESS_STAGE, percent)


def _record_volume_profile(model: object, mesh: object) -> None:
    diagnostics = getattr(mesh, VOLUME_MESH_BACKEND_ATTRIBUTE, {})
    profile = dict(getattr(model, "profile", {}))
    if isinstance(diagnostics, dict):
        profile.update(diagnostics)
    setattr(model, "profile", profile)
