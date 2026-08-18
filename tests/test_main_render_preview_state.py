"""Behavior coverage for temporary main viewport Render previews."""

from ui_components.main_render_preview_state import MainRenderPreviewState
from ui_components.render_style_constants import MAIN_VIEWPORT_BACKGROUND_RGB


def test_preview_state_preserves_display_controls_after_render_closes() -> None:
    """Closing Render must not restore removed duplicate Display controls."""
    owner = _FakeOwner()
    state = MainRenderPreviewState.capture(owner)
    owner.gradient_enabled = True
    owner.csa_enabled = False
    owner.field_view_enabled = True
    owner.surface_mesh_edges_enabled = False
    owner.orientation_widget.SetEnabled(0)
    orientation_call_count = len(owner.orientation_widget.set_enabled_calls)
    owner.plotter.renderer.camera.position = (9.0, 9.0, 9.0)

    state.restore(owner)

    assert owner.gradient_enabled is True
    assert owner.csa_enabled is False
    assert owner.field_view_enabled is True
    assert owner.surface_mesh_edges_enabled is False
    assert owner.plotter.renderer.camera.position == (1.0, 2.0, 3.0)
    assert owner.plotter.renderer.background == MAIN_VIEWPORT_BACKGROUND_RGB
    assert owner.plotter.renderer.render_pass is None
    assert owner.plotter.renderer.automatic_lights is True
    assert owner.orientation_widget.enabled == 0
    assert len(owner.orientation_widget.set_enabled_calls) == orientation_call_count
    assert owner.apply_calls == [False]
    assert owner.plotter.render_count == 1


class _FakeOwner:
    def __init__(self) -> None:
        self.gradient_enabled = False
        self.csa_enabled = True
        self.field_view_enabled = False
        self.surface_mesh_edges_enabled = True
        self.orientation_widget = _FakeOrientationWidget()
        self.plotter = _FakePlotter()
        self.apply_calls = []

    def apply_render_settings(self, reset_camera: bool) -> None:
        self.apply_calls.append(reset_camera)
        self.plotter.renderer.camera.position = (7.0, 8.0, 9.0)

class _FakePlotter:
    def __init__(self) -> None:
        self.renderer = _FakeRenderer()
        self.render_count = 0

    def render(self) -> None:
        self.render_count += 1


class _FakeOrientationWidget:
    def __init__(self) -> None:
        self.enabled = 1
        self.set_enabled_calls = []

    def GetEnabled(self) -> int:
        return self.enabled

    def SetEnabled(self, enabled: int) -> None:
        self.enabled = enabled
        self.set_enabled_calls.append(enabled)


class _FakeRenderer:
    def __init__(self) -> None:
        self.camera = _FakeCamera()
        self.render_pass = object()
        self.automatic_lights = False
        self.gradient_background = True
        self.background = (0.0, 0.0, 0.0)

    def GetActiveCamera(self):
        return self.camera

    def SetPass(self, render_pass) -> None:
        self.render_pass = render_pass

    def SetAutomaticLightCreation(self, enabled: bool) -> None:
        self.automatic_lights = enabled

    def GradientBackgroundOff(self) -> None:
        self.gradient_background = False

    def SetBackground(self, *background: float) -> None:
        self.background = background


class _FakeCamera:
    def __init__(self) -> None:
        self.position = (1.0, 2.0, 3.0)
        self.focal_point = (0.0, 0.0, 0.0)
        self.view_up = (0.0, 0.0, 1.0)
        self.window_center = (0.0, 0.0)
        self.parallel_projection = True
        self.parallel_scale = 4.0
        self.distance = 5.0
        self.view_angle = 30.0
        self.clipping_range = (0.1, 100.0)

    def GetPosition(self): return self.position
    def GetFocalPoint(self): return self.focal_point
    def GetViewUp(self): return self.view_up
    def GetWindowCenter(self): return self.window_center
    def GetParallelProjection(self): return self.parallel_projection
    def GetParallelScale(self): return self.parallel_scale
    def GetDistance(self): return self.distance
    def GetViewAngle(self): return self.view_angle
    def GetClippingRange(self): return self.clipping_range
    def SetPosition(self, *value): self.position = value
    def SetFocalPoint(self, *value): self.focal_point = value
    def SetViewUp(self, *value): self.view_up = value
    def SetWindowCenter(self, *value): self.window_center = value
    def SetDistance(self, value): self.distance = value
    def SetViewAngle(self, value): self.view_angle = value
    def ParallelProjectionOn(self): self.parallel_projection = True
    def ParallelProjectionOff(self): self.parallel_projection = False
    def SetParallelScale(self, value): self.parallel_scale = value
    def SetClippingRange(self, *value): self.clipping_range = value
