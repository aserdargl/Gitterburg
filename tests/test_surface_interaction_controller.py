"""Regression coverage for global viewport surface interaction."""

from functools import partial

import pytest
import pyvista as pv
import vtk

from services.surface_interaction_controller import SurfaceInteractionController
from services.virtual_bounding_surface import build_virtual_box_surface


class _Interactor:
    def __init__(self) -> None:
        self.position = (10, 10)
        self.observers = {}

    def AddObserver(self, event, callback, priority=0.0):
        observer_id = len(self.observers) + 1
        self.observers[observer_id] = (event, callback, priority)
        return observer_id

    def RemoveObserver(self, observer_id) -> None:
        self.observers.pop(observer_id, None)

    def GetEventPosition(self):
        return self.position


class _Picker:
    def __init__(self) -> None:
        self.actor = None
        self.cell_id = -1
        self.point = (0.0, 0.0, 0.0)
        self.pick_list = []
        self.pick_count = 0

    def Pick(self, _x, _y, _z, _renderer) -> None:
        self.pick_count += 1

    def GetActor(self):
        return self.actor

    def GetCellId(self) -> int:
        return self.cell_id

    def GetPickPosition(self):
        return self.point

    def InitializePickList(self) -> None:
        self.pick_list = []

    def PickFromListOff(self) -> None:
        return None

    def PickFromListOn(self) -> None:
        return None

    def AddPickList(self, actor) -> None:
        self.pick_list.append(actor)


class _Plotter:
    def __init__(self) -> None:
        self.renderer = vtk.vtkRenderer()


def _actor_for(mesh):
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(mesh)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    return actor


def _controller():
    picker = _Picker()
    interactor = _Interactor()
    overlay = vtk.vtkRenderer()
    changes = []
    controller = SurfaceInteractionController(
        vtk, picker, _Plotter(), interactor, overlay,
        partial(build_virtual_box_surface, pv), changes.append,
    )
    return controller, picker, interactor, overlay, changes


def _enabled_controller():
    controller, picker, interactor, overlay, changes = _controller()
    controller.set_enabled(True)
    return controller, picker, interactor, overlay, changes


def _selection_actor(controller):
    return next(iter(controller._targets.values())).selection_actor


def test_scene_rebuild_can_defer_interaction_renders_until_final_frame():
    controller, picker, _interactor, overlay, _changes = _controller()
    renders = []
    controller._render = lambda: renders.append(True)
    actor = _actor_for(pv.Cube())
    controller.set_enabled(True, render=False)
    controller.set_targets([actor], render=False)
    assert picker.pick_list
    assert not renders
    controller.clear_targets(render=False)
    assert not picker.pick_list
    assert not controller._targets
    assert overlay.GetActors().GetNumberOfItems() == 0
    assert not renders
    controller.set_targets([actor])
    assert len(renders) == 1
    controller.set_enabled(False)
    assert len(renders) == 2


def test_hover_highlights_one_virtual_bounding_face() -> None:
    """Hover must select a virtual box face, never source-material triangles."""
    controller, picker, interactor, overlay, changes = _enabled_controller()
    actor = _actor_for(pv.Sphere(theta_resolution=24, phi_resolution=24))
    controller.set_targets([actor])
    target = next(iter(controller._targets.values()))
    picker.actor, picker.cell_id = target.selection_actor, 0
    controller.on_mouse_move(None, None)
    assert target.mesh.n_cells == 6
    assert controller._hover_hit.face_ids == frozenset((0,))
    assert overlay.GetActors().GetNumberOfItems() == 2
    assert changes == []


def test_ctrl_click_selects_and_empty_click_releases_the_surface() -> None:
    """Ctrl+Click must persist one surface and a background click must clear it."""
    controller, picker, interactor, overlay, changes = _enabled_controller()
    actor = _actor_for(pv.Box().triangulate())
    controller.set_targets([actor])
    picker.actor, picker.cell_id = _selection_actor(controller), 0
    controller.on_left_button_press(None, None)
    controller.pointer_release(interactor.position, control_pressed=True)
    assert changes[-1] is not None
    picker.actor, picker.cell_id = None, -1
    controller.on_left_button_press(None, None)
    controller.on_left_button_release(None, None)
    assert changes[-1] is None
    assert overlay.GetActors().GetNumberOfItems() == 1


def test_plain_click_cannot_select_a_surface() -> None:
    """Selection mode must still require Ctrl for a new surface selection."""
    controller, picker, interactor, _overlay, changes = _enabled_controller()
    actor = _actor_for(pv.Box().triangulate())
    controller.set_targets([actor])
    picker.actor, picker.cell_id = _selection_actor(controller), 0
    controller.pointer_press(interactor.position)
    controller.pointer_release(interactor.position)
    assert changes == []


def test_selection_mode_emphasizes_and_restores_surface_edges() -> None:
    """The toggle must expose true feature edges only in its temporary layer."""
    controller, _picker, _interactor, overlay, _changes = _controller()
    actor = _actor_for(pv.Box().triangulate())
    actor.GetProperty().EdgeVisibilityOff()
    controller.set_targets([actor])
    controller.set_enabled(True)
    assert overlay.GetActors().GetNumberOfItems() == 1
    assert actor.GetProperty().GetEdgeVisibility() == 0
    controller.set_enabled(False)
    assert overlay.GetActors().GetNumberOfItems() == 0
    assert actor.GetProperty().GetEdgeVisibility() == 0


def test_plain_click_on_another_surface_clears_selection() -> None:
    """A click away from the retained face must release it without selecting another."""
    controller, picker, interactor, _overlay, changes = _enabled_controller()
    actor = _actor_for(pv.Box().triangulate())
    controller.set_targets([actor])
    picker.actor, picker.cell_id = _selection_actor(controller), 0
    controller.pointer_press(interactor.position)
    controller.pointer_release(interactor.position, control_pressed=True)
    picker.cell_id = 2
    controller.pointer_press(interactor.position)
    controller.pointer_release(interactor.position)
    assert changes[-1] is None


def test_camera_drag_does_not_change_surface_selection() -> None:
    """Pointer movement beyond click tolerance must remain a camera drag."""
    controller, picker, interactor, _overlay, changes = _enabled_controller()
    actor = _actor_for(pv.Box().triangulate())
    controller.set_targets([actor])
    picker.actor, picker.cell_id = _selection_actor(controller), 0
    controller.on_left_button_press(None, None)
    interactor.position = (30, 30)
    controller.on_left_button_release(None, None)
    assert changes == []


def test_first_camera_move_uses_current_qt_position_without_surface_pick() -> None:
    """The first drag event must not run an expensive pick from stale VTK coordinates."""
    controller, picker, interactor, _overlay, changes = _enabled_controller()
    actor = _actor_for(pv.Box().triangulate())
    controller.set_targets([actor])
    controller.pointer_press((10, 10))
    controller.pointer_move((30, 30))
    assert interactor.GetEventPosition() == (10, 10)
    assert picker.pick_count == 0
    assert changes == []


@pytest.mark.vtk_render
def test_real_vtk_picker_hits_a_registered_surface_actor() -> None:
    """The production picker must resolve a rendered actor and its triangle id."""
    actor, renderer, window = _offscreen_actor_scene()
    window.Render()
    picker = vtk.vtkCellPicker()
    picker.AddPickList(actor)
    picker.PickFromListOn()
    assert picker.Pick(160, 160, 0, renderer) == 1
    assert picker.GetActor() is actor
    assert picker.GetCellId() >= 0


def _offscreen_actor_scene():
    actor = _actor_for(pv.Box().triangulate())
    renderer = vtk.vtkRenderer()
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetSize(320, 320)
    window.AddRenderer(renderer)
    renderer.AddActor(actor)
    camera = renderer.GetActiveCamera()
    camera.SetPosition(3.0, 0.0, 0.0)
    camera.SetFocalPoint(0.0, 0.0, 0.0)
    camera.SetViewUp(0.0, 0.0, 1.0)
    renderer.ResetCamera()
    return actor, renderer, window
