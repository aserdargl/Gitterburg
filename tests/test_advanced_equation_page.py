from __future__ import annotations

import unittest

import numpy as np

from mode_catalog import MAIN_TABS, MODE_TITLES, NON_GENERATIVE_MODES, SUB_TABS
from services.model_service import generate_model
from services.advanced_equation_notes import (
    DEFAULT_ADVANCED_EQUATION,
    advanced_equation_checks,
    advanced_equation_summary,
    advanced_equation_text,
)
from services.equation_templates import template_body, templates_for_equation_type
from services.weierstrass_surfaces import implicit_equation, sample_parametric_surface, scaled_implicit_equation
from services.weierstrass_repetition import repeated_local_coordinates, repeated_surface_points
from core.libraries import evaluate_custom_equation


class AdvancedEquationPageTest(unittest.TestCase):
    """Regression tests for the Advanced / Equation workspace."""

    def test_advanced_tab_sits_before_cad(self) -> None:
        """Advanced must be a main tab immediately before CAD."""
        tab_ids = [tab_id for tab_id, _label in MAIN_TABS]
        self.assertEqual("advanced", tab_ids[tab_ids.index("regions") - 1])
        self.assertEqual("Advanced", dict(MAIN_TABS)["advanced"])

    def test_equation_sub_tab_is_registered(self) -> None:
        """Equation must be the first Advanced sub tab."""
        self.assertEqual(["Equation", "Weierstrass Parametric", "Weierstrass Implicit"], SUB_TABS["advanced"])
        self.assertEqual("Equation", MODE_TITLES["Equation"])
        self.assertNotIn("Equation", NON_GENERATIVE_MODES)

    def test_texture_main_tab_keeps_a_compact_texture_sub_tab(self) -> None:
        """Texture must remain a separate main workspace with its short sub-tab label."""
        self.assertIn(("texture", "Texture"), MAIN_TABS)
        self.assertEqual(["Texture Studio", "Pattern"], SUB_TABS["texture"])
        self.assertEqual("Texture", MODE_TITLES["Texture Studio"])
        self.assertEqual("Architecture", MODE_TITLES["Pattern"])
        self.assertIn("Texture Studio", NON_GENERATIVE_MODES)
        self.assertIn("Pattern", NON_GENERATIVE_MODES)

    def test_equation_mode_generates_custom_surface_mesh(self) -> None:
        """Equation diagnostics must still generate the entered F=0 surface."""
        model = generate_model(
            "Equation",
            _equation_values(DEFAULT_ADVANCED_EQUATION),
            point_budget=12000,
            is_preview=True,
        )
        self.assertGreater(model.vertices.shape[0], 0)
        self.assertGreater(model.faces.shape[0], 0)
        self.assertIn("Custom Equation Surface", model.description)

    def test_rbf_equation_type_generates_surface_mesh(self) -> None:
        """RBF equation type must use the RBF field generator."""
        model = generate_model(
            "Equation",
            _equation_values(DEFAULT_ADVANCED_EQUATION, equation_type="RBF"),
            point_budget=12000,
            is_preview=True,
        )
        self.assertGreater(model.vertices.shape[0], 0)
        self.assertGreater(model.faces.shape[0], 0)
        self.assertIn("RBF Equation Surface", model.description)

    def test_equation_templates_are_registered_by_type(self) -> None:
        """Each Equation type must expose at least one ready template."""
        for equation_type in ["Implicit", "RBF", "Parametric", "Discrete"]:
            templates = templates_for_equation_type(equation_type)
            self.assertGreaterEqual(len(templates), 1)
            self.assertEqual(templates[0].body, template_body(equation_type, templates[0].name))

    def test_implicit_templates_include_standard_tpms_examples(self) -> None:
        """Implicit examples must include standard TPMS starters."""
        names = [template.name for template in templates_for_equation_type("Implicit")]
        self.assertIn("Gyroid", names)
        self.assertIn("S. Primitive", names)
        self.assertIn("S. Diamond Surface", names)
        self.assertIn("S. Diamond", names)

    def test_parametric_equation_type_reports_generate_gap(self) -> None:
        """Parametric type must not pretend to be an implicit equation."""
        with self.assertRaisesRegex(ValueError, "Parametric Equation type"):
            generate_model(
                "Equation",
                _equation_values(DEFAULT_ADVANCED_EQUATION, equation_type="Parametric"),
                point_budget=12000,
                is_preview=True,
            )

    def test_weierstrass_modes_generate_meshes(self) -> None:
        """Both Weierstrass representations must generate non-empty meshes."""
        for mode in ["Weierstrass Parametric", "Weierstrass Implicit"]:
            model = generate_model(mode, _weierstrass_values(mode), point_budget=12000, is_preview=True)
            self.assertGreater(model.vertices.shape[0], 0)
            self.assertGreater(model.faces.shape[0], 0)

    def test_weierstrass_modes_generate_repeated_modules(self) -> None:
        """Both representations must generate with shared repeat counts."""
        for mode in ["Weierstrass Parametric", "Weierstrass Implicit"]:
            values = {**_weierstrass_values(mode), "repeat_count_x": 2, "repeat_count_y": 2, "repeat_count_z": 1}
            model = generate_model(mode, values, point_budget=12000, is_preview=True)
            self.assertGreater(model.vertices.shape[0], 0)

    def test_enneper_implicit_equation_matches_parametric_surface(self) -> None:
        """The stored Enneper polynomial must vanish on generated surface points."""
        points = sample_parametric_surface("Enneper", -0.8, 0.8, 12, 1.0)
        values = evaluate_custom_equation(implicit_equation("Enneper"), points[:, 0], points[:, 1], points[:, 2])
        self.assertLess(float(abs(values).max()), 1e-8)

    def test_scaled_implicit_equation_uses_parametric_surface_scale(self) -> None:
        """The displayed equation must not fall back to the unscaled coordinates."""
        equation = scaled_implicit_equation("Helicoid", 2.5)
        self.assertIn("sin((Z/2.5)/1)", equation)
        self.assertIn("(X/2.5)", equation)
        self.assertTrue(equation.endswith(" = 0"))

    def test_unknown_surface_implicit_equation_uses_canonical_default(self) -> None:
        """Legacy or unknown selections must resolve through the canonical fallback."""
        self.assertEqual(
            scaled_implicit_equation("Enneper", 1.0),
            scaled_implicit_equation("Unknown", 1.0),
        )

    def test_weierstrass_repeat_one_preserves_original_coordinates(self) -> None:
        """A 1x1x1 repeat must preserve the former centered coordinate path."""
        axis = np.linspace(0.0, 6.0, 7)
        repeated = repeated_local_coordinates((axis, axis, axis), (6.0, 6.0, 6.0), (1, 1, 1))
        for coordinates in repeated:
            np.testing.assert_allclose(coordinates, axis - 3.0)

    def test_weierstrass_parametric_points_repeat_on_each_axis(self) -> None:
        """Parametric repetition must create one translated module per requested cell."""
        points = repeated_surface_points(np.zeros((1, 3)), ((0.0, 4.0), (0.0, 2.0), (0.0, 2.0)), (2, 1, 1))
        np.testing.assert_allclose(points, [[1.0, 1.0, 1.0], [3.0, 1.0, 1.0]])

    def test_equation_text_shows_h_values(self) -> None:
        """Equation diagnostics must expose user-equation H checks."""
        summary = advanced_equation_summary(DEFAULT_ADVANCED_EQUATION)
        text = advanced_equation_text(summary)
        self.assertIn("F(X,Y,Z) =", text)
        self.assertIn("H_iso midsurface: 0", text)
        self.assertIn("H_mean=", text)
        self.assertIn("H_rms=", text)

    def test_equation_summary_exposes_six_tpms_checks(self) -> None:
        """Equation diagnostics must expose the six TPMS condition boxes."""
        checks = advanced_equation_checks(advanced_equation_summary(DEFAULT_ADVANCED_EQUATION))
        self.assertEqual(6, len(checks))
        self.assertEqual(
            ["Surface", "Minimal", "Periodic", "Self-X", "Separation", "Singular"],
            [check.title for check in checks],
        )
        self.assertTrue(all(check.ok for check in checks))

    def test_invalid_custom_equation_returns_readable_error(self) -> None:
        """Invalid equations should report the parser error in the page text."""
        summary = advanced_equation_summary("sin(")
        text = advanced_equation_text(summary)
        self.assertIn("Equation could not be evaluated", text)
        self.assertFalse(any(check.ok for check in advanced_equation_checks(summary)))

    def test_custom_equation_accepts_compact_function_notation(self) -> None:
        """Custom equations must accept declaration, [] groups, and implicit products."""
        x, y, z = _sample_points()
        compact = _compact_hybrid_equation()
        explicit = _explicit_hybrid_equation()
        np.testing.assert_allclose(
            evaluate_custom_equation(compact, x, y, z),
            evaluate_custom_equation(explicit, x, y, z),
        )


def _equation_values(equation: str, equation_type: str = "Implicit") -> dict:
    return {
        "length": 3.0,
        "width": 3.0,
        "height": 3.0,
        "mesh": 0.35,
        "boundary": "Cuboid",
        "radius": 1.0,
        "cell": 1.0,
        "density": 30.0,
        "tpms": "Custom Equation",
        "lattice_family": "tpms",
        "custom_enabled": True,
        "equation_type": equation_type,
        "custom_equation": equation,
    }


def _weierstrass_values(mode: str) -> dict:
    values = _equation_values(DEFAULT_ADVANCED_EQUATION)
    values.update({
        "tpms": mode,
        "custom_enabled": False,
        "weierstrass_surface": "Enneper",
        "parameter_min": -1.0,
        "parameter_max": 1.0,
        "parameter_samples": 24,
        "surface_scale": 0.7,
        "surface_thickness": 0.12,
        "custom_parameters": "a=1.0",
    })
    if mode == "Weierstrass Implicit":
        values["custom_equation"] = implicit_equation("Enneper")
    return values


def _sample_points() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.array([0.2, 0.7], dtype=np.float64),
        np.array([0.4, 1.1], dtype=np.float64),
        np.array([0.6, 1.3], dtype=np.float64),
    )


def _compact_hybrid_equation() -> str:
    return """
F_hybrid(x,y,z) =
-[sin(X)cos(Y)]
-[sin(Y)cos(Z)]
-[sin(Z)cos(X)]
+2[sin(X)sin(Y)sin(Z)]
+2[sin(X)cos(Y)cos(Z)]
+2[cos(X)sin(Y)cos(Z)]
+2[cos(X)cos(Y)sin(Z)]
"""


def _explicit_hybrid_equation() -> str:
    return (
        "-sin(X)*cos(Y) - sin(Y)*cos(Z) - sin(Z)*cos(X) "
        "+ 2*sin(X)*sin(Y)*sin(Z) + 2*sin(X)*cos(Y)*cos(Z) "
        "+ 2*cos(X)*sin(Y)*cos(Z) + 2*cos(X)*cos(Y)*sin(Z)"
    )


if __name__ == "__main__":
    unittest.main()
