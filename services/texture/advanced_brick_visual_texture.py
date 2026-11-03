"""Procedural image texture for topology-preserving brick previews."""

from __future__ import annotations

import numpy as np

from services.texture.advanced_brick_visual_constants import (
    ADVANCED_BRICK_BEVEL_RATIO,
    ADVANCED_BRICK_EDGE_DARKENING,
    ADVANCED_BRICK_EDGE_HIGHLIGHT,
    ADVANCED_BRICK_MORTAR_DARKENING,
    ADVANCED_BRICK_TEXTURE_HEIGHT,
    ADVANCED_BRICK_TEXTURE_WIDTH,
)


def build_advanced_brick_visual_texture(pattern, color: str, bounds=None) -> np.ndarray:
    """Return a repeating shaded brick image without geometric displacement."""
    x_values, y_values = _physical_texture_grid(pattern, bounds)
    if pattern.kind != "brick":
        from services.texture.architectural_patterns import architectural_preview_heights
        heights = architectural_preview_heights(x_values, y_values, pattern)
        slope_y, slope_x = np.gradient(heights)
        light = np.clip(0.65 + heights * 0.35 - slope_x * 3 - slope_y * 3, 0.25, 1.2)
        light[heights == 0] = ADVANCED_BRICK_MORTAR_DARKENING
        return np.clip(_hex_rgb(color) * light[..., None], 0, 255).astype(np.uint8)
    local_x, local_y = _brick_local_coordinates(x_values, y_values, pattern)
    brick_mask = (local_x <= pattern.width_mm) & (local_y <= pattern.height_mm)
    image = np.empty((*brick_mask.shape, 3), dtype=np.uint8)
    base_color = _hex_rgb(color)
    image[:] = np.clip(base_color * ADVANCED_BRICK_MORTAR_DARKENING, 0, 255)
    image[brick_mask] = _shaded_brick_pixels(local_x, local_y, brick_mask, pattern, base_color)
    return image


def _physical_texture_grid(pattern, bounds=None) -> tuple[np.ndarray, np.ndarray]:
    """Return physical coordinates for one two-row repeating image tile."""
    from services.texture.architectural_patterns import texture_periods
    width, height = texture_periods(pattern)
    if bounds is not None:
        left, right, bottom, top = bounds
        return np.meshgrid(np.linspace(left, right, ADVANCED_BRICK_TEXTURE_WIDTH),
                           np.linspace(bottom, top, ADVANCED_BRICK_TEXTURE_HEIGHT))
    x_axis = np.linspace(0.0, width, ADVANCED_BRICK_TEXTURE_WIDTH, endpoint=False)
    y_axis = np.linspace(0.0, height, ADVANCED_BRICK_TEXTURE_HEIGHT, endpoint=False)
    return np.meshgrid(x_axis, y_axis)


def _brick_local_coordinates(x_values, y_values, pattern) -> tuple[np.ndarray, np.ndarray]:
    """Return staggered coordinates inside each brick-and-joint period."""
    row_index = np.floor(y_values / pattern.vertical_period_mm()).astype(int)
    row_shift = np.where(row_index % 2, pattern.width_mm * 0.5, 0.0)
    local_x = np.mod(x_values + row_shift, pattern.horizontal_period_mm())
    local_y = np.mod(y_values, pattern.vertical_period_mm())
    return local_x, local_y


def _shaded_brick_pixels(local_x, local_y, mask, pattern, base_color) -> np.ndarray:
    """Shade brick edges to provide a texture-only relief impression."""
    size = min(pattern.width_mm, pattern.height_mm)
    bevel = max(size * ADVANCED_BRICK_BEVEL_RATIO, np.finfo(float).eps)
    left = np.clip(local_x / bevel, 0.0, 1.0)
    top = np.clip(local_y / bevel, 0.0, 1.0)
    right = np.clip((pattern.width_mm - local_x) / bevel, 0.0, 1.0)
    bottom = np.clip((pattern.height_mm - local_y) / bevel, 0.0, 1.0)
    light = 1.0 + ADVANCED_BRICK_EDGE_HIGHLIGHT * (2.0 - left - top)
    light -= ADVANCED_BRICK_EDGE_DARKENING * (2.0 - right - bottom)
    shaded = np.clip(base_color * light[..., np.newaxis], 0, 255).astype(np.uint8)
    return shaded[mask]


def _hex_rgb(color: str) -> np.ndarray:
    """Convert one validated or fallback hex color into an RGB vector."""
    value = color.lstrip("#")
    if len(value) != 6:
        value = "C2410C"
    return np.asarray([int(value[index:index + 2], 16) for index in (0, 2, 4)], dtype=float)
