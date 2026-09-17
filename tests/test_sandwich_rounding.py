"""Regression tests for adjustable sandwich corner fillets."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace
import unittest
import numpy as np
from PySide6.QtWidgets import QApplication

from services.advanced_porous_model_builder import _sandwich_binary
from services.sandwich_rounding import rounded_sandwich_union
from services.model_value_validator import _validate_sandwich_values
from ui_components.sandwich_rounding_controls import create_sandwich_rounding_row
from PySide6.QtWidgets import QPushButton


def _corner(axis):
    coordinates = np.meshgrid(np.linspace(-2, 2, 81), np.linspace(-2, 2, 41), np.linspace(-2, 2, 61), indexing="ij")
    lateral = (axis + 1) % 3
    core = np.maximum(coordinates[lateral], -coordinates[axis])
    panel = coordinates[axis]
    return coordinates, core, panel


class SandwichRoundingTests(unittest.TestCase):
    """Check sharp fallback, physical radius, localization and shared controls."""

    def test_zero_preserves_sharp_solid_and_nonzero_field(self):
        """Zero radius repairs internal seams without adding exterior material."""
        coordinates, core, panel = _corner(2)
        sharp = np.minimum(core, panel)
        result = rounded_sandwich_union(core, panel, coordinates, 0)
        np.testing.assert_array_equal(sharp <= 0, result <= 0)
        np.testing.assert_array_equal(sharp[sharp != 0], result[sharp != 0])

    def test_rounding_adds_only_local_material_on_each_axis(self):
        """Fillets grow monotonically and do not modify distant geometry."""
        for axis in range(3):
            coordinates, core, panel = _corner(axis)
            sharp = rounded_sandwich_union(core, panel, coordinates, 0)
            small = rounded_sandwich_union(core, panel, coordinates, 0.4)
            large = rounded_sandwich_union(core, panel, coordinates, 0.8)
            self.assertGreater(np.count_nonzero(small < 0), np.count_nonzero(sharp < 0))
            self.assertGreater(np.count_nonzero(large < 0), np.count_nonzero(small < 0))
            np.testing.assert_array_equal(sharp[panel > 0.8], large[panel > 0.8])

    def test_footprint_blocks_exterior_growth(self):
        """Fillets must not add material beyond the lateral footprint."""
        coordinates, core, panel = _corner(2)
        footprint = coordinates[0] - 0.1
        result = rounded_sandwich_union(core, panel, coordinates, 0.8, footprint)
        exterior_void = (footprint > 0) & (core >= 0) & (panel >= 0)
        self.assertTrue(np.all(result[exterior_void] >= 0))

    def test_binary_path_rounds_both_panel_contacts(self):
        """Porous binary generation must use the same adjustable rounding."""
        binary = np.zeros((31, 31, 31), dtype=bool)
        binary[13:18, 13:18, :] = True
        values = {"sandwich_enabled": True, "sandwich_thickness": 0.5}
        sharp, _, _ = _sandwich_binary(binary, values, (3.0, 3.0, 3.0))
        rounded, _, _ = _sandwich_binary(binary, dict(values, sandwich_rounding_mm=0.6), (3.0, 3.0, 3.0))
        self.assertTrue(np.all(rounded[sharp]))
        self.assertGreater(rounded[:, :, 6].sum(), sharp[:, :, 6].sum())
        self.assertGreater(rounded[:, :, -7].sum(), sharp[:, :, -7].sum())

    def test_radius_validation(self):
        """Invalid negative and nonfinite radii must be rejected."""
        values = {"sandwich_enabled": True, "sandwich_thickness": 1, "length": 10, "width": 10, "height": 10}
        for radius in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                _validate_sandwich_values(dict(values, sandwich_rounding_mm=radius))

    def test_shared_control_enabled_with_sandwich(self):
        """The registered numeric input follows the Sandwich toggle."""
        app = QApplication.instance() or QApplication([])
        builder = SimpleNamespace(app=SimpleNamespace(inputs={}, input_meta={}), _numeric_input_width_px=lambda: 60)
        toggle = QPushButton()
        toggle.setCheckable(True)
        row = create_sandwich_rounding_row(builder, "Normal", toggle)
        field = builder.app.inputs["Normal_sandwich_rounding"]
        self.assertFalse(field.isEnabled())
        toggle.setChecked(True)
        self.assertTrue(field.isEnabled())
        self.assertEqual("0.0", field.text())
        row.deleteLater()
        app.processEvents()
