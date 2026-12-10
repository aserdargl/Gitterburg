"""Check orientation marker picking without creating an OpenGL context."""

from math import isclose

import vtk

from ui_components.corner_axes_interaction import CORNER_AXES_VIEWPORT, CornerAxesInteraction
from ui_components.render_camera_constants import ISO_CAMERA_VIEW


def test_corner_axes_hit_follows_camera_and_viewport_size():
    render_window = vtk.vtkGenericOpenGLRenderWindow()
    scene = vtk.vtkRenderer()
    render_window.AddRenderer(scene)
    interactor = vtk.vtkRenderWindowInteractor()
    interactor.SetRenderWindow(render_window)
    actor = vtk.vtkAxesActor()
    marker = vtk.vtkOrientationMarkerWidget()
    marker.SetOrientationMarker(actor)
    marker.SetInteractor(interactor)
    marker.SetCurrentRenderer(scene)
    marker.SetViewport(*CORNER_AXES_VIEWPORT)
    marker.SetEnabled(1)
    marker.InteractiveOff()
    renderer = marker.GetRenderer()
    interaction = CornerAxesInteraction(marker, actor, None)

    def project(*point):
        renderer.SetWorldPoint(*point, 1)
        renderer.WorldToDisplay()
        return tuple(round(coordinate) for coordinate in renderer.GetDisplayPoint()[:2])

    for size, direction, ratio in (((900, 650), (1, -1, 1), 1), ((1800, 1300), (-1, -1, 1), 2)):
        render_window.SetSize(*size)
        camera = renderer.GetActiveCamera()
        camera.SetPosition(*direction)
        camera.SetViewUp(0, 0, 1)
        renderer.ResetCamera()
        assert interaction.axis_at(project(0.8, 0, 0), ratio) == "X"
        assert interaction.axis_at(project(0, 0.8, 0), ratio) == "Y"
        assert interaction.axis_at(project(0, 0, 0.8), ratio) == "Z"
        assert interaction.axis_at(project(0, 0, 0), ratio) == ISO_CAMERA_VIEW
        assert interaction.axis_at((size[0] // 2, size[1] // 2), ratio) is None

    marker.SetEnabled(0)
    assert interaction.axis_at(project(0.8, 0, 0), 2) is None


def test_only_hovered_axis_shaft_grows_and_origin_is_highlighted_separately():
    actor = vtk.vtkAxesActor()
    interaction = CornerAxesInteraction(None, actor, None)
    x_shaft, y_shaft = actor.GetXAxisShaftProperty(), actor.GetYAxisShaftProperty()
    x_shaft.SetLineWidth(1.25)
    assert interaction.set_hovered_axis("X")
    assert isclose(x_shaft.GetLineWidth(), 2.45, abs_tol=1e-6)
    assert actor.GetTotalLength() == (1.04, 1, 1)
    assert y_shaft.GetLineWidth() == 1
    assert not interaction.set_hovered_axis("X")
    assert interaction.set_hovered_axis("Y")
    assert x_shaft.GetLineWidth() == 1.25
    assert isclose(y_shaft.GetLineWidth(), 2.2, abs_tol=1e-6)
    assert actor.GetTotalLength() == (1, 1.04, 1)
    base_color = interaction.origin.GetProperty().GetColor()
    assert interaction.set_hovered_axis(ISO_CAMERA_VIEW)
    assert y_shaft.GetLineWidth() == 1
    assert actor.GetTotalLength() == (1, 1, 1)
    assert interaction.origin.GetScale() == (1.4, 1.4, 1.4)
    assert interaction.origin.GetProperty().GetColor() != base_color
    assert interaction.set_hovered_axis(None)
    assert interaction.origin.GetScale() == (1, 1, 1)
    assert interaction.origin.GetProperty().GetColor() == base_color
