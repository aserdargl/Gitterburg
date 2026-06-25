import unittest

from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin


class RenderCameraPivotTests(unittest.TestCase):
    """Regression tests for viewport orbit pivot synchronization."""

    def test_non_reset_render_moves_camera_pivot_to_new_mesh_center(self) -> None:
        """Replacing a mesh without reset must not keep the previous orbit center."""
        renderer = _RendererHarness()
        renderer._sync_camera_pivot_to_bounds((10.0, 20.0, -2.0, 6.0, 4.0, 8.0))

        self.assertEqual((15.0, 2.0, 6.0), renderer.camera.focal_point)
        self.assertEqual((15.0, 2.0, 16.0), renderer.camera.position)
        self.assertEqual((0.0, 0.0), renderer.camera.window_center)
        self.assertEqual((10.0, 20.0, -2.0, 6.0, 4.0, 8.0), renderer.renderer.clipping_bounds)

    def test_finish_render_view_uses_pivot_sync_without_iso_reset(self) -> None:
        """The non-reset render path must not rely on a later preset click."""
        renderer = _RendererHarness()
        renderer._finish_render_view(False, (2.0, 4.0, 6.0, 8.0, 10.0, 12.0))

        self.assertEqual((3.0, 7.0, 11.0), renderer.camera.focal_point)
        self.assertFalse(renderer.camera.parallel_projection)
        self.assertEqual(1, renderer.plotter.render_count)
        self.assertEqual(1, renderer.refresh_count)
        self.assertEqual([], renderer.view_resets)

    def test_cad_finish_render_keeps_iso_orthographic(self) -> None:
        """CAD render updates must not restore the old perspective Iso path."""
        renderer = _RendererHarness()
        renderer.current_mode = "Region Studio"
        renderer._finish_render_view(False, (2.0, 4.0, 6.0, 8.0, 10.0, 12.0))

        self.assertTrue(renderer.camera.parallel_projection)
        self.assertGreater(renderer.camera.parallel_scale, 0.0)


class _RendererHarness(RenderCameraSceneMixin):
    def __init__(self) -> None:
        self.camera = _FakeCamera()
        self.renderer = _FakeRenderer(self.camera)
        self.plotter = _FakePlotter(self.renderer)
        self.refresh_count = 0
        self.view_resets = []
        self.current_mode = "Normal"

    def _refresh_embedded_preview(self) -> None:
        self.refresh_count += 1

    def set_camera_view(self, view_name: str) -> None:
        self.view_resets.append(view_name)


class _FakePlotter:
    def __init__(self, renderer) -> None:
        self.renderer = renderer
        self.render_count = 0

    def render(self) -> None:
        self.render_count += 1


class _FakeRenderer:
    def __init__(self, camera) -> None:
        self.camera = camera
        self.clipping_bounds = None

    def GetActiveCamera(self):
        return self.camera

    def ResetCameraClippingRange(self, *bounds) -> None:
        self.clipping_bounds = tuple(bounds)


class _FakeCamera:
    def __init__(self) -> None:
        self.focal_point = (0.0, 0.0, 0.0)
        self.position = (0.0, 0.0, 10.0)
        self.window_center = (0.3, -0.2)
        self.parallel_projection = False
        self.parallel_scale = 0.0

    def GetFocalPoint(self):
        return self.focal_point

    def GetPosition(self):
        return self.position

    def SetFocalPoint(self, *values) -> None:
        self.focal_point = tuple(float(value) for value in values)

    def SetPosition(self, *values) -> None:
        self.position = tuple(float(value) for value in values)

    def SetWindowCenter(self, x, y) -> None:
        self.window_center = (float(x), float(y))

    def ParallelProjectionOn(self) -> None:
        self.parallel_projection = True

    def ParallelProjectionOff(self) -> None:
        self.parallel_projection = False

    def SetParallelScale(self, value) -> None:
        self.parallel_scale = float(value)


if __name__ == "__main__":
    unittest.main()
