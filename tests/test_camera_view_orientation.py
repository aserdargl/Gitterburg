"""Regression coverage for the shared ISO and ORTHO camera directions."""

import unittest

from ui_components.camera_view_orientation import camera_direction, camera_vectors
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

    def test_presentation_vectors_follow_the_custom_view_basis(self) -> None:
        """ISO and ORTHO must rotate with the user-defined object orientation."""
        views = {
            "Side": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
            "Front": ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
            "Top": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
        }

        iso_direction, iso_up = camera_vectors(ISO_CAMERA_VIEW, views)
        ortho_direction, ortho_up = camera_vectors(ORTHO_CAMERA_VIEW, views)

        self.assertEqual((-1.0, 1.0, 1.0), iso_direction)
        self.assertEqual((0.0, 0.0, 1.0), iso_up)
        self.assertAlmostEqual(-camera_direction(ORTHO_CAMERA_VIEW)[1], ortho_direction[0])
        self.assertAlmostEqual(camera_direction(ORTHO_CAMERA_VIEW)[0], ortho_direction[1])
        self.assertEqual((0.0, 0.0, 1.0), ortho_up)

    def test_presentation_vectors_keep_the_world_fallback(self) -> None:
        """Missing custom views must preserve the established camera path."""
        direction, up = camera_vectors(ORTHO_CAMERA_VIEW)

        self.assertEqual(camera_direction(ORTHO_CAMERA_VIEW), direction)
        self.assertEqual((0.0, 0.0, 1.0), up)


if __name__ == "__main__":
    unittest.main()
