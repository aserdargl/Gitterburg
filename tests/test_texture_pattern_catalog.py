from source_behavior_fixtures import texture_page_factory as texture_page_factory
"""Regression coverage for separate Texture and Pattern workspaces."""

import unittest
from pathlib import Path

import numpy as np

from services.texture.height_sampler_catalog import HEIGHT_SAMPLERS
from services.texture.surface_style_catalog import (
    TEXTURE_OPERATIONS,
    TEXTURE_RELIEF_OPTIONS,
    TEXTURE_RELIEF_TYPES,
    TEXTURE_ROUGHNESS_OPTIONS,
    TEXTURE_ROUGHNESS_TYPES,
    TEXTURE_WORKSPACE_MODES,
)

ROOT = Path(__file__).resolve().parents[1]


class TexturePatternCatalogTests(unittest.TestCase):
    """Verify that every retained texture pattern uses the shared displacement path."""

    def test_pattern_labels_map_to_supported_displacement_types(self) -> None:
        """Texture Studio must retain stone and fur after removing the Surface sub-tab."""
        self.assertEqual(len(TEXTURE_RELIEF_OPTIONS), len(TEXTURE_RELIEF_TYPES))
        self.assertEqual(len(TEXTURE_ROUGHNESS_OPTIONS), len(TEXTURE_ROUGHNESS_TYPES))
        self.assertEqual(
            {"stripes", "bricks", "hexagons", "dots", "grid", "knurling", "weave", "diamonds", "custom", "circle", "square", "hexagon", "triangle"},
            set(TEXTURE_RELIEF_TYPES),
        )
        self.assertEqual(
            {"noise", "stone", "fur", "voronoi", "leather", "hammered", "wood", "carbon", "ripples"},
            set(TEXTURE_ROUGHNESS_TYPES),
        )

    def test_texture_and_pattern_remain_separate_active_pages(self) -> None:
        """Pattern must not return as an operation nested inside Texture Studio."""
        self.assertEqual({"Texture Studio", "Pattern"}, TEXTURE_WORKSPACE_MODES)
        self.assertEqual(("relief", "roughness", "equation", "coating"), TEXTURE_OPERATIONS)


    def test_all_procedural_effects_return_normalized_height_values(self) -> None:
        """Every catalog effect must produce a finite printable height field."""
        coordinates = np.linspace(0.0, 1.0, 8)
        expected_types = (set(TEXTURE_RELIEF_TYPES) | set(TEXTURE_ROUGHNESS_TYPES)) - {"custom"}
        self.assertEqual(expected_types, set(HEIGHT_SAMPLERS))
        for sampler in HEIGHT_SAMPLERS.values():
            heights = sampler(coordinates, coordinates, 3.0)
            self.assertTrue(np.isfinite(heights).all())
            self.assertTrue(np.all((0.0 <= heights) & (heights <= 1.0)))


def test_each_texture_sub_tab_uses_the_shared_stl_export_button(texture_page_factory):
    from PySide6.QtWidgets import QPushButton
    from ui_components.texture_actions_dock import register_texture_action_buttons
    owner, page = texture_page_factory()
    pattern = owner.page_builder.create_mode_page("Pattern")
    owner.layout().addWidget(pattern)
    owner.sticky_preview_btn = QPushButton("P", owner)
    owner.sticky_generate_btn = QPushButton("Apply", owner)
    owner.sticky_output_btn = QPushButton("Output", owner)
    register_texture_action_buttons(owner)
    for mode in ("Texture Studio", "Pattern"):
        assert owner.inputs[f"{mode}_export_btn"] is owner.sticky_output_btn
    button = owner.page_builder._make_texture_stl_export_button()
    button.setParent(owner)
    button.click()
    owner.save_current_surface_mesh.assert_called_once_with()
