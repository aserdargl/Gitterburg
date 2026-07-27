"""Tests for safe equation-driven Texture displacement."""

import numpy as np
import pyvista as pv

from services.texture.equation_displacement import apply_equation_displacement


def test_equation_displaces_selected_surface_vertices() -> None:
    """A valid local equation must move selected vertices and preserve cells."""
    mesh = pv.Plane(i_resolution=3, j_resolution=3).triangulate()
    original = mesh.points.copy()

    result = apply_equation_displacement(mesh, set(range(mesh.n_cells)), "sin(2*pi*U/L)", 0.25, 0.8, "Both")

    assert result.is_success
    assert result.value.n_cells == mesh.n_cells
    assert not np.allclose(result.value.points, original)


def test_equation_rejects_unknown_python_names() -> None:
    """The shared AST validator must reject arbitrary Python access."""
    mesh = pv.Plane().triangulate()

    result = apply_equation_displacement(mesh, {0}, "__import__('os')", 0.2, 1.0, "Raised")

    assert not result.is_success
    assert result.error


def test_equation_rejects_empty_selection() -> None:
    """Equation displacement must not mutate a mesh without selected faces."""
    result = apply_equation_displacement(pv.Plane().triangulate(), set(), "U", 0.2, 1.0, "Both")

    assert not result.is_success
    assert result.error == "Select at least one valid surface face."
