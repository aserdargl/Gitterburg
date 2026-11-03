"""Shared physical motifs for Architectural previews and printable shells."""

from dataclasses import dataclass

import numpy as np


ARCHITECTURAL_LABELS = {"brick": "Brick", "roof_tiles": "Roof Tiles", "stone_wall": "Stone Wall"}
STONE_REPEAT = 4
ROOF_REPEAT_ROWS = 2
PROFILE_SUBDIVISIONS = 8


@dataclass(frozen=True)
class ArchitecturalTile:
    """One counterclockwise footprint in patch-local millimeters."""

    outline: np.ndarray
    bounds: tuple[float, float, float, float]
    variation: float = 0.0


def texture_periods(pattern):
    """Return the physical repeat shared by UVs and the preview image."""
    repeat = STONE_REPEAT if pattern.kind == "stone_wall" else 1
    rows = STONE_REPEAT if pattern.kind == "stone_wall" else ROOF_REPEAT_ROWS
    return pattern.horizontal_period_mm() * repeat, pattern.vertical_period_mm() * rows


def architectural_tiles(bounds, pattern):
    """Yield deterministic roof or dressed-stone footprints covering bounds."""
    if pattern.kind == "stone_wall":
        from services.texture.stone_wall_pattern import stone_tiles
        yield from stone_tiles(bounds, pattern)
        return
    left, right, bottom, top = bounds
    px, py = pattern.horizontal_period_mm(), pattern.vertical_period_mm()
    for row in range(int(np.floor(bottom / py)), int(np.ceil(top / py))):
        shift = (row % 2) * px * 0.5
        for column in range(int(np.floor((left + shift) / px)) - 1, int(np.ceil((right + shift) / px)) + 1):
            u0, v0 = column * px - shift, row * py
            variation = ((column % STONE_REPEAT) * 3 + (row % STONE_REPEAT) * 5) % 11 / 10.0
            width = pattern.width_mm
            tile_bounds = (u0, u0 + width, v0, v0 + pattern.height_mm)
            if tile_bounds[1] > left and u0 < right:
                yield ArchitecturalTile(_outline(tile_bounds, pattern.kind, variation), tile_bounds, variation)


def _outline(bounds, kind, variation):
    left, right, bottom, top = bounds
    if kind == "roof_tiles":
        return np.array(((left, bottom), (right, bottom), (right, top), (left, top)))
    chip = min(right - left, top - bottom) * (0.12 + variation * 0.12)
    return np.array(((left + chip, bottom), (right - chip * 0.6, bottom),
                     (right, bottom + chip), (right, top - chip * 0.7),
                     (right - chip, top), (left + chip * 0.8, top),
                     (left, top - chip), (left, bottom + chip * 0.6)))


def tile_profile(u, v, tile, kind):
    """Return normalized curved tile or rough stone relief, in [0, 1]."""
    left, right, bottom, top = tile.bounds
    x, y = (u - left) / (right - left), (v - bottom) / (top - bottom)
    if kind == "roof_tiles":
        return np.clip(0.18 + 0.57 * np.sin(np.pi * np.clip(x, 0, 1)) + 0.25 * (1 - y), 0, 1)
    from services.texture.stone_wall_pattern import stone_profile
    return stone_profile(x, y, tile.variation)


def architectural_preview_heights(u, v, pattern):
    """Rasterize the same footprints and profiles used for STL generation."""
    heights = np.zeros_like(u)
    bounds = (float(u.min()), float(u.max()), float(v.min()), float(v.max()))
    for tile in architectural_tiles(bounds, pattern):
        inside = np.ones(u.shape, dtype=bool)
        for start, end in zip(tile.outline, np.roll(tile.outline, -1, axis=0)):
            edge = end - start
            inside &= edge[0] * (v - start[1]) - edge[1] * (u - start[0]) >= -1e-9
        heights[inside] = tile_profile(u[inside], v[inside], tile, pattern.kind)
    return heights
