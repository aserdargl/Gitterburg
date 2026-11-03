"""Bounded predicates preserve exact double-precision triangle classification."""

import numpy as np
import pytest

import core.triangle_geometry as geometry


@pytest.mark.parametrize("dtype", [np.float32, np.float64, np.int64])
def test_batched_predicate_matches_reference_and_preserves_inputs(monkeypatch, dtype):
    rng = np.random.default_rng(42)
    vertices = rng.integers(-10, 10, size=(80, 3)).astype(dtype)
    faces = rng.integers(0, len(vertices), size=(301, 3), dtype=np.int32)
    faces[::7, 1] = faces[::7, 0]
    before_vertices, before_faces = vertices.copy(), faces.copy()
    expected = np.all(geometry.triangle_cross_products(vertices[faces]) == 0, axis=1)
    monkeypatch.setattr(geometry, "TRIANGLE_PREDICATE_BATCH_SIZE", 17)
    np.testing.assert_array_equal(geometry.zero_area_triangle_mask(vertices, faces), expected)
    np.testing.assert_array_equal(vertices, before_vertices)
    np.testing.assert_array_equal(faces, before_faces)


def test_tiny_and_translated_triangles_are_not_rounded_away():
    vertices = np.array([[1, 0, 0], [1 + 1e-9, 0, 0], [1, 1e-12, 0],
                         [2, 0, 0]], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 1, 3], [0, 0, 2]], dtype=np.int32)
    np.testing.assert_array_equal(geometry.zero_area_triangle_mask(vertices, faces),
                                  [False, True, True])


def test_empty_noncontiguous_and_nonfinite_inputs_match_reference(monkeypatch):
    vertices = np.array([[0, 0, 0], [1e308, 0, 0], [0, 1e308, 0],
                         [np.nan, 0, 0], [np.inf, 1, 0]], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 3, 4], [0, 0, 0], [1, 1, 2]])[::-1]
    expected = np.all(geometry.triangle_cross_products(vertices[faces]) == 0, axis=1)
    monkeypatch.setattr(geometry, "TRIANGLE_PREDICATE_BATCH_SIZE", 2)
    np.testing.assert_array_equal(geometry.zero_area_triangle_mask(vertices, faces), expected)
    assert geometry.zero_area_triangle_mask(vertices, faces[:0]).shape == (0,)
