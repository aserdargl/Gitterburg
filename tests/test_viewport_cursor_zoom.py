from __future__ import annotations

import unittest

import numpy as np

from ui_components.viewport_cursor_zoom import ViewportCursorZoomController


class ViewportCursorZoomTests(unittest.TestCase):
    """Protect mouse-pointer anchored orthographic zoom."""

    def test_zoom_keeps_pointer_world_coordinate_fixed(self) -> None:
        """Changing scale must translate the camera toward the cursor anchor."""
        camera = _Camera()
        renderer = _Renderer(camera)
        controller = ViewportCursorZoomController(2.0, 120, 1e-6)
        before = renderer.world_at(40.0, 20.0)

        handled = controller.zoom(renderer, 40.0, 20.0, 120)

        self.assertTrue(handled)
        np.testing.assert_allclose(before, renderer.world_at(40.0, 20.0))
        self.assertEqual(5.0, camera.parallel_scale)
        self.assertEqual(1, renderer.window.render_count)

    def test_perspective_camera_uses_native_wheel_fallback(self) -> None:
        """The controller must leave unsupported perspective zoom untouched."""
        camera = _Camera(parallel=False)
        renderer = _Renderer(camera)
        controller = ViewportCursorZoomController(2.0, 120, 1e-6)

        self.assertFalse(controller.zoom(renderer, 40.0, 20.0, 120))
        self.assertEqual(10.0, camera.parallel_scale)


class _Camera:
    def __init__(self, parallel: bool = True) -> None:
        self.parallel = parallel
        self.parallel_scale = 10.0
        self.focal = np.zeros(3)
        self.position = np.array((0.0, 0.0, 10.0))

    def GetParallelProjection(self):
        return self.parallel

    def GetParallelScale(self):
        return self.parallel_scale

    def SetParallelScale(self, value) -> None:
        self.parallel_scale = value

    def GetFocalPoint(self):
        return tuple(self.focal)

    def SetFocalPoint(self, *values) -> None:
        self.focal = np.asarray(values)

    def GetPosition(self):
        return tuple(self.position)

    def SetPosition(self, *values) -> None:
        self.position = np.asarray(values)


class _Renderer:
    def __init__(self, camera) -> None:
        self.camera = camera
        self.window = _Window()
        self.display = (0.0, 0.0, 0.0)
        self.world = (0.0, 0.0, 0.0, 1.0)

    def GetActiveCamera(self):
        return self.camera

    def SetWorldPoint(self, x, y, z, _w) -> None:
        self.world = (x, y, z, 1.0)

    def WorldToDisplay(self) -> None:
        self.display = (0.0, 0.0, self.world[2])

    def GetDisplayPoint(self):
        return self.display

    def SetDisplayPoint(self, x, y, z) -> None:
        self.display = (x, y, z)

    def DisplayToWorld(self) -> None:
        self.world = (*self.world_at(self.display[0], self.display[1]), 1.0)

    def GetWorldPoint(self):
        return self.world

    def world_at(self, x, y):
        scale = self.camera.parallel_scale / 100.0
        return self.camera.focal + np.array((x * scale, y * scale, 0.0))

    def ResetCameraClippingRange(self) -> None:
        pass

    def GetRenderWindow(self):
        return self.window


class _Window:
    def __init__(self) -> None:
        self.render_count = 0

    def Render(self) -> None:
        self.render_count += 1


if __name__ == "__main__":
    unittest.main()
