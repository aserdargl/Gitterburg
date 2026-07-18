import unittest

from localization import MODE_SUBTITLES
from services.academic_notes import build_merge_methods_text
from services.merge_methods import MERGE_METHODS
from services.merge_methods.lerp_merge import LerpMergeMethod
from services.merge_parameter_presentation import merge_parameter_equation_symbol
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

    def test_merge_parameter_symbols_replace_unit_fallbacks(self) -> None:
        """Merge parameter helper must not restore the old norm unit caption."""
        parameters = {item.key: item for item in LerpMergeMethod().parameter_definitions()}
        self.assertEqual("W -> w", merge_parameter_equation_symbol(parameters["blend_width"]))
        self.assertEqual("s", merge_parameter_equation_symbol(parameters["center_shift"]))

    def test_merge_definitions_explain_symbols(self) -> None:
        """Definitions must explain which equation symbol each merge input controls."""
        notes = build_merge_methods_text()
        self.assertIn("W -> w: W is the normalized transition-band width", notes)
        self.assertIn("s: s shifts the transition center", notes)

    def test_merge_description_block_explains_selected_parameters(self) -> None:
        """Active merge definitions must include selected values and parameter meanings."""
        text = LerpMergeMethod().description_block(
            "Merge Region 1",
            "S1",
            "S2",
            {"blend_width": 0.16, "center_shift": 0.2},
        )
        self.assertIn("- Blend Width (blend_width) = 0.16 norm. W -> w:", text)
        self.assertIn("Equation: t = clamp((x - (x0 + s - W/2)) / W, 0, 1)", text)
        self.assertIn("- Center Shift (center_shift) = 0.2 norm. s:", text)
        self.assertIn("Equation: x_center = x0 + s.", text)


if __name__ == "__main__":
    unittest.main()
