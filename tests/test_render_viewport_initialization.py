"""Regression coverage for lazy 3D preview initialization."""

import pytest

from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin


class _ViewportHost(RenderCameraSceneMixin):
    def __init__(self, initializer=None):
        self.plotter = None
        self._initializer = initializer

    def _initialize_preview_viewport(self) -> None:
        if self._initializer is not None:
            self._initializer(self)


def test_render_viewport_is_initialized_before_direct_rendering() -> None:
    """Texture imports must not render against an uninitialized plotter."""
    host = _ViewportHost(lambda window: setattr(window, "plotter", object()))

    host._ensure_render_viewport()

    assert host.plotter is not None


def test_unavailable_viewport_has_a_clear_error() -> None:
    """Failed viewport setup must not become a NoneType render error."""
    with pytest.raises(RuntimeError, match="3D preview viewport is unavailable"):
        _ViewportHost()._ensure_render_viewport()
