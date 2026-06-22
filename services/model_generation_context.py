from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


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


def build_model_generation_context(
    values: dict[str, Any],
    boundary_layer_padding: Callable[[dict[str, Any], str], tuple[float, float, float, float, float, float]],
) -> ModelGenerationContext:
    """Build the shared geometry context used by all generation paths."""
    lengths = _lengths(values)
    sandwich_enabled = bool(values.get("sandwich_enabled"))
    sandwich_thickness = _sandwich_thickness(values, sandwich_enabled)
    boundary_type = str(values["boundary"])
    boundary_layer_pad = boundary_layer_padding(values, boundary_type)
    return ModelGenerationContext(
        lengths=lengths,
        sandwich_enabled=sandwich_enabled,
        sandwich_thickness=sandwich_thickness,
        boundary_type=boundary_type,
        radius_value=values.get("radius", DEFAULT_RADIUS_VALUE),
        boundary_layer_pad=boundary_layer_pad,
        grid_lengths=_grid_lengths(lengths, boundary_layer_pad, sandwich_enabled, sandwich_thickness),
        object_offset=_object_offset(boundary_layer_pad, sandwich_enabled, sandwich_thickness),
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
) -> list[float]:
    z_padding = 2.0 * sandwich_thickness if sandwich_enabled else 0.0
    return [lengths[0] + pad[0] + pad[1], lengths[1] + pad[2] + pad[3], lengths[2] + pad[4] + pad[5] + z_padding]


def _object_offset(
    pad: tuple[float, float, float, float, float, float],
    sandwich_enabled: bool,
    sandwich_thickness: float,
) -> tuple[float, float, float]:
    z_offset = sandwich_thickness if sandwich_enabled else 0.0
    return (pad[0], pad[2], pad[4] + z_offset)

