"""Pointwise density gradients applied to Advanced assembly structures."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np

from services.advanced_assembly_constants import ADVANCED_GRADIENT_CONFIG_KEY
from services.gradient_density_field import build_gradient_density_field, resolve_gradient_axes
from services.model_service_shape_fields import _gradient_coordinates
from services.merge_methods import MergeFieldState
from services.tpms_morphology import (
    morphology_density_threshold,
    morphology_signed_field,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)


def apply_advanced_gradients(
    states: list[MergeFieldState], structures: list[dict[str, Any]],
    real_axes: tuple[np.ndarray, np.ndarray, np.ndarray], mask: np.ndarray,
    merge_axis: str,
) -> list[MergeFieldState]:
    """Apply configured whole-assembly or selected-part gradients pointwise."""
    return [
        _gradient_state(state, structures[index], real_axes, mask, merge_axis, index, len(states))
        for index, state in enumerate(states)
    ]


def _gradient_state(state, structure, real_axes, mask, merge_axis, index, count):
    config = structure.get(ADVANCED_GRADIENT_CONFIG_KEY)
    if not isinstance(config, dict):
        return state
    if "gradient_mode" in config:
        return _assembly_gradient_state(state, structure, real_axes, mask, config)
    axis = str(config.get("advanced_gradient_axis", "z")).lower()
    normalized = _normalized_coordinate(real_axes["xyz".index(axis)], axis, merge_axis, index, count, config)
    threshold = _threshold_field(state, structure, mask, normalized, config)
    signed = morphology_signed_field(
        state.raw_field, threshold,
        normalized_tpms_morphology(structure), normalized_tpms_solid_phase(structure),
    )
    return replace(state, threshold=threshold, signed_field=signed)


def _assembly_gradient_state(state, structure, real_axes, mask, config):
    """Apply the shared Gradient density definition to one Hybrid structure."""
    lengths = [float(np.nanmax(axis) - np.nanmin(axis)) for axis in real_axes]
    config = {**dict(zip(("length", "width", "height"), lengths)), **config}
    def threshold_for_density(density):
        return _density_threshold(state, structure, mask, density)

    if config["gradient_mode"] == "cell_pitch":
        threshold = np.full_like(state.raw_field, threshold_for_density(config["cp_density"]))
    else:
        axes = resolve_gradient_axes(config, *real_axes, lengths, _gradient_coordinates)
        threshold, _ = build_gradient_density_field(
            config, state.raw_field.shape, axes, threshold_for_density,
        )
    signed = morphology_signed_field(
        state.raw_field, threshold,
        normalized_tpms_morphology(structure), normalized_tpms_solid_phase(structure),
    )
    return replace(state, threshold=threshold, signed_field=signed)


def _normalized_coordinate(coordinate, axis, merge_axis, index, count, config):
    values = np.asarray(coordinate, dtype=np.float32)
    minimum, maximum = float(np.nanmin(values)), float(np.nanmax(values))
    selected = config.get("advanced_gradient_scope") == "Selected Part"
    if selected and axis.upper() == str(merge_axis).upper():
        span = (maximum - minimum) / max(count, 1)
        minimum, maximum = minimum + index * span, minimum + (index + 1) * span
    return np.clip((values - minimum) / max(maximum - minimum, 1.0e-9), 0.0, 1.0)


def _threshold_field(state, structure, mask, normalized, config):
    start = _density_threshold(state, structure, mask, config.get("advanced_gradient_start", 20.0))
    end = _density_threshold(state, structure, mask, config.get("advanced_gradient_end", 80.0))
    middle_value = config.get("advanced_gradient_middle")
    middle = (start + end) * 0.5 if middle_value is None else _density_threshold(state, structure, mask, middle_value)
    lower = start + (middle - start) * normalized * 2.0
    upper = middle + (end - middle) * (normalized - 0.5) * 2.0
    return np.where(normalized <= 0.5, lower, upper).astype(np.float32)


def _density_threshold(state, structure, mask, density):
    return morphology_density_threshold(
        state.raw_field, mask, float(density),
        normalized_tpms_morphology(structure), normalized_tpms_solid_phase(structure),
    )
