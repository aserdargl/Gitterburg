import unittest

from localization import MODE_SUBTITLES
from services.academic_notes import build_merge_methods_text
from services.merge_methods import MERGE_METHODS
from services.region_project_repository import normalize_merge_method_name


class MergeMethodDefinitionTests(unittest.TestCase):
    """Regression tests for merge operator definitions and legacy aliases."""

    def test_all_methods_expose_scope_exactness_and_limits(self) -> None:
        """Merge operators must define their numerical domain and limitations."""
        for key, method in MERGE_METHODS.items():
            with self.subTest(method=key):
                self.assertNotEqual("Unspecified merge domain.", method.domain)
                self.assertNotEqual("Unspecified numerical behavior.", method.exactness)
                self.assertTrue(method.limitations)

    def test_academic_notes_identify_boolean_methods_as_approximations(self) -> None:
        """Science notes must not describe sampled booleans as exact CAD booleans."""
        notes = build_merge_methods_text()
        self.assertIn("Exactness: Sampled implicit-field approximation, not exact CAD boolean.", notes)
        self.assertIn("Limitation: Resolution-dependent and does not operate on B-rep or mesh topology.", notes)

    def test_legacy_merge_aliases_resolve_to_real_methods(self) -> None:
        """Known old or short names must not fall through to the Smoothstep fallback."""
        cases = {
            "Union": "Voxel Boolean Union",
            "Intersection": "Voxel Boolean Intersection",
            "Difference": "Voxel Boolean Difference",
            "Cosine": "Raised Cosine Transition",
            "Distance": "Gradient-Normalized Distance Blend",
            "Wendland": "Wendland C2 Compact Blend",
            "No Merge": "Nothing",
            "R-Function": "R-Function Based Merge",
        }
        for alias, display_name in cases.items():
            with self.subTest(alias=alias):
                self.assertEqual(display_name, normalize_merge_method_name(alias))

    def test_unknown_merge_alias_keeps_legacy_fallback_path(self) -> None:
        """Unknown saved names must remain unknown so the merge registry fallback handles them."""
        self.assertEqual("old_missing_method", normalize_merge_method_name("old_missing_method"))

    def test_fusion_subtitles_no_longer_call_implemented_methods_reserved(self) -> None:
        """Implemented Fusion methods must not be labeled as reserved placeholders."""
        modes = ("Periodic", "Union", "Intersection", "Difference", "Masking / Spatial Partitioning")
        for language, terms in {"EN": ("Reserved",), "TR": ("ayrildi",)}.items():
            for mode in modes:
                with self.subTest(language=language, mode=mode):
                    subtitle = MODE_SUBTITLES[language][mode]
                    for term in terms:
                        self.assertNotIn(term, subtitle)


if __name__ == "__main__":
    unittest.main()

