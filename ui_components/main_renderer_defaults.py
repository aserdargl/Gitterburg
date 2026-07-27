"""Main viewport renderer baseline restoration."""

from typing import Any

from ui_components.render_style_constants import MAIN_VIEWPORT_BACKGROUND_RGB


def restore_main_renderer_defaults(renderer: Any) -> None:
    """Restore the renderer without enabling image enhancement passes."""
    renderer.SetPass(None)
    renderer.SetAutomaticLightCreation(True)
    renderer.GradientBackgroundOff()
    renderer.SetBackground(*MAIN_VIEWPORT_BACKGROUND_RGB)

