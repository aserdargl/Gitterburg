"""Precision regressions and coordinate diagnostics for STEP mesh triangles."""

import numpy as np
import pytest

from services.step_mesh_diagnostics import step_mesh_input_error
from services.step_triangle_analysis import triangle_area_masks


@pytest.mark.parametrize("scale", [1e-12, 1e-24])
def test_float32_false_zero_does_not_fail_area_validation(scale):
    """Both norm and cross-product underflow must be distinguished from zero area."""
    vertices = np.array([[0, 0, 0], [scale, 0, 0], [0, scale, 0]], dtype=np.float32)
    faces = np.array([[0, 1, 2]])
    coincident, collinear, precision, arithmetic = triangle_area_masks(vertices[faces])
    assert precision.tolist() == [True]
    assert not np.any(coincident | collinear | arithmetic)
    assert step_mesh_input_error(vertices, faces) is None


def test_coordinate_equality_detects_different_vertex_ids():
    """Distinct indices at identical coordinates must be classified as coincident."""
    vertices = np.array([[1, 2, 3], [1, 2, 3], [4, 5, 6]], dtype=np.float32)
    error = step_mesh_input_error(vertices, np.array([[0, 1, 2]]))
    assert "Triangles with coincident vertex coordinates: 1. Example IDs: [0]" in error
    assert "distinct collinear vertices" not in error
    assert "faces[0] vertex coordinates (same order as indices) = [[1.0, 2.0, 3.0], [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]" in error


def test_distinct_collinear_coordinates_have_separate_category():
    """Collinear points must remain errors under the float64 calculation."""
    vertices = np.array([[0, 0, 0], [1, 2, 3], [2, 4, 6]], dtype=np.float32)
    error = step_mesh_input_error(vertices, np.array([[0, 1, 2]]))
    assert "Triangles with distinct collinear vertices (float64 check): 1. Example IDs: [0]" in error
    assert "Triangles with coincident vertex coordinates:" not in error


def test_mixed_report_retains_ids_and_distinguishes_precision_notes():
    """Precision-only faces must be notes, excluded from the true degenerate count."""
    vertices = np.array([[0, 0, 0], [1e-12, 0, 0], [0, 1e-12, 0], [2e-12, 0, 0]], dtype=np.float32)
    faces = np.array([[0, 1, 2], [0, 0, 1], [0, 1, 3], [0, 1, 9]])
    error = step_mesh_input_error(vertices, faces)
    assert "collinear vertices): 2. Example IDs: [1, 2]" in error
    assert "coincident vertex coordinates: 1. Example IDs: [1]" in error
    assert "distinct collinear vertices (float64 check): 1. Example IDs: [2]" in error
    assert "not rejected by area validation): 1. Example IDs: [0]" in error
    assert "Faces with out-of-range indices: 1. Example IDs: [3]" in error
    assert "faces[3] vertex coordinates" not in error


def test_float64_input_is_not_rounded_to_float32_for_diagnosis():
    """Higher-precision coordinates must not gain an invented float32 failure."""
    vertices = np.array([[0, 0, 0], [1e-12, 0, 0], [0, 1e-12, 0]], dtype=np.float64)
    masks = triangle_area_masks(vertices[np.array([[0, 1, 2]])])
    assert not any(np.any(mask) for mask in masks)


def test_arithmetic_overflow_is_reported_instead_of_accepted():
    """Finite inputs with overflowing cross products need an explicit error."""
    vertices = np.array([[0, 0, 0], [1e308, 0, 0], [0, 1e308, 0]])
    error = step_mesh_input_error(vertices, np.array([[0, 1, 2]]))
    assert "area could not be classified): 1. Example IDs: [0]" in error

