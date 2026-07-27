"""State snapshot for the temporary main viewport Render preview."""

from dataclasses import dataclass
from typing import Any

from services.render_export import _capture_camera_state, _restore_camera_state

from .main_renderer_defaults import restore_main_renderer_defaults


@dataclass(frozen=True)
class MainRenderPreviewState:
    """Main viewport state that must survive a temporary Render preview."""

    gradient_enabled: bool
    csa_enabled: bool
    field_view_enabled: bool
    surface_mesh_edges_enabled: bool
    orientation_axes_enabled: bool
    camera_state: dict[str, Any] | None

    @classmethod
    def capture(cls, owner) -> "MainRenderPreviewState":
        """Capture the owner state before temporary Render styling starts."""
        camera = _active_camera(owner)
        camera_state = _capture_camera_state(camera) if camera is not None else None
        return cls(
            bool(getattr(owner, "gradient_enabled", False)),
            bool(getattr(owner, "csa_enabled", False)),
            bool(getattr(owner, "field_view_enabled", False)),
            bool(getattr(owner, "surface_mesh_edges_enabled", False)),
            _orientation_axes_enabled(owner),
            camera_state,
        )

    def restore(self, owner) -> None:
        """Restore the main viewport and its shared display controls."""
        _restore_owner_flags(owner, self)
        _sync_owner_controls(owner)
        _restore_main_render(owner)
        _restore_orientation_axes(owner, self.orientation_axes_enabled)
        _restore_owner_camera(owner, self.camera_state)
        _render_owner(owner)


def _restore_owner_flags(owner, state: MainRenderPreviewState) -> None:
    owner.gradient_enabled = state.gradient_enabled
    owner.csa_enabled = state.csa_enabled
    owner.field_view_enabled = state.field_view_enabled
    owner.surface_mesh_edges_enabled = state.surface_mesh_edges_enabled


def _sync_owner_controls(owner) -> None:
    scalar_sync = getattr(owner, "_update_gradient_button_state", None)
    edge_sync = getattr(owner, "_set_surface_mesh_edge_buttons_state", None)
    if callable(scalar_sync):
        scalar_sync()
    if callable(edge_sync):
        edge_sync(bool(owner.surface_mesh_edges_enabled))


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


def _orientation_axes_enabled(owner) -> bool:
    widget = getattr(owner, "orientation_widget", None)
    return bool(widget.GetEnabled()) if widget is not None else False


def _restore_orientation_axes(owner, enabled: bool) -> None:
    widget = getattr(owner, "orientation_widget", None)
    if widget is not None:
        widget.SetEnabled(int(enabled))


def _active_camera(owner):
    renderer = _owner_renderer(owner)
    return renderer.GetActiveCamera() if renderer is not None else None


def _owner_renderer(owner):
    plotter = getattr(owner, "plotter", None)
    return getattr(plotter, "renderer", None)
