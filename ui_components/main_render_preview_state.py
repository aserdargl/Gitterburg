"""State snapshot for the temporary main viewport Render preview."""

from dataclasses import dataclass
from typing import Any

from services.render_export import _capture_camera_state, _restore_camera_state

from .main_renderer_defaults import restore_main_renderer_defaults


@dataclass(frozen=True)
class MainRenderPreviewState:
    """Main viewport state that must survive a temporary Render preview."""

    camera_state: dict[str, Any] | None

    @classmethod
    def capture(cls, owner) -> "MainRenderPreviewState":
        """Capture the owner state before temporary Render styling starts."""
        camera = _active_camera(owner)
        camera_state = _capture_camera_state(camera) if camera is not None else None
        return cls(camera_state)

    def restore(self, owner) -> None:
        """Restore the main viewport and its shared display controls."""
        _restore_main_render(owner)
        _restore_owner_camera(owner, self.camera_state)
        _render_owner(owner)


def _restore_main_render(owner) -> None:
    renderer = _owner_renderer(owner)
    if renderer is not None:
        restore_main_renderer_defaults(renderer)
    apply_settings = getattr(owner, "apply_render_settings", None)
    if callable(apply_settings):
        apply_settings(reset_camera=False)


def _restore_owner_camera(owner, camera_state: dict[str, Any] | None) -> None:
    camera = _active_camera(owner)
    if camera is not None and camera_state is not None:
        _restore_camera_state(camera, camera_state)


def _render_owner(owner) -> None:
    plotter = getattr(owner, "plotter", None)
    if plotter is not None:
        plotter.render()


def _active_camera(owner):
    renderer = _owner_renderer(owner)
    return renderer.GetActiveCamera() if renderer is not None else None


def _owner_renderer(owner):
    plotter = getattr(owner, "plotter", None)
    return getattr(plotter, "renderer", None)
