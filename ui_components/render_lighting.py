from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

from ui_components.render_style_constants import (
    LIGHTING_SLIDER_DEFAULT,
    LIGHTING_SLIDER_MAX,
    LIGHTING_SLIDER_MIN,
    MAIN_RENDER_AMBIENT_BASE,
    MAIN_RENDER_DIFFUSE_BASE,
    MAIN_RENDER_LIGHTING_MAX_COEFFICIENT,
    MAIN_RENDER_SPECULAR_BASE,
    MAIN_RENDER_SPECULAR_POWER,
    PREVIEW_BACK_LIGHT_Z_FACTOR,
    PREVIEW_FILL_OPPOSING_XY_FACTOR,
    PREVIEW_FILL_OPPOSING_Z_FACTOR,
    PREVIEW_FILL_SIDE_FACTOR,
    PREVIEW_FILL_SIDE_Z_FACTOR,
    PREVIEW_LIGHT_BASE_INTENSITIES,
    PREVIEW_LIGHT_DISTANCE,
)


@dataclass(frozen=True)
class MaterialLighting:
    """Material lighting coefficients for the main viewport actor."""

    ambient: float
    diffuse: float
    specular: float
    specular_power: int


def lighting_scale(value: float | int | None) -> float:
    """Return the normalized Display Lighting scale."""
    slider_value = LIGHTING_SLIDER_DEFAULT if value is None else float(value)
    clamped = max(LIGHTING_SLIDER_MIN, min(LIGHTING_SLIDER_MAX, slider_value))
    return clamped / LIGHTING_SLIDER_DEFAULT


def main_material_lighting(value: float | int | None) -> MaterialLighting:
    """Return material coefficients controlled by the Display Lighting slider."""
    scale = lighting_scale(value)
    return MaterialLighting(
        ambient=_scaled_coefficient(MAIN_RENDER_AMBIENT_BASE, scale),
        diffuse=_scaled_coefficient(MAIN_RENDER_DIFFUSE_BASE, scale),
        specular=_scaled_coefficient(MAIN_RENDER_SPECULAR_BASE, scale),
        specular_power=MAIN_RENDER_SPECULAR_POWER,
    )


def preview_light_intensities(value: float | int | None) -> tuple[float, ...]:
    """Return preview light intensities controlled by the Display Lighting slider."""
    scale = lighting_scale(value)
    return tuple(base_intensity * scale for base_intensity in PREVIEW_LIGHT_BASE_INTENSITIES)


def preview_light_positions(azimuth: float, elevation: float) -> tuple[tuple[float, float, float], ...]:
    """Return key, fill, side, and back light positions for the preview rig."""
    key = _key_light_position(azimuth, elevation)
    kx, ky, kz = key
    return (
        key,
        (kx * PREVIEW_FILL_OPPOSING_XY_FACTOR, ky * PREVIEW_FILL_OPPOSING_XY_FACTOR, kz * PREVIEW_FILL_OPPOSING_Z_FACTOR),
        (ky * PREVIEW_FILL_SIDE_FACTOR, -kx * PREVIEW_FILL_SIDE_FACTOR, kz * PREVIEW_FILL_SIDE_Z_FACTOR),
        (0.0, 0.0, PREVIEW_LIGHT_DISTANCE * PREVIEW_BACK_LIGHT_Z_FACTOR),
    )


def apply_preview_light_intensities(lights: Sequence[Any], value: float | int | None) -> bool:
    """Apply Display Lighting intensity to the current preview light objects."""
    active_lights = list(lights)
    intensities = preview_light_intensities(value)
    if len(active_lights) != len(intensities) or any(light is None for light in active_lights):
        return False
    return all(_set_light_intensity(light, intensity) for light, intensity in zip(active_lights, intensities))


def _scaled_coefficient(base_value: float, scale: float) -> float:
    return min(MAIN_RENDER_LIGHTING_MAX_COEFFICIENT, base_value * scale)


def _key_light_position(azimuth: float, elevation: float) -> tuple[float, float, float]:
    return (
        PREVIEW_LIGHT_DISTANCE * math.cos(elevation) * math.cos(azimuth),
        PREVIEW_LIGHT_DISTANCE * math.cos(elevation) * math.sin(azimuth),
        PREVIEW_LIGHT_DISTANCE * math.sin(elevation),
    )


def _set_light_intensity(light: Any, intensity: float) -> bool:
    if hasattr(light, "intensity"):
        light.intensity = intensity
        return True
    setter = getattr(light, "SetIntensity", None)
    if callable(setter):
        setter(intensity)
        return True
    return False
