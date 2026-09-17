"""Fast incidence counting preserves the complete original integer semantics."""

import numpy as np
import pytest

from core.mesh_edge_incidence import unique_edge_counts


@pytest.mark.parametrize("dtype", [np.int32, np.int64, np.uint32, np.uint64])
def test_random_reversed_and_repeated_edges_match_reference(dtype):
    """Ordering, counts and input arrays must remain identical to row-wise unique."""
    edges = np.random.default_rng(42).integers(0, 100, (10000, 2)).astype(dtype)
    original = edges.copy()
    expected = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    actual = unique_edge_counts(edges)
    np.testing.assert_array_equal(actual[0], expected[0])
    np.testing.assert_array_equal(actual[1], expected[1])
    np.testing.assert_array_equal(edges, original)
    assert actual[0].dtype == dtype


@pytest.mark.parametrize("values", [[], [[0, 0]], [[-1, 2], [2, -1]],
                                   [[2**32-1, 0], [0, 2**32-1]],
                                   [[2**32, 1], [1, 2**32], [0, 1]]])
def test_empty_self_edges_and_large_ids_preserve_exact_counts(values):
    """Encoding limits must not truncate large identifiers or collide with smaller ones."""
    edges = np.array(values, dtype=np.int64).reshape(-1, 2)
    expected = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    actual = unique_edge_counts(edges)
    np.testing.assert_array_equal(actual[0], expected[0])
    np.testing.assert_array_equal(actual[1], expected[1])

