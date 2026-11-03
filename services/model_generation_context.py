from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from services.sandwich_axis import normalized_sandwich_axis, with_axis_increment, with_axis_offset


DEFAULT_RADIUS_VALUE = 0


@dataclass(frozen=True)
class ModelGenerationContext:
    """Resolved base geometry context for model generation."""

    lengths: list[float]
    sandwich_enabled: bool
    sandwich_thickness: float
    boundary_type: str
    radius_value: Any
    boundary_layer_pad: tuple[float, float, float, float, float, float]
    grid_lengths: list[float]
    object_offset: tuple[float, float, float]
    sandwich_axis: str = "z"


def build_model_generation_context(
    values: dict[str, Any],
    boundary_layer_padding: Callable[[dict[str, Any], str], tuple[float, float, float, float, float, float]],
) -> ModelGenerationContext:
    """Build the shared geometry context used by all generation paths."""
    lengths = _lengths(values)
    sandwich_enabled = bool(values.get("sandwich_enabled"))
    sandwich_thickness = _sandwich_thickness(values, sandwich_enabled)
    sandwich_axis = normalized_sandwich_axis(values)
    boundary_type = str(values["boundary"])
    boundary_layer_pad = boundary_layer_padding(values, boundary_type)
    from services.sandwich_dimensions import panel_grid_padding
    lateral_pad = panel_grid_padding(lengths, values, sandwich_axis, boundary_type, values.get("radius", 0)) if sandwich_enabled else (0.0,) * 3
    grid_pad = tuple(max(float(pad), lateral_pad[index // 2]) for index, pad in enumerate(boundary_layer_pad))
    return ModelGenerationContext(
        lengths=lengths,
        sandwich_enabled=sandwich_enabled,
        sandwich_thickness=sandwich_thickness,
        boundary_type=boundary_type,
        radius_value=values.get("radius", DEFAULT_RADIUS_VALUE),
        boundary_layer_pad=boundary_layer_pad,
        grid_lengths=_grid_lengths(lengths, grid_pad, sandwich_enabled, sandwich_thickness, sandwich_axis),
        object_offset=_object_offset(grid_pad, sandwich_enabled, sandwich_thickness, sandwich_axis),
        sandwich_axis=sandwich_axis,
    )


def _lengths(values: dict[str, Any]) -> list[float]:
    return [values["length"], values["width"], values["height"]]


def _sandwich_thickness(values: dict[str, Any], enabled: bool) -> float:
    return float(values.get("sandwich_thickness", 0.0)) if enabled else 0.0


def _grid_lengths(
    lengths: list[float],
    pad: tuple[float, float, float, float, float, float],
    sandwich_enabled: bool,
    sandwich_thickness: float,
    sandwich_axis: str,
) -> list[float]:
    padded = [lengths[0] + pad[0] + pad[1], lengths[1] + pad[2] + pad[3], lengths[2] + pad[4] + pad[5]]
    return with_axis_increment(padded, sandwich_axis, 2.0 * sandwich_thickness if sandwich_enabled else 0.0)


def _object_offset(
    pad: tuple[float, float, float, float, float, float],
    sandwich_enabled: bool,
    sandwich_thickness: float,
    sandwich_axis: str,
) -> tuple[float, float, float]:
    return with_axis_offset((pad[0], pad[2], pad[4]), sandwich_axis, sandwich_thickness if sandwich_enabled else 0.0)

