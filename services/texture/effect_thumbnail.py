"""Procedural thumbnail images for Texture Studio effects."""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from services.texture.height_sampler_catalog import HEIGHT_SAMPLERS


@lru_cache(maxsize=32)
def build_effect_thumbnail(texture_type: str, size: int = 48) -> np.ndarray:
    """Return one cached RGB relief thumbnail for an effect type."""
    if texture_type == "custom":
        return _custom_thumbnail(size)
    sampler = HEIGHT_SAMPLERS[texture_type]
    coordinates = np.linspace(0.0, 1.0, size, endpoint=False)
    u_values, v_values = np.meshgrid(coordinates, coordinates)
    return _shade_height(sampler(u_values, v_values, _thumbnail_scale(texture_type)))


def _shade_height(height: np.ndarray) -> np.ndarray:
    gradient_y, gradient_x = np.gradient(height)
    light = np.clip(0.72 - gradient_x * 2.2 - gradient_y * 1.5, 0.2, 1.0)
    base = np.stack((64.0 + height * 78.0, 91.0 + height * 93.0, 114.0 + height * 104.0), axis=2)
    return np.asarray(np.clip(base * light[:, :, None], 0.0, 255.0), dtype=np.uint8)


def _custom_thumbnail(size: int) -> np.ndarray:
    coordinates = np.indices((size, size)).sum(axis=0)
    checker = ((coordinates // max(2, size // 8)) % 2).astype(float)
    return _shade_height(0.25 + checker * 0.65)


def _thumbnail_scale(texture_type: str) -> float:
    return {"bricks": 3.0, "fur": 1.4, "stripes": 1.0}.get(texture_type, 3.0)
