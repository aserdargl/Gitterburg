import unittest

from ui_components.camera_view_orientation import camera_direction
from ui_components.render_camera_constants import ORTHO_CAMERA_VIEW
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

    def test_finish_render_view_keeps_orthographic_projection(self) -> None:
        """Generate updates must not restore the old perspective Iso path."""
        renderer = _RendererHarness()
        renderer._finish_render_view(False, (2.0, 4.0, 6.0, 8.0, 10.0, 12.0))

        self.assertEqual((3.0, 7.0, 11.0), renderer.camera.focal_point)
        self.assertTrue(renderer.camera.parallel_projection)
        self.assertGreater(renderer.camera.parallel_scale, 0.0)
        self.assertEqual(1, renderer.plotter.render_count)
        self.assertEqual(1, renderer.refresh_count)
        self.assertEqual([], renderer.view_resets)

    def test_finish_render_view_hides_initial_origin_reference(self) -> None:
        """Every successful object render must leave the initial reference hidden."""
        renderer = _RendererHarness()
        renderer.origin_reference_scene = _FakeOriginReferenceScene()
        renderer._finish_render_view(False, (2.0, 4.0, 6.0, 8.0, 10.0, 12.0))

        self.assertEqual(1, renderer.origin_reference_scene.hide_count)

    def test_projection_policy_keeps_iso_orthographic_in_normal_mode(self) -> None:
        """The central policy must not retain a mode-specific perspective fallback."""
        renderer = _RendererHarness()
        renderer._apply_camera_projection_policy("Iso", (0.0, 2.0, 0.0, 4.0, 0.0, 6.0))

        self.assertTrue(renderer.camera.parallel_projection)
        self.assertGreater(renderer.camera.parallel_scale, 0.0)

    def test_chunked_camera_bounds_include_every_generated_part(self) -> None:
        """View buttons must frame the final product instead of its first slab."""
        renderer = _RendererHarness()
        renderer.current_mesh_parts = [
            _MeshPart((0.0, 4.0, -2.0, 2.0, 0.0, 1.0)),
            _MeshPart((0.0, 4.0, -2.0, 2.0, 8.0, 10.0)),
        ]
        renderer.current_model = _ChunkedModel()

        self.assertEqual((0.0, 4.0, -2.0, 2.0, 0.0, 10.0), renderer._camera_bounds())

    def test_view_button_centers_the_complete_chunked_product(self) -> None:
        """Canonical views must target the combined final-product center."""
        renderer = _RendererHarness()
        renderer.current_mesh = _MeshPart((0.0, 4.0, -2.0, 2.0, 0.0, 1.0))
        renderer.current_mesh_parts = [
            renderer.current_mesh,
            _MeshPart((0.0, 4.0, -2.0, 2.0, 8.0, 10.0)),
        ]
        renderer.current_model = _ChunkedModel()

        RenderCameraSceneMixin.set_camera_view(renderer, "Top")

        self.assertEqual((2.0, 0.0, 5.0), renderer.camera.focal_point)
        self.assertEqual((0.0, 4.0, -2.0, 2.0, 0.0, 10.0), renderer.renderer.camera_bounds)

    def test_ortho_button_uses_the_render_presentation_direction(self) -> None:
        """The toolbar ORTHO action must keep the established Render angle."""
        renderer = _RendererHarness()
        bounds = (0.0, 20.0, -10.0, 30.0, 0.0, 120.0)
        renderer.current_mesh = _MeshPart(bounds)

        RenderCameraSceneMixin.set_camera_view(renderer, ORTHO_CAMERA_VIEW)

        direction = camera_direction(ORTHO_CAMERA_VIEW)
        expected = tuple(center + 336.0 * value for center, value in zip((10.0, 10.0, 60.0), direction))
        for expected_value, actual_value in zip(expected, renderer.camera.position):
            self.assertAlmostEqual(expected_value, actual_value)
        self.assertEqual((10.0, 10.0, 60.0), renderer.camera.focal_point)
        self.assertEqual((0.0, 0.0), renderer.camera.window_center)
        self.assertEqual(bounds, renderer.renderer.camera_bounds)
        self.assertEqual(renderer.renderer.fitted_parallel_scale, renderer.camera.parallel_scale)
        self.assertTrue(renderer.camera.parallel_projection)

    def test_iso_button_follows_the_custom_object_orientation(self) -> None:
        """ISO must use the user-defined camera basis."""
        renderer = _custom_orientation_renderer()
        RenderCameraSceneMixin.set_camera_view(renderer, "Iso")

        self.assertEqual((-23.0, 33.0, 33.0), renderer.camera.position)
        self.assertEqual((0.0, 0.0, 1.0), renderer.camera.view_up)

    def test_ortho_button_follows_the_custom_object_orientation(self) -> None:
        """ORTHO must use the user-defined camera basis."""
        renderer = _custom_orientation_renderer()
        RenderCameraSceneMixin.set_camera_view(renderer, ORTHO_CAMERA_VIEW)
        direction = camera_direction(ORTHO_CAMERA_VIEW)
        expected = (5.0 - 28.0 * direction[1], 5.0 + 28.0 * direction[0], 5.0 + 28.0 * direction[2])

        for expected_value, actual_value in zip(expected, renderer.camera.position):
            self.assertAlmostEqual(expected_value, actual_value)
        self.assertEqual((0.0, 0.0, 1.0), renderer.camera.view_up)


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


class _FakeOriginReferenceScene:
    def __init__(self) -> None:
        self.hide_count = 0

    def hide(self) -> None:
        self.hide_count += 1


class _MeshPart:
    def __init__(self, bounds) -> None:
        self.bounds = bounds


class _ChunkedModel:
    mesh_chunks = (object(), object())


def _custom_orientation_renderer() -> _RendererHarness:
    renderer = _RendererHarness()
    renderer.current_mesh = _MeshPart((0.0, 10.0, 0.0, 10.0, 0.0, 10.0))
    renderer.custom_camera_views = {
        "Side": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        "Front": ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        "Top": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
    }
    return renderer


class _FakeRenderer:
    def __init__(self, camera) -> None:
        self.camera = camera
        self.clipping_bounds = None
        self.camera_bounds = None
        self.fitted_parallel_scale = 73.0

    def GetActiveCamera(self):
        return self.camera

    def ResetCameraClippingRange(self, *bounds) -> None:
        self.clipping_bounds = tuple(bounds)

    def ResetCamera(self, *bounds) -> None:
        self.camera_bounds = tuple(bounds)
        self.camera.SetParallelScale(self.fitted_parallel_scale)


class _FakeCamera:
    def __init__(self) -> None:
        self.focal_point = (0.0, 0.0, 0.0)
        self.position = (0.0, 0.0, 10.0)
        self.window_center = (0.3, -0.2)
        self.parallel_projection = False
        self.parallel_scale = 0.0
        self.view_up = (0.0, 1.0, 0.0)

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

    def SetViewUp(self, *values) -> None:
        self.view_up = tuple(float(value) for value in values)

    def ParallelProjectionOn(self) -> None:
        self.parallel_projection = True

    def SetParallelScale(self, value) -> None:
        self.parallel_scale = float(value)


if __name__ == "__main__":
    unittest.main()
