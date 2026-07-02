import unittest

from services.render_subdivision_policy import subdivision_pass_count


class RenderSubdivisionPolicyTests(unittest.TestCase):
    def test_uses_three_passes_for_low_density_mesh(self) -> None:
        self.assertEqual(3, subdivision_pass_count(10_000))

    def test_reduces_passes_as_mesh_density_increases(self) -> None:
        self.assertEqual(2, subdivision_pass_count(50_000))
        self.assertEqual(1, subdivision_pass_count(300_000))

    def test_replaces_old_three_hundred_thousand_face_cutoff(self) -> None:
        self.assertEqual(1, subdivision_pass_count(300_001))

    def test_preserves_mesh_when_one_pass_exceeds_budget(self) -> None:
        self.assertEqual(0, subdivision_pass_count(500_001))


if __name__ == "__main__":
    unittest.main()
