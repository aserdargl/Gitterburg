"""Regression coverage for revising applied advanced brick patterns."""

import pyvista as pv

from services.texture.advanced_brick_edit_state import AdvancedBrickEditState
from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment, AdvancedBrickPattern


def test_edit_state_retains_an_independent_source_mesh() -> None:
    """Editing must restore the source instead of the mesh containing brick shells."""
    source = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    applied = source.copy(deep=True)
    applied.points[:, 2] += 0.4

    state = AdvancedBrickEditState.create(source, {0, 1}, AdvancedBrickPattern(2.0, 1.0, 0.2, 0.4), AdvancedBrickAlignment(), "#C2410C", applied)
    source.points[:, 2] += 1.0

    assert state.source_mesh.bounds.z_max == 0.0
    assert state.matches_applied_mesh(applied)


def test_edit_state_rejects_a_mesh_changed_after_brick_application() -> None:
    """Editing must not discard geometry operations made after the brick operation."""
    source = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    state = AdvancedBrickEditState.create(source, {0, 1}, AdvancedBrickPattern(2.0, 1.0, 0.2, 0.4), AdvancedBrickAlignment(), "#C2410C", source)
    changed = source.copy(deep=True)
    changed.points[:, 2] += 0.1

    assert not state.matches_applied_mesh(changed)

