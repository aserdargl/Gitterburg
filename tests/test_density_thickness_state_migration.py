from __future__ import annotations

import unittest

from ui_components.density_thickness_state_migration import migrate_density_thickness_inputs


class DensityThicknessStateMigrationTest(unittest.TestCase):
    """Ensure the removed toggle path cannot return from saved state."""

    def test_old_thickness_mode_becomes_separate_pair_values(self) -> None:
        migrated = migrate_density_thickness_inputs({
            "Normal_dens": "0.8",
            "Normal_thickness_control_mode": False,
        })
        self.assertEqual(30.0, migrated["Normal_dens"])
        self.assertEqual("0.8", migrated["Normal_field_thickness"])
        self.assertNotIn("Normal_thickness_control_mode", migrated)

    def test_new_pair_drops_stale_legacy_toggle(self) -> None:
        migrated = migrate_density_thickness_inputs({
            "Shift_dens": "42",
            "Shift_field_thickness": "0.4",
            "Shift_thickness_control_mode": False,
        })
        self.assertEqual("42", migrated["Shift_dens"])
        self.assertEqual("0.4", migrated["Shift_field_thickness"])
        self.assertNotIn("Shift_thickness_control_mode", migrated)


if __name__ == "__main__":
    unittest.main()

