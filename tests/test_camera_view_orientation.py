"""Regression coverage for the shared ISO and ORTHO camera directions."""

import unittest

from ui_components.camera_view_orientation import camera_direction
from ui_components.render_camera_constants import (
    ISO_CAMERA_VIEW,
    ORTHO_CAMERA_VIEW,
    RENDER_PRESENTATION_CAMERA_VIEW,
)


class CameraViewOrientationTests(unittest.TestCase):
    """Protect the two distinct presentation views from drifting apart."""

    def test_main_ortho_matches_the_render_presentation_direction(self) -> None:
        """The new toolbar action must preserve the existing Render angle."""
        self.assertEqual(
            camera_direction(ORTHO_CAMERA_VIEW),
            camera_direction(RENDER_PRESENTATION_CAMERA_VIEW),
        )

    def test_iso_and_ortho_remain_distinct(self) -> None:
        """ISO and ORTHO must not collapse back onto the same camera path."""
        self.assertNotEqual(
            camera_direction(ISO_CAMERA_VIEW),
            camera_direction(ORTHO_CAMERA_VIEW),
        )


if __name__ == "__main__":
    unittest.main()
