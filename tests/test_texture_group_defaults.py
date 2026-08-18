"""Regression coverage for Texture Studio group defaults."""

import inspect

from ui_components.texture_studio_mixin import TextureStudioPageMixin


def test_texture_input_groups_do_not_start_collapsed() -> None:
    """Texture page construction must not override the shared expanded default."""
    source = inspect.getsource(TextureStudioPageMixin._create_texture_studio_page)

    assert ".setChecked(False)" not in source

