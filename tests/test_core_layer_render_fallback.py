from __future__ import annotations

import unittest

import numpy as np

from services.model_service_constants import (
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
)
from ui_components.render_scalar_mixin import _physical_core_overlay_colors


class CoreLayerRenderFallbackTest(unittest.TestCase):
    """Regression checks for Core Layers render fallback coloring."""

    def test_coating_faces_use_structure_material_color(self) -> None:
        """Physical Core Layer coating faces must use their structure material color."""
        colors = _physical_core_overlay_colors(
            _FakePv(),
            _structures(),
            np.asarray([[10.0, 10.0, 10.0], [16.0, 10.0, 10.0], [19.0, 10.0, 10.0]], dtype=np.float32),
            (0.0, 20.0, 0.0, 20.0, 0.0, 10.0),
            3,
        )

        np.testing.assert_array_equal(colors[0, :3], np.asarray([255, 0, 0], dtype=np.uint8))
        np.testing.assert_array_equal(colors[1, :3], np.asarray([0, 0, 255], dtype=np.uint8))
        np.testing.assert_array_equal(colors[2, :3], np.asarray([0, 0, 255], dtype=np.uint8))


def _structures() -> list[dict[str, object]]:
    return [
        _structure("#FF0000", 0.0, 5.0),
        _structure("#0000FF", 5.0, 8.0),
    ]


def _structure(color: str, start: float, end: float) -> dict[str, object]:
    return {
        "color": color,
        CORE_LAYER_RANGE_FROM_KEY: start,
        CORE_LAYER_RANGE_TO_KEY: end,
        CORE_LAYER_HEIGHT_Z_KEY: 10.0,
    }


class _FakePv:
    Color = lambda self, value: _FakeColor(value)


class _FakeColor:
    def __init__(self, value: str) -> None:
        raw = value.strip().lstrip("#")
        self.float_rgb = tuple(int(raw[index:index + 2], 16) / 255.0 for index in range(0, 6, 2))


if __name__ == "__main__":
    unittest.main()
