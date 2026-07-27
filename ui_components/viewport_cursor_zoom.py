"""Pointer-anchored zoom behavior for the main VTK viewport."""

from __future__ import annotations

import numpy as np


class ViewportCursorZoomController:
    """Keep the world point under the mouse fixed during orthographic zoom."""

    def __init__(self, step_factor: float, wheel_delta: int, minimum_scale: float) -> None:
        self._step_factor = step_factor
        self._wheel_delta = wheel_delta
        self._minimum_scale = minimum_scale

    def zoom(self, renderer, display_x: float, display_y: float, delta: int) -> bool:
        """Zoom one viewport while preserving the pointer's world position."""
        camera = renderer.GetActiveCamera()
        if camera is None or not camera.GetParallelProjection() or delta == 0:
            return False
        anchor = self._world_at_display(renderer, camera, display_x, display_y)
        self._scale_camera(camera, delta)
        shifted = self._world_at_display(renderer, camera, display_x, display_y)
        self._translate_camera(camera, anchor - shifted)
        renderer.ResetCameraClippingRange()
        renderer.GetRenderWindow().Render()
        return True

    def _scale_camera(self, camera, delta: int) -> None:
        steps = max(abs(delta) / self._wheel_delta, 1.0)
        factor = self._step_factor ** steps
        scale = camera.GetParallelScale()
        updated = scale / factor if delta > 0 else scale * factor
        camera.SetParallelScale(max(updated, self._minimum_scale))

    @staticmethod
    def _world_at_display(renderer, camera, x: float, y: float) -> np.ndarray:
        renderer.SetWorldPoint(*camera.GetFocalPoint(), 1.0)
        renderer.WorldToDisplay()
        depth = renderer.GetDisplayPoint()[2]
        renderer.SetDisplayPoint(x, y, depth)
        renderer.DisplayToWorld()
        world = np.asarray(renderer.GetWorldPoint(), dtype=float)
        return world[:3] / world[3]

    @staticmethod
    def _translate_camera(camera, delta: np.ndarray) -> None:
        focal = np.asarray(camera.GetFocalPoint(), dtype=float) + delta
        position = np.asarray(camera.GetPosition(), dtype=float) + delta
        camera.SetFocalPoint(*focal)
        camera.SetPosition(*position)

