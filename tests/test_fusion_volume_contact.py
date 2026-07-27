from __future__ import annotations

import numpy as np

from services.fusion_volume_contact import build_fusion_volume_contact_context, fusion_contact_frame, fusion_contact_merge_parameters
from services.merge_methods import MergeContext, MergeFieldState, get_merge_method
from services.model_service_fields import _build_physical_core_layer_volumes


def test_contact_frame_uses_the_actual_touching_axis() -> None:
    """The Fusion transition must follow the narrow X contact, not every box face."""
    frame = fusion_contact_frame(_structure(0.0, 10.0), _structure(10.0, 10.0))

    assert frame.axis_index == 0
    assert frame.boundary == 0.5


def test_contact_coordinate_ignores_unrelated_y_box_face() -> None:
    """Points at the same X must receive the same merge weight across a face contact."""
    real_x = np.asarray([0.0, 0.0], dtype=np.float32)
    real_y = np.asarray([0.0, 4.9], dtype=np.float32)
    real_z = np.zeros_like(real_x)
    context = build_fusion_volume_contact_context(
        _structure(0.0, 10.0), _structure(10.0, 10.0),
        (real_x, real_y, real_z), (20.0, 10.0, 10.0), 0, 1,
    )

    np.testing.assert_allclose(context.coord, np.asarray([0.25, 0.25], dtype=np.float32))


def test_touching_volume_merge_changes_only_across_contact_plane() -> None:
    """Selected merge methods must transition from S1 to S2 at their shared face."""
    real_x = np.asarray([0.0, 5.0, 10.0], dtype=np.float32).reshape((3, 1, 1))
    real_y = np.full_like(real_x, 4.9)
    real_z = np.zeros_like(real_x)
    raw, _threshold, _signed, _description, _equation = _build_physical_core_layer_volumes(
        [_state(1.0), _state(2.0)], [_structure(0.0, 10.0), _structure(10.0, 10.0)],
        [{"method": "smoothstep", "parameters": {"blend_width": 0.2}}],
        real_x, real_y, real_z, [20.0, 10.0, 10.0], contact_aware=True,
    )

    np.testing.assert_allclose(raw.reshape(-1), np.asarray([1.0, 1.5, 2.0], dtype=np.float32))


def test_signed_merge_result_remains_negative_inside_fused_solid() -> None:
    """Signed Boolean-style merges must not be folded positive after Fusion."""
    point = np.asarray([5.0], dtype=np.float32).reshape((1, 1, 1))
    left = MergeFieldState("S1", "tpms", -np.ones_like(point), np.zeros_like(point), -np.ones_like(point))
    right = MergeFieldState("S2", "tpms", np.ones_like(point), np.zeros_like(point), np.ones_like(point))
    _raw, _threshold, signed, _description, _equation = _build_physical_core_layer_volumes(
        [left, right], [_structure(0.0, 10.0), _structure(10.0, 10.0)],
        [{"method": "iq_smin", "parameters": {"blend_width": 0.2, "smoothing_k": 0.2}}],
        point, np.zeros_like(point), np.zeros_like(point), [20.0, 10.0, 10.0], contact_aware=True,
    )

    assert signed.item() < 0.0


def test_iq_smin_is_invariant_when_both_fields_are_equal() -> None:
    """The local IQ operator must not thicken a field merged with itself."""
    coordinate = np.linspace(0.0, 1.0, 9, dtype=np.float32)
    field = np.linspace(-0.4, 0.4, 9, dtype=np.float32)
    context = MergeContext("X", coordinate, coordinate, coordinate, coordinate, (1.0, 1.0, 1.0), 0.5, 0, 1)
    state = MergeFieldState("S", "tpms", field, np.zeros_like(field), field)

    result = get_merge_method("iq_smin").apply(state, state, context, {"blend_width": 0.4, "smoothing_k": 0.3})

    np.testing.assert_allclose(result.signed_field, field, atol=1e-7)


def test_gaussian_local_merge_keeps_structure_two_outside_local_center() -> None:
    """A local Gaussian must not fill Structure 2 with Structure 1 away from its center."""
    coordinate = np.asarray([0.0, 1.0], dtype=np.float32)
    context = MergeContext("X", coordinate, coordinate, coordinate, coordinate, (1.0, 1.0, 1.0), 0.5, 0, 1)
    left = MergeFieldState("S1", "tpms", -np.ones(2, dtype=np.float32), np.zeros(2), -np.ones(2))
    right = MergeFieldState("S2", "tpms", np.ones(2, dtype=np.float32), np.zeros(2), np.ones(2))
    result = get_merge_method("gaussian_local").apply(
        left, right, context, {"blend_width": 0.2, "center_x": 0.5, "center_y": 0.5, "center_z": 0.5, "sigma": 0.01}
    )

    np.testing.assert_allclose(result.raw_field, np.asarray([-1.0, 1.0], dtype=np.float32), atol=1e-5)
    np.testing.assert_allclose(result.signed_field, np.asarray([-1.0, 1.0], dtype=np.float32), atol=1e-5)


def test_gaussian_local_merge_preserves_input_signed_morphology() -> None:
    """Radial must interpolate signed fields instead of forcing sheet morphology."""
    point = np.asarray([0.5], dtype=np.float32)
    context = MergeContext("Z", point, point, point, point, (1.0, 1.0, 1.0), 0.5, 0, 1)
    left = MergeFieldState("S1", "tpms", np.asarray([-0.8]), np.zeros(1), np.asarray([-0.8]))
    right = MergeFieldState("S2", "tpms", np.asarray([0.2]), np.zeros(1), np.asarray([0.2]))

    result = get_merge_method("gaussian_local").apply(left, right, context, {"sigma": 1.0})

    np.testing.assert_allclose(result.signed_field, np.asarray([-0.3]), atol=1e-6)


def test_gaussian_local_merge_keeps_a_grid_resolved_transition_outside_center() -> None:
    """Radial must not restore a zero-width cut that creates isolated mesh fragments."""
    coordinate = np.asarray([0.49, 0.51], dtype=np.float32)
    zeros = np.zeros_like(coordinate)
    context = MergeContext("Z", coordinate, zeros, zeros, zeros, (1.0, 1.0, 1.0), 0.5, 0, 1)
    left = MergeFieldState("S1", "tpms", zeros, zeros, zeros)
    right = MergeFieldState("S2", "tpms", np.ones_like(zeros), zeros, np.ones_like(zeros))

    result = get_merge_method("gaussian_local").apply(left, right, context, {"sigma": 0.001, "center_x": 1.5})

    assert np.all((result.raw_field > 0.0) & (result.raw_field < 1.0))


def test_gaussian_local_strength_controls_the_rbf_partition() -> None:
    """Radial strength must directly move the result from resolved to broad transition."""
    coordinate = np.asarray([0.4], dtype=np.float32)
    context = MergeContext("X", coordinate, np.asarray([0.5]), np.asarray([0.5]), np.asarray([0.5]), (1.0, 1.0, 1.0), 0.5, 0, 1)
    left = MergeFieldState("S1", "tpms", np.zeros(1), np.zeros(1), np.zeros(1))
    right = MergeFieldState("S2", "tpms", np.ones(1), np.zeros(1), np.ones(1))

    method = get_merge_method("gaussian_local")
    inactive = method.apply(left, right, context, {"blend_width": 0.4, "sigma": 1.0, "strength": 0.0})
    partial = method.apply(left, right, context, {"blend_width": 0.4, "sigma": 1.0, "strength": 0.5})
    active = method.apply(left, right, context, {"blend_width": 0.4, "sigma": 1.0, "strength": 1.0})

    expected_midpoint = 0.5 * (inactive.raw_field + active.raw_field)
    np.testing.assert_allclose(partial.raw_field, expected_midpoint, atol=1e-6)


def test_fusion_radial_defaults_to_actual_z_contact_center() -> None:
    """Fusion Radial must center the Gaussian on the stacked Z contact, not global 0.5."""
    point = np.asarray([5.0], dtype=np.float32).reshape((1, 1, 1))
    raw, _threshold, _signed, _description, _equation = _build_physical_core_layer_volumes(
        [_single_state(1.0, point), _single_state(2.0, point)],
        [_box(5.0, 5.0, 2.5, 10.0, 10.0, 5.0), _box(5.0, 5.0, 10.0, 10.0, 10.0, 10.0)],
        [{"method": "gaussian_local", "parameters": {"blend_width": 0.18, "sigma": 0.18}}],
        point, point, point, [10.0, 10.0, 15.0], contact_aware=True,
    )

    np.testing.assert_allclose(raw.item(), 1.5, atol=1e-5)


def test_fusion_radial_keeps_user_entered_non_default_center() -> None:
    """Fusion Radial must not overwrite a non-default Gaussian center value."""
    context = MergeContext("Fusion Contact Z", np.zeros(1), np.zeros(1), np.zeros(1), np.zeros(1), (1.0, 1.0, 1.0), 0.5, 0, 1, local_center=(0.5, 0.5, 0.333))
    params = fusion_contact_merge_parameters("gaussian_local", {"center_x": 0.5, "center_y": 0.5, "center_z": 0.25}, context)

    assert params["center_z"] == 0.25


def _state(value: float) -> MergeFieldState:
    field = np.full((3, 1, 1), value, dtype=np.float32)
    return MergeFieldState(str(value), "tpms", field, np.zeros_like(field))


def _single_state(value: float, template: np.ndarray) -> MergeFieldState:
    field = np.full_like(template, value, dtype=np.float32)
    return MergeFieldState(str(value), "tpms", field, np.zeros_like(field))


def _structure(center_x: float, span_x: float) -> dict[str, float | str]:
    return {
        "name": f"S{center_x:g}", "center_x": center_x, "center_y": 0.0, "center_z": 0.0,
        "length_x": span_x, "width_y": 10.0, "height": 10.0,
    }


def _box(center_x: float, center_y: float, center_z: float, length_x: float, width_y: float, height: float) -> dict[str, float | str]:
    return {
        "name": f"S{center_z:g}", "center_x": center_x, "center_y": center_y, "center_z": center_z,
        "length_x": length_x, "width_y": width_y, "height": height,
    }
