import unittest

import numpy as np
import pytest

from constants import (
    EXPERIMENTAL_REFERENCE_SUFFIX,
    SCHWARZ_DIAMOND_NAME,
    SCHWARZ_DIAMOND_SURFACE_NAME,
    SCHWARZ_PRIMITIVE_NAME,
    TPMS_ITEMS,
)
from core.jit_kernels import JIT_TPMS_FUNCTIONS
from core.libraries import (
    LATTICE_EQUATIONS,
    TPMS_EQUATIONS,
    TPMS_FUNCTIONS,
    evaluate_custom_equation,
    get_lattice_equation,
    tpms_library,
    tpms_library_cpu,
)
from services.model_service import generate_model
from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY
from services.tpms_morphology import TPMS_MORPHOLOGY_KEY, TPMS_SHEET, TPMS_SOLID, TPMS_SURFACE


LIDINOID_EQUATION = (
    "sin(X)*sin(2*Y)*cos(Z) + sin(2*X)*cos(Y)*sin(Z) + "
    "cos(X)*sin(Y)*sin(2*Z) - cos(2*X)*cos(2*Y) - "
    "cos(2*X)*cos(2*Z) - cos(2*Y)*cos(2*Z) + 0.3"
)

FISCHER_KOCH_Y_EQUATION = (
    "sin(X)*sin(Y)*sin(Z) + cos(X)*cos(Y)*cos(Z) + "
    "sin(2*X)*sin(Y) + cos(X)*sin(2*Y) + sin(X)*sin(2*Z) + "
    "sin(2*X)*cos(Z) + sin(2*Y)*sin(Z) + cos(Y)*sin(2*Z)"
)

NEW_TPMS_ITEMS = ("Batwing (genus 25)", "Manta (genus 19)", "C(I₂−Y**) (PNS)")


def test_nodal_surfaces_finish_the_built_in_list() -> None:
    assert TPMS_ITEMS[-3:] == list(NEW_TPMS_ITEMS)


@pytest.mark.parametrize("name", NEW_TPMS_ITEMS)
def test_nodal_surface_equations_match_periodic_runtime_fields(name: str) -> None:
    axes = _sample_grids()
    expected = evaluate_custom_equation(get_lattice_equation(name), *axes)
    np.testing.assert_allclose(TPMS_FUNCTIONS[name](*axes), expected)
    np.testing.assert_allclose(tpms_library_cpu(name, *axes), expected, atol=1e-6)
    for axis in range(3):
        shifted = [grid + 2 * np.pi if idx == axis else grid for idx, grid in enumerate(axes)]
        np.testing.assert_allclose(TPMS_FUNCTIONS[name](*shifted), expected, atol=1e-6)


@pytest.mark.parametrize("name", NEW_TPMS_ITEMS)
@pytest.mark.parametrize(
    "morphology, chunked", [(TPMS_SURFACE, False), (TPMS_SHEET, False), (TPMS_SOLID, True)],
)
def test_nodal_surfaces_generate_meshes(name: str, morphology: str, chunked: bool) -> None:
    model = generate_model("Normal", {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 0.10,
        "boundary": "Cuboid", "radius": 0.0, "cell": 2.0,
        "density": 30.0, "tpms": name, "lattice_family": "tpms",
        TPMS_MORPHOLOGY_KEY: morphology,
        STREAMED_GENERATION_REQUESTED_KEY: chunked,
    })
    assert len(model.vertices) > 0 and len(model.faces) > 0
    assert np.isfinite(model.vertices).all()
    assert ("generation_blocks" in model.profile) == chunked
    expected_density = 0.0 if morphology == TPMS_SURFACE else 0.30
    assert model.stats.relative_density == pytest.approx(expected_density, abs=0.04)


class TpmsEquationCatalogTest(unittest.TestCase):
    def test_tpms_items_do_not_show_reference_warning(self) -> None:
        self.assertFalse(any(EXPERIMENTAL_REFERENCE_SUFFIX in item for item in TPMS_ITEMS))
        self.assertIn(SCHWARZ_DIAMOND_NAME, TPMS_ITEMS)
        self.assertIn(SCHWARZ_DIAMOND_SURFACE_NAME, TPMS_ITEMS)
        self.assertIn(SCHWARZ_PRIMITIVE_NAME, TPMS_ITEMS)
        self.assertNotIn("Schwarz P", TPMS_ITEMS)
        self.assertNotIn("Schwarz D", TPMS_ITEMS)
        self.assertNotIn("Diamond", TPMS_ITEMS)
        self.assertIn("Lidinoid", TPMS_ITEMS)
        self.assertIn("Fischer Koch Y", TPMS_ITEMS)
        self.assertIn("Schwarz CLP", TPMS_ITEMS)

    def test_schoen_iwp_duplicate_alias_is_not_exposed(self) -> None:
        self.assertIn("IWP", TPMS_ITEMS)
        self.assertNotIn("Schoen IWP", TPMS_ITEMS)
        self.assertNotIn("Schoen IWP", TPMS_EQUATIONS)
        self.assertNotIn("Schoen IWP", TPMS_FUNCTIONS)
        self.assertNotIn("Schoen IWP", JIT_TPMS_FUNCTIONS)

    def test_bcc_duplicate_alias_is_not_exposed_as_tpms(self) -> None:
        self.assertIn("KP Minimal", TPMS_ITEMS)
        self.assertNotIn("BCC", TPMS_ITEMS)
        self.assertNotIn("BCC", TPMS_EQUATIONS)
        self.assertNotIn("BCC", TPMS_FUNCTIONS)
        self.assertNotIn("BCC", JIT_TPMS_FUNCTIONS)

    def test_lattice_equation_descriptions_are_english(self) -> None:
        """Displayed lattice equations must not restore legacy Turkish wording."""
        displayed_text = "\n".join(LATTICE_EQUATIONS.values()).lower()

        for legacy_word in ("aile", "yonler", "cubuklar"):
            self.assertNotIn(legacy_word, displayed_text)

    def test_legacy_tpms_bcc_resolves_to_kp_minimal(self) -> None:
        x, y, z = _sample_grids()
        np.testing.assert_allclose(tpms_library("BCC", x, y, z), tpms_library("KP Minimal", x, y, z))
        self.assertEqual(get_lattice_equation("KP Minimal"), get_lattice_equation("BCC"))

    def test_diamond_forms_keep_their_respective_legacy_fields(self) -> None:
        """Surface and alternate nodal labels must retain their intended fields."""
        x, y, z = _sample_grids()
        surface = tpms_library(SCHWARZ_DIAMOND_SURFACE_NAME, x, y, z)
        alternate = tpms_library(SCHWARZ_DIAMOND_NAME, x, y, z)
        np.testing.assert_allclose(tpms_library("Schwarz D", x, y, z), surface)
        np.testing.assert_allclose(tpms_library("Diamond", x, y, z), alternate)
        self.assertFalse(np.allclose(surface, alternate))

    def test_schwarz_p_legacy_name_uses_the_short_display_name(self) -> None:
        """The compact Primitive label must retain the original field."""
        x, y, z = _sample_grids()
        np.testing.assert_allclose(tpms_library("Schwarz P", x, y, z), tpms_library(SCHWARZ_PRIMITIVE_NAME, x, y, z))

    def test_legacy_reference_suffix_still_resolves_equation(self) -> None:
        legacy_name = f"Lidinoid{EXPERIMENTAL_REFERENCE_SUFFIX}"
        self.assertEqual(get_lattice_equation("Lidinoid"), get_lattice_equation(legacy_name))
        self.assertNotIn(EXPERIMENTAL_REFERENCE_SUFFIX, get_lattice_equation(legacy_name))

    def test_lidinoid_equation_matches_runtime_field(self) -> None:
        x, y, z = _sample_grids()
        expected = _lidinoid_field(x, y, z)
        np.testing.assert_allclose(tpms_library("Lidinoid", x, y, z), expected)
        self.assertEqual(LIDINOID_EQUATION, get_lattice_equation("Lidinoid"))

    def test_fischer_koch_y_equation_matches_runtime_field(self) -> None:
        x, y, z = _sample_grids()
        expected = _fischer_koch_y_field(x, y, z)
        np.testing.assert_allclose(tpms_library("Fischer Koch Y", x, y, z), expected)
        self.assertEqual(FISCHER_KOCH_Y_EQUATION, get_lattice_equation("Fischer Koch Y"))


def _sample_grids() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.array([0.2, 0.7], dtype=np.float64),
        np.array([0.4, 1.1], dtype=np.float64),
        np.array([0.6, 1.3], dtype=np.float64),
    )


def _lidinoid_field(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    return (
        np.sin(x) * np.sin(2 * y) * np.cos(z)
        + np.sin(2 * x) * np.cos(y) * np.sin(z)
        + np.cos(x) * np.sin(y) * np.sin(2 * z)
        - np.cos(2 * x) * np.cos(2 * y)
        - np.cos(2 * x) * np.cos(2 * z)
        - np.cos(2 * y) * np.cos(2 * z)
        + 0.3
    )


def _fischer_koch_y_field(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    return (
        np.sin(x) * np.sin(y) * np.sin(z)
        + np.cos(x) * np.cos(y) * np.cos(z)
        + np.sin(2 * x) * np.sin(y)
        + np.cos(x) * np.sin(2 * y)
        + np.sin(x) * np.sin(2 * z)
        + np.sin(2 * x) * np.cos(z)
        + np.sin(2 * y) * np.sin(z)
        + np.cos(y) * np.sin(2 * z)
    )
