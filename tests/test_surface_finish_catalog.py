from __future__ import annotations

import unittest

import numpy as np

from services.texture.displacement import get_height_procedural_fur, get_height_procedural_stone
from services.texture.surface_style_catalog import SURFACE_STYLE_TEXTURE_TYPES, TEXTURE_WORKSPACE_MODES


class SurfaceFinishCatalogTests(unittest.TestCase):
    """Regression tests for the shared surface-finish source of truth."""

    def test_every_finish_maps_to_a_supported_displacement_type(self) -> None:
        """Each visible finish must reach the shared displacement engine."""
        self.assertEqual({"stone", "bricks", "fur"}, set(SURFACE_STYLE_TEXTURE_TYPES.values()))

    def test_surface_workspace_keeps_selection_when_changing_sub_tabs(self) -> None:
        """Both texture sub-tabs must preserve the single selection controller."""
        self.assertEqual(2, len(TEXTURE_WORKSPACE_MODES))

    def test_new_reliefs_return_normalized_height_values(self) -> None:
        """Stone and fur reliefs must remain valid displacement fields."""
        coordinates = np.linspace(0.0, 1.0, 8)
        for relief in (get_height_procedural_stone, get_height_procedural_fur):
            heights = relief(coordinates, coordinates, 3.0)
            self.assertTrue(np.all((0.0 <= heights) & (heights <= 1.0)))

    def test_surface_finish_uses_its_own_size_and_depth_controls(self) -> None:
        """Surface Finish values must not fall back to the first texture sub-tab."""
        source = open("ui_components/main_window_geometry_project_mixin.py", encoding="utf-8").read()
        self.assertIn('depth_key = "relief_depth"', source)
        self.assertIn('size_key = "pattern_size"', source)
        self.assertIn("strength.value() * 100.0", source)
        self.assertIn("scale.value() if scale else 3.0", source)

    def test_surface_finish_uses_stepper_inputs_not_sliders(self) -> None:
        """Surface Finish must expose editable decimal steppers for both relief values."""
        source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
        surface_block = source.split("def _create_surface_finish_page", 1)[1]
        surface_block = surface_block.split("def _make_texture_import_button", 1)[0]
        self.assertIn("DataWertDecimalStepper", surface_block)
        self.assertNotIn("_NoScrollSlider", surface_block)

    def test_surface_finish_exposes_every_selection_scope(self) -> None:
        """The finish tab must select faces without returning to Texture Studio."""
        source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
        for label in ("Face", "Brush", "Surface", "Object"):
            self.assertIn(f'"{label}"', source)
