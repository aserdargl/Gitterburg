"""CAD region Gradient and Hybrid request and persistence checks."""

import unittest

from services.region_project_domain import RegionProject, RegionRecipe
from services.region_project_repository import region_project_from_dict, region_project_to_dict
from services.region_feature_values import region_feature_values
from services.region_geometry_spec import axis_box_geometry
from services.region_project_mesh import generate_region_model


class RegionStudioFeatureTests(unittest.TestCase):
    def test_gradient_uses_shared_axis_values_and_round_trips(self):
        recipe = RegionRecipe(
            "R1", "part.stl", feature_mode="Gradient", gradient_axis="Y",
            gradient_start=20.0, gradient_middle=40.0, gradient_end=70.0,
        )
        loaded = region_project_from_dict(region_project_to_dict(RegionProject(regions=[recipe]))).regions[0]
        mode, values = region_feature_values(loaded, {"density": loaded.density})
        self.assertEqual("Gradient", mode)
        self.assertTrue(values["grad_y"])
        self.assertFalse(values["grad_x"])
        self.assertEqual((20.0, 40.0, 70.0),
                         (values["y_start"], values["y_middle"], values["y_end"]))

    def test_hybrid_uses_two_structures_and_round_trips(self):
        recipe = RegionRecipe(
            "R1", "part.stl", feature_mode="Hybrid", hybrid_family="lattice",
            hybrid_structure="BCC", hybrid_cell=2.0, hybrid_density=45.0,
            hybrid_axis="X", hybrid_width=0.2,
        )
        loaded = region_project_from_dict(region_project_to_dict(RegionProject(regions=[recipe]))).regions[0]
        mode, values = region_feature_values(loaded, {})
        self.assertEqual("Hybrid", mode)
        self.assertEqual("BCC", values["structures"][1]["tpms"])
        self.assertEqual("X", values["merge_axis"])
        self.assertEqual(0.2, values["merge_regions"][0]["blend_width"])

    def test_unsupported_family_is_rejected(self):
        recipe = RegionRecipe("R1", "part.stl", family="solid", feature_mode="Gradient")
        with self.assertRaisesRegex(ValueError, "TPMS or Truss Lattice"):
            region_feature_values(recipe, {})

    def test_gradient_and_hybrid_change_generated_region_geometry(self):
        base = dict(name="R1", input="", family="tpms", structure="Gyroid",
                    geometry=axis_box_geometry((0, 0, 0), (4, 4, 4)), mesh=0.5, cell=2.0)
        normal = generate_region_model(RegionRecipe(**base), preview=True)
        gradient = generate_region_model(RegionRecipe(
            **base, feature_mode="Gradient", gradient_axis="X",
            gradient_start=15.0, gradient_end=70.0,
        ), preview=True)
        hybrid = generate_region_model(RegionRecipe(
            **base, feature_mode="Hybrid", hybrid_structure="Diamond",
            hybrid_density=60.0, hybrid_cell=2.0,
        ), preview=True)
        self.assertGreater(len(gradient.faces), 0)
        self.assertGreater(len(hybrid.faces), 0)
        self.assertNotEqual(normal.stats.solid_volume, gradient.stats.solid_volume)
        self.assertNotEqual(normal.stats.solid_volume, hybrid.stats.solid_volume)


if __name__ == "__main__":
    unittest.main()
