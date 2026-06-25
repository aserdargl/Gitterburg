from __future__ import annotations

import unittest

from mode_catalog import MAIN_TABS, MODE_TITLES, NON_GENERATIVE_MODES, SUB_TABS
from services.model_service import generate_model
from services.advanced_equation_notes import (
    DEFAULT_ADVANCED_EQUATION,
    advanced_equation_checks,
    advanced_equation_summary,
    advanced_equation_text,
)
from services.equation_templates import template_body, templates_for_equation_type


class AdvancedEquationPageTest(unittest.TestCase):
    """Regression tests for the Advanced / Equation workspace."""

    def test_advanced_tab_sits_before_cad(self) -> None:
        """Advanced must be a main tab immediately before CAD."""
        tab_ids = [tab_id for tab_id, _label in MAIN_TABS]
        self.assertEqual("advanced", tab_ids[tab_ids.index("regions") - 1])
        self.assertEqual("Advanced", dict(MAIN_TABS)["advanced"])

    def test_equation_sub_tab_is_registered(self) -> None:
        """Equation must be the first Advanced sub tab."""
        self.assertEqual(["Equation"], SUB_TABS["advanced"])
        self.assertEqual("Equation", MODE_TITLES["Equation"])
        self.assertNotIn("Equation", NON_GENERATIVE_MODES)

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
        self.assertIn("Schwarz P", names)
        self.assertIn("Schwarz D", names)

    def test_parametric_equation_type_reports_generate_gap(self) -> None:
        """Parametric type must not pretend to be an implicit equation."""
        with self.assertRaisesRegex(ValueError, "Parametric Equation type"):
            generate_model(
                "Equation",
                _equation_values(DEFAULT_ADVANCED_EQUATION, equation_type="Parametric"),
                point_budget=12000,
                is_preview=True,
            )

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


if __name__ == "__main__":
    unittest.main()
