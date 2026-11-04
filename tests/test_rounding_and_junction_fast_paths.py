"""Fast paths for sandwich fillets and node junctions return exactly the full-grid result."""

import numpy as np
from scipy.ndimage import distance_transform_edt

from services.node_sphere_field import _separable_axes, union_node_junctions
from services.sandwich_rounding import _connected_union, _grid_spacing, _rounding_window, rounded_sandwich_union
from services.sandwich_rounding_constants import ROUNDING_HALF_CELL


def _full_grid_rounding(core, panel, coordinates, radius, footprint=None):
    """The previous implementation: one distance transform over the whole block."""
    combined = _connected_union(core, panel, coordinates)
    spacing = _grid_spacing(coordinates)
    distance = distance_transform_edt(core >= 0, sampling=spacing)
    distance = np.maximum(distance - min(spacing) * ROUNDING_HALF_CELL, 0)
    corridor = (core >= 0) & (panel >= 0) & (distance < radius) & (panel < radius)
    fillet = radius - np.hypot(radius - distance, radius - panel)
    if footprint is not None:
        fillet = np.maximum(fillet, footprint)
    return np.where(corridor, np.minimum(combined, fillet), combined).astype(combined.dtype)


def _block(z_offset=0.0, spacing=0.25):
    axes = [np.arange(40, dtype=np.float32) * spacing for _ in range(3)]
    axes[2] = axes[2] + np.float32(z_offset)
    x, y, z = np.meshgrid(*axes, indexing="ij")
    core = (np.sin(x * 2.1) * np.cos(y * 1.7) + np.sin(z * 1.3) - 0.2).astype(np.float32)
    panel = (z - np.float32(8.5)).astype(np.float32) * np.float32(-1.0)
    return core, panel, (x, y, z)


def test_fillets_match_the_full_block_transform_bit_for_bit():
    core, panel, coordinates = _block()
    for radius in (0.5, 1.0, 1.7):
        expected = _full_grid_rounding(core, panel, coordinates, radius)
        result = rounded_sandwich_union(core, panel, coordinates, radius)
        assert result.dtype == expected.dtype
        assert np.array_equal(result, expected)
    window = _rounding_window(panel, 1.0, _grid_spacing(coordinates))
    assert window is not None and window[2].start > 0


def test_footprint_limits_are_kept():
    core, panel, coordinates = _block()
    footprint = np.where(coordinates[0] > 5.0, 0.3, -1.0).astype(np.float32)
    expected = _full_grid_rounding(core, panel, coordinates, 1.0, footprint)
    assert np.array_equal(rounded_sandwich_union(core, panel, coordinates, 1.0, footprint), expected)


def test_blocks_away_from_panels_skip_the_distance_transform():
    core, panel, coordinates = _block(z_offset=-30.0)
    assert _rounding_window(panel, 1.0, _grid_spacing(coordinates)) is None
    assert np.array_equal(rounded_sandwich_union(core, panel, coordinates, 1.0),
                          _full_grid_rounding(core, panel, coordinates, 1.0))


def test_axis_aligned_phase_grids_become_lines_and_rotated_grids_stay_full():
    axes = [np.linspace(0, 6, n, dtype=np.float32) for n in (7, 9, 11)]
    grids = np.meshgrid(*axes, indexing="ij")
    lines = _separable_axes(tuple(grids))
    assert [line.shape for line in lines] == [(7, 1, 1), (1, 9, 1), (1, 1, 11)]
    rotated = (grids[0] + grids[1], grids[1] - grids[0], grids[2])
    assert _separable_axes(rotated) is rotated


def test_junction_union_is_identical_with_lines():
    axes = [np.arange(n, dtype=np.float32) * 0.2667 for n in (30, 31, 32)]
    coordinates = tuple(np.meshgrid(*axes, indexing="ij"))
    signed = (np.cos(coordinates[0]) - 0.4).astype(np.float32)
    for shape in ("Sphere", "Octahedron", "Rounded Cube"):
        values = {"lattice_family": "lattice", "tpms": "BCC", "cell": 8.0,
                  "node_sphere_diameter_mm": 1.0, "node_junction_shape": shape}
        result = union_node_junctions(signed, values, coordinates)
        import services.node_sphere_field as module
        original = module._separable_axes
        module._separable_axes = lambda phase: phase
        try:
            expected = union_node_junctions(signed, values, coordinates)
        finally:
            module._separable_axes = original
        assert result.dtype == expected.dtype
        assert np.array_equal(result, expected), shape
