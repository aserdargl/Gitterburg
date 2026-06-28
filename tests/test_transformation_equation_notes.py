import unittest

from services.transformation_equation_notes import mode_equation_note, twist_equation_note


class TransformationEquationNotesTests(unittest.TestCase):
    """Protect mathematical operation notes from disappearing from the UI source."""

    def test_supported_transformations_have_equations(self) -> None:
        """Every transformed lattice mode must expose its defining relationship."""
        expected = {"Gradient", "Graded", "Anisotropic", "Shift", "Hierarchic"}
        self.assertTrue(all(mode_equation_note(mode) for mode in expected))

    def test_twist_stages_have_distinct_equations(self) -> None:
        """Field and mesh twist must remain independently described."""
        field_note = twist_equation_note(True, False)
        mesh_note = twist_equation_note(False, True)
        self.assertIn("before field evaluation", field_note)
        self.assertIn("After iso-surface extraction", mesh_note)

    def test_unknown_mode_does_not_add_fallback_text(self) -> None:
        """Unrelated modes must not receive stale transformation notes."""
        self.assertEqual("", mode_equation_note("Normal"))


if __name__ == "__main__":
    unittest.main()

