import unittest

import numpy as np

from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin


class RenderCameraViewAliasesTests(unittest.TestCase):
    """Regression tests for shared view and axis camera defaults."""

    def test_axis_buttons_follow_the_custom_view_default(self) -> None:
        """Default view updates must propagate to the matching axis buttons."""
        renderer = _CameraHarness()
        renderer.custom_camera_views = {
            "Front": (np.array((0.0, 1.0, 0.0)), np.array((0.0, 0.0, 1.0))),
            "Side": (np.array((1.0, 0.0, 0.0)), np.array((0.0, 0.0, 1.0))),
            "Top": (np.array((0.0, 0.0, 1.0)), np.array((0.0, -1.0, 0.0))),
        }

        self.assertEqual((1.0, 0.0, 0.0), tuple(renderer._custom_camera_vectors("X")[0]))
        self.assertEqual((-1.0, 0.0, 0.0), tuple(renderer._custom_camera_vectors("L-Side")[0]))
        self.assertEqual((0.0, -1.0, 0.0), tuple(renderer._custom_camera_vectors("Back")[0]))
        self.assertEqual((0.0, 1.0, 0.0), tuple(renderer._custom_camera_vectors("Z'")[1]))


class _CameraHarness(RenderCameraSceneMixin):
    pass


if __name__ == "__main__":
    unittest.main()
