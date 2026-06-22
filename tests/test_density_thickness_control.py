import unittest

from services.model_service import _validate_values


class DensityThicknessControlTests(unittest.TestCase):
    def _base_values(self):
        return {
            "length": 10.0,
            "width": 10.0,
            "height": 10.0,
            "mesh": 30.0,
            "boundary": "Cuboid",
            "radius": 0.0,
            "cell": 1.0,
            "sandwich_enabled": False,
            "wall_layers_enabled": False,
            "boundary_layers_enabled": False,
        }

    def test_thickness_mode_allows_invalid_density(self):
        values = self._base_values()
        values.update({"density": 0.0, "thickness_control_mode": "thickness", "field_thickness": 1.25})
        _validate_values("Normal", values)

    def test_density_mode_rejects_invalid_density(self):
        values = self._base_values()
        values.update({"density": 0.0, "thickness_control_mode": "density", "field_thickness": 1.25})
        with self.assertRaises(ValueError):
            _validate_values("Normal", values)

    def test_thickness_mode_rejects_non_positive_thickness(self):
        values = self._base_values()
        values.update({"density": 0.0, "thickness_control_mode": "thickness", "field_thickness": 0.0})
        with self.assertRaises(ValueError):
            _validate_values("Normal", values)

    def test_wall_fill_rejects_inner_split_larger_than_total_thickness(self):
        values = self._base_values()
        values.update({
            "density": 0.0,
            "thickness_control_mode": "thickness",
            "field_thickness": 1.0,
            "wall_layers_enabled": True,
            "wall_outer_thickness": 0.7,
            "wall_inner_thickness": 0.4,
            "wall_fill_void_material": True,
        })
        with self.assertRaises(ValueError):
            _validate_values("Wall Layers", values)

    def test_wall_fill_allows_inner_split_inside_total_thickness(self):
        values = self._base_values()
        values.update({
            "density": 0.0,
            "thickness_control_mode": "thickness",
            "field_thickness": 1.2,
            "wall_layers_enabled": True,
            "wall_outer_thickness": 0.7,
            "wall_inner_thickness": 0.4,
            "wall_fill_void_material": True,
        })
        _validate_values("Wall Layers", values)


if __name__ == "__main__":
    unittest.main()
