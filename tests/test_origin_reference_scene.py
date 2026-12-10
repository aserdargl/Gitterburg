"""Regression coverage for the world-origin viewport reference."""

import pytest

vtk = pytest.importorskip("vtk")

from ui_components.origin_reference_constants import (  # noqa: E402
    ORIGIN_REFERENCE_BORDER_COLOR,
    ORIGIN_REFERENCE_DEFAULT_SIZE,
    ORIGIN_REFERENCE_MAX_SIZE,
    ORIGIN_REFERENCE_MIN_SIZE,
    ORIGIN_REFERENCE_PLANE_OPACITY,
)
from ui_components.origin_reference_scene import OriginReferenceScene, origin_reference_size  # noqa: E402


def test_reference_size_defaults_and_clamps_to_visual_limits() -> None:
    """Missing, tiny, and huge models must keep a useful reference size."""
    assert origin_reference_size(None) == ORIGIN_REFERENCE_DEFAULT_SIZE
    assert origin_reference_size((0.0, 1.0, 0.0, 1.0, 0.0, 1.0)) == ORIGIN_REFERENCE_MIN_SIZE
    assert origin_reference_size((0.0, 1000.0, 0.0, 1000.0, 0.0, 1000.0)) == ORIGIN_REFERENCE_MAX_SIZE


def test_reference_scene_restores_all_actors_after_scene_clear() -> None:
    """Returning to an empty scene must restore every hidden initial reference."""
    renderer = vtk.vtkRenderer()
    reference = OriginReferenceScene(vtk, renderer)
    reference.show((0.0, 100.0, 0.0, 50.0, 0.0, 25.0))
    actor_count = renderer.GetViewProps().GetNumberOfItems()
    reference.hide()
    reference.show()
    assert actor_count == 13
    assert renderer.GetViewProps().GetNumberOfItems() == actor_count


def test_world_origin_labels_follow_the_positive_arrow_tips():
    reference = OriginReferenceScene(vtk, vtk.vtkRenderer())
    for bounds in (None, (0.0, 40.0, 0.0, 20.0, 0.0, 10.0)):
        reference.show(bounds)
        size = origin_reference_size(bounds)
        assert not reference._axes.GetAxisLabels()
        for index, (axis, label) in enumerate(reference._axis_labels.items()):
            tip = tuple(size if component == index else 0.0 for component in range(3))
            assert label.GetInput() == axis.upper()
            assert label.GetPosition() == pytest.approx(tip)


def test_reference_scene_hides_all_initial_actors_after_object_render() -> None:
    """Adding an object must remove both datum planes and origin axes."""
    renderer = vtk.vtkRenderer()
    reference = OriginReferenceScene(vtk, renderer)
    reference.show()
    reference.hide()
    assert renderer.GetViewProps().GetNumberOfItems() == 0


def test_reference_planes_are_translucent_and_non_pickable() -> None:
    """Datum planes must remain subtle and must not interfere with model picking."""
    reference = OriginReferenceScene(vtk, vtk.vtkRenderer())
    for actor in reference._planes.values():
        assert actor.GetProperty().GetOpacity() == pytest.approx(ORIGIN_REFERENCE_PLANE_OPACITY)
        assert actor.GetPickable() == 0


def test_plane_borders_follow_plane_geometry_with_independent_opacity() -> None:
    reference = OriginReferenceScene(vtk, vtk.vtkRenderer())
    reference.show()
    for name, border in reference._plane_borders.items():
        mapper = border.GetMapper()
        assert mapper is reference._planes[name].GetMapper()
        assert mapper.GetInput().GetCell(0).GetNumberOfPoints() == 4
        assert border.GetProperty().GetRepresentationAsString() == "Wireframe"
        assert border.GetProperty().GetColor() == pytest.approx(ORIGIN_REFERENCE_BORDER_COLOR)
        assert border.GetProperty().GetOpacity() == 1.0
        assert border.GetPickable() == 0


def test_reference_uses_a_camera_synced_overlay_renderer() -> None:
    """World references must remain visible without joining the removable model scene."""
    renderer = vtk.vtkRenderer()
    window = vtk.vtkRenderWindow()
    window.AddRenderer(renderer)
    reference = OriginReferenceScene(vtk, renderer, window)
    reference.show()
    assert window.GetRenderers().GetNumberOfItems() == 2
    assert reference._renderer.GetActiveCamera() is renderer.GetActiveCamera()
