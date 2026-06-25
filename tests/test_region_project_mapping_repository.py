from __future__ import annotations

import unittest

from services.region_project_domain import RegionProject, RegionRecipe
from services.region_project_repository import region_project_from_dict, region_project_to_dict

REMOVED_ADDIN_KEY = "solid" + "works"


class RegionProjectMappingRepositoryTests(unittest.TestCase):
    """Regression tests for persisted CAD wall settings."""

    def test_region_wall_and_thickness_round_trip_through_project_json(self) -> None:
        """CAD wall and thickness settings must survive save/load."""
        project = RegionProject(
            regions=[
                RegionRecipe(
                    name="R1",
                    input="part.stl",
                    preserve_shell_thickness=0.6,
                    thickness_control_mode="thickness",
                    field_thickness=0.8,
                )
            ]
        )

        loaded = region_project_from_dict(region_project_to_dict(project))

        self.assertEqual(0.6, loaded.regions[0].preserve_shell_thickness)
        self.assertEqual("thickness", loaded.regions[0].thickness_control_mode)
        self.assertEqual(0.8, loaded.regions[0].field_thickness)

    def test_removed_cylindrical_keys_are_not_restored_from_legacy_json(self) -> None:
        """Legacy cylindrical mapping keys must not reappear on RegionRecipe."""
        loaded = region_project_from_dict({"regions": [_legacy_region()]})

        self.assertFalse(hasattr(loaded.regions[0], "mapping"))
        self.assertFalse(hasattr(loaded.regions[0], "mapping_axis"))
        self.assertFalse(hasattr(loaded.regions[0], "shell_thickness"))

    def test_legacy_addin_key_does_not_restore_removed_scale_fallback(self) -> None:
        """Removed CAD add-in metadata must not restore old scale behavior."""
        loaded = region_project_from_dict({
            REMOVED_ADDIN_KEY: {"doc_title": "part.SLDPRT"},
            "regions": [_legacy_region()],
        })

        self.assertEqual(1.0, loaded.regions[0].input_unit_scale)

    def test_removed_addin_key_is_not_written_to_project_json(self) -> None:
        """Persisted CAD project json must not write removed add-in metadata."""
        project = RegionProject(regions=[RegionRecipe(name="R1", input="part.stl")])

        saved = region_project_to_dict(project)

        self.assertNotIn(REMOVED_ADDIN_KEY, saved)

    def test_plain_region_project_keeps_native_input_scale(self) -> None:
        """Plain CAD projects must not be silently rescaled."""
        loaded = region_project_from_dict({"regions": [_legacy_region()]})

        self.assertEqual(1.0, loaded.regions[0].input_unit_scale)


def _legacy_region() -> dict[str, object]:
    return {
        "name": "R1",
        "input": "part.stl",
        "mapping": "cylindrical_shell",
        "cad_axis": "Z",
        "cad_shell_thickness": 2.0,
    }


if __name__ == "__main__":
    unittest.main()
