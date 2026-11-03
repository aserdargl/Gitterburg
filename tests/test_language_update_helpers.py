from __future__ import annotations

from types import SimpleNamespace
import unittest

from services.texture.surface_style_catalog import (
    TEXTURE_RELIEF_OPTIONS,
    TEXTURE_ROUGHNESS_OPTIONS,
)
from ui_components.language_update_helpers import apply_mode_page_language


class _PageBuilder:
    def __init__(self) -> None:
        self.subtitle_calls: list[str] = []
        self.twist_calls: list[str] = []

    def _subtitle_for_mode(self, mode: str) -> str:
        self.subtitle_calls.append(mode)
        return f"{mode} subtitle"

    def _update_twist_ui_for_mode(self, mode: str) -> None:
        self.twist_calls.append(mode)


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class LanguageUpdateHelpersTest(unittest.TestCase):
    """Regression tests for language update helper extraction."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def test_main_ui_delegates_repeated_language_sections(self):
        from unittest.mock import patch
        from localization import UI_LABELS

        w = self.window
        module = "ui_components.main_window_language_audio_mixin"
        with (
            patch(module + ".apply_sequential_region_language") as sequential,
            patch(module + ".apply_texture_studio_language") as texture,
            patch(module + ".apply_mode_page_language") as pages,
        ):
            w.set_language("EN")
        sequential.assert_called_once_with(w, UI_LABELS["EN"], False)
        texture.assert_called_once_with(w, False)
        self.assertIs(w, pages.call_args.args[0])
        self.assertEqual(UI_LABELS["EN"], pages.call_args.args[1])

    def test_texture_pattern_labels_are_single_source(self) -> None:
        """Relief and Roughness labels must remain purpose-specific."""
        self.assertEqual("Striped Wave", TEXTURE_RELIEF_OPTIONS[0])
        self.assertEqual("Perlin Noise", TEXTURE_ROUGHNESS_OPTIONS[0])

    def test_mode_language_allows_pages_without_optional_meta(self) -> None:
        """Mode language updates must allow pages without subtitle metadata."""
        page_builder = _PageBuilder()
        app = SimpleNamespace(
            current_language="EN",
            all_modes=["Weierstrass"],
            page_meta={"Weierstrass": {"title": object(), "groups": []}},
            page_builder=page_builder,
            twist_controls={},
        )

        apply_mode_page_language(app, {"custom_placeholder": ""}, {})

        self.assertEqual([], page_builder.subtitle_calls)


if __name__ == "__main__":
    unittest.main()
