from pathlib import Path
import unittest

from services.dimension_label_text import (
    CYLINDER_HEIGHT_Z_LABEL,
    GEOMETRY_HEIGHT_Z_LABEL,
    GEOMETRY_LENGTH_X_LABEL,
    GEOMETRY_WIDTH_Y_LABEL,
    SAMPLE_HEIGHT_Z_LABEL,
    SAMPLE_LENGTH_X_LABEL,
    SAMPLE_WIDTH_Y_LABEL,
    translated_dimension_label,
)


class DimensionLabelTextTests(unittest.TestCase):
    """Regression checks for axis-aware sample and boundary labels."""

    def test_sample_dimension_labels_include_axes(self) -> None:
        """Sample dimensions must expose X, Y, and Z axis markers."""
        labels = (SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL, SAMPLE_HEIGHT_Z_LABEL)
        self.assertEqual(("Sample Length (X)", "Sample Width (Y)", "Sample Height (Z)"), labels)

    def test_boundary_dimension_labels_include_axes(self) -> None:
        """Boundary-driven dimension labels must expose matching axis markers."""
        labels = (GEOMETRY_LENGTH_X_LABEL, GEOMETRY_WIDTH_Y_LABEL, GEOMETRY_HEIGHT_Z_LABEL)
        self.assertEqual(("Geometry Length (X)", "Geometry Width (Y)", "Geometry Height (Z)"), labels)
        self.assertEqual("Cylinder Height (Z)", CYLINDER_HEIGHT_Z_LABEL)

    def test_turkish_dimension_labels_keep_axis_markers(self) -> None:
        """Turkish labels must not drop coordinate markers."""
        self.assertEqual("Numune Uzunlugu (X)", translated_dimension_label(SAMPLE_LENGTH_X_LABEL, True))
        self.assertEqual("Geometri Genisligi (Y)", translated_dimension_label(GEOMETRY_WIDTH_Y_LABEL, True))
        self.assertEqual("Silindir Yuksekligi (Z)", translated_dimension_label(CYLINDER_HEIGHT_Z_LABEL, True))

    def test_radius_state_does_not_restore_old_sample_label_path(self) -> None:
        """Boundary refresh must not restore the old axis-free sample labels."""
        source = Path("ui_components/main_window_language_audio_mixin.py").read_text(encoding="utf-8")
        block = source.split("def update_radius_state", 1)[1].split("def _set_optional_height_enabled", 1)[0]
        self.assertNotIn("Sample Length\"", block)
        self.assertNotIn("Sample Width\"", block)
        self.assertNotIn("Sample Height\"", block)


if __name__ == "__main__":
    unittest.main()

