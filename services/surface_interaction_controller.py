"""Global hover and click selection for rendered engineering surfaces."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import hypot, isfinite

from services.surface_interaction_constants import (
    SURFACE_CLICK_TOLERANCE_PX,
    SURFACE_HOVER_COLOR,
    SURFACE_HOVER_OPACITY,
    SURFACE_MODE_EDGE_COLOR,
    SURFACE_MODE_EDGE_LINE_WIDTH,
    SURFACE_MODE_EDGE_OPACITY,
    SURFACE_MODE_FACE_OPACITY,
    SURFACE_SELECTED_COLOR,
    SURFACE_SELECTED_OPACITY,
)


@dataclass(frozen=True)
class SurfacePickTarget:
    """Connect one rendered object with its six-face virtual selection shell."""

    actor: object
    mesh: object
    selection_actor: object


@dataclass(frozen=True)
class SurfaceHit:
    """Describe one logical surface hit in world coordinates."""

    target: SurfacePickTarget
    cell_id: int
    point: tuple[float, float, float]
    face_ids: frozenset[int]


class SurfaceInteractionController:
    """Select one of six virtual bounding faces around rendered objects."""

    def __init__(self, vtk_module, picker, plotter, interactor, overlay_renderer,
                 virtual_surface_builder: Callable, on_selection_changed: Callable) -> None:
        """Bind injected rendering dependencies to one viewport."""
        self._bind_dependencies(vtk_module, picker, plotter, interactor, overlay_renderer,
                                virtual_surface_builder, on_selection_changed)
        self._initialize_state()

    def _bind_dependencies(self, vtk_module, picker, plotter, interactor, overlay_renderer,
                           virtual_surface_builder: Callable, on_selection_changed: Callable) -> None:
        self._vtk = vtk_module
        self._picker = picker
        self._plotter = plotter
        self._interactor = interactor
        self._overlay_renderer = overlay_renderer
        self._virtual_surface_builder = virtual_surface_builder
        self._on_selection_changed = on_selection_changed

    def _initialize_state(self) -> None:
        self._targets: dict[int, SurfacePickTarget] = {}
        self._hover_hit = self._selected_hit = None
        self._hover_actor = self._selected_actor = None
        self._press_position: tuple[int, int] | None = None
        self._picked_targets: dict[int, SurfacePickTarget] = {}
        self._enabled = False

    def set_targets(self, actors: Iterable[object], *, render: bool = True) -> None:
        """Replace the pickable actors while preserving stable target bindings."""
        targets = self._build_targets(actors)
        self._clear_mode_actors()
        self._clear_selection(notify=False, render=False)
        self._targets = targets
        self._sync_picker_targets()
        self._apply_target_edges()
        if render:
            self._render()

    def clear_targets(self, *, render: bool = True) -> None:
        """Remove every pick target and selection overlay."""
        self._clear_mode_actors()
        self._clear_selection(notify=False, render=False)
        self._targets = {}
        self._sync_picker_targets()
        if render:
            self._render()

    def set_enabled(self, enabled: bool, *, render: bool = True) -> None:
        """Enable global surface interaction without disturbing other tools."""
        enabled = bool(enabled)
        if enabled == self._enabled:
            return
        self._enabled = enabled
        if enabled:
            self._apply_target_edges()
        else:
            self._clear_mode_actors()
            self._clear_selection(render=False)
        if render:
            self._render()

    def cleanup(self) -> None:
        """Detach observers and remove owned overlay actors."""
        self.clear_targets()

    def on_mouse_move(self, _caller, _event) -> None:
        """Show the logical surface currently under the pointer."""
        self.pointer_move(self._interactor.GetEventPosition())

    def pointer_move(self, position: tuple[int, int]) -> None:
        """Update hover from one viewport position in VTK coordinates."""
        if not self._enabled or self._is_dragging(position):
            return
        hit = self._pick(position, reuse_hover=True)
        if self._same_surface(hit, self._hover_hit):
            return
        self._set_hover(hit)

    def on_left_button_press(self, _caller, _event) -> None:
        """Remember the press location so camera drags never select a surface."""
        self.pointer_press(self._interactor.GetEventPosition())

    def pointer_press(self, position: tuple[int, int]) -> None:
        """Begin one possible surface click at a VTK viewport position."""
        if self._enabled:
            self._press_position = position

    def on_left_button_release(self, _caller, _event) -> None:
        """Select on a true click, or clear when the click hits empty space."""
        self.pointer_release(self._interactor.GetEventPosition(), self._control_pressed())

    def pointer_release(self, position: tuple[int, int], control_pressed: bool = False) -> None:
        """Select with Ctrl+Click, clear elsewhere, or ignore a camera drag."""
        is_click = self._enabled and self._within_click_tolerance(position)
        self._press_position = None
        if not is_click:
            return
        hit = self._pick(position)
        if control_pressed:
            self._set_selected(hit)
        elif not self._same_surface(hit, self._selected_hit):
            self._clear_selection()

    def _control_pressed(self) -> bool:
        getter = getattr(self._interactor, "GetControlKey", None)
        return bool(getter()) if callable(getter) else False

    def _build_targets(self, actors: Iterable[object]) -> dict[int, SurfacePickTarget]:
        targets = {}
        for actor in actors:
            target = self._target_for(actor)
            if target is not None:
                targets[id(actor)] = target
        return targets

    def _target_for(self, actor) -> SurfacePickTarget | None:
        if actor is None or actor.GetMapper() is None:
            return None
        dataset = actor.GetMapper().GetInput()
        if dataset is None or dataset.GetNumberOfCells() <= 0:
            return None
        bounds = tuple(float(value) for value in actor.GetBounds())
        if len(bounds) != 6 or not all(isfinite(value) for value in bounds):
            return None
        try:
            mesh = self._virtual_surface_builder(bounds)
        except ValueError:
            return None
        return SurfacePickTarget(actor, mesh, self._mode_surface_actor(mesh))

    def _sync_picker_targets(self) -> None:
        self._picker.InitializePickList()
        self._picked_targets = {}
        if not self._targets:
            self._picker.PickFromListOff()
            return
        self._picker.PickFromListOn()
        for target in self._targets.values():
            self._picker.AddPickList(target.selection_actor)
            self._picked_targets[id(target.selection_actor)] = target

    def _apply_target_edges(self) -> None:
        if not self._enabled:
            return
        for target in self._targets.values():
            if not self._overlay_renderer.HasViewProp(target.selection_actor):
                self._overlay_renderer.AddActor(target.selection_actor)

    def _mode_surface_actor(self, mesh):
        mapper = self._vtk.vtkPolyDataMapper()
        mapper.SetInputData(mesh)
        actor = self._vtk.vtkActor()
        actor.SetMapper(mapper)
        self._style_mode_surface(actor)
        return actor

    @staticmethod
    def _style_mode_surface(actor) -> None:
        prop = actor.GetProperty()
        prop.SetEdgeColor(*SURFACE_MODE_EDGE_COLOR)
        prop.SetColor(*SURFACE_MODE_EDGE_COLOR)
        prop.SetEdgeOpacity(SURFACE_MODE_EDGE_OPACITY)
        prop.SetOpacity(SURFACE_MODE_FACE_OPACITY)
        prop.SetLineWidth(SURFACE_MODE_EDGE_LINE_WIDTH)
        prop.EdgeVisibilityOn()
        prop.LightingOff()
        actor.PickableOn()

    def _clear_mode_actors(self) -> None:
        for target in self._targets.values():
            self._remove_actor(target.selection_actor)

    def _pick(self, position: tuple[int, int], reuse_hover: bool = False) -> SurfaceHit | None:
        self._picker.Pick(position[0], position[1], 0, self._overlay_renderer)
        target = self._picked_targets.get(id(self._picker.GetActor()))
        cell_id = int(self._picker.GetCellId())
        if target is None or cell_id < 0:
            return None
        if reuse_hover and self._hover_contains(target, cell_id):
            return self._hover_hit
        point = tuple(float(value) for value in self._picker.GetPickPosition())
        return SurfaceHit(target, cell_id, point, frozenset((cell_id,)))

    def _hover_contains(self, target: SurfacePickTarget, cell_id: int) -> bool:
        hit = self._hover_hit
        return hit is not None and hit.target.actor is target.actor and cell_id in hit.face_ids

    def _set_hover(self, hit: SurfaceHit | None) -> None:
        self._remove_actor(self._hover_actor)
        self._hover_hit = hit
        if hit is None or self._same_surface(hit, self._selected_hit):
            self._hover_actor = None
        else:
            self._hover_actor = self._overlay_actor(hit, SURFACE_HOVER_COLOR, SURFACE_HOVER_OPACITY)
        self._render()

    def _set_selected(self, hit: SurfaceHit | None) -> None:
        self._remove_actor(self._selected_actor)
        self._selected_hit = hit
        self._selected_actor = None if hit is None else self._overlay_actor(
            hit, SURFACE_SELECTED_COLOR, SURFACE_SELECTED_OPACITY,
        )
        self._set_hover(None)
        self._on_selection_changed(hit)

    def _clear_selection(self, notify: bool = True, *, render: bool = True) -> None:
        had_selection = self._selected_hit is not None
        self._remove_actor(self._selected_actor)
        self._selected_actor = self._selected_hit = None
        self._clear_hover(render=render)
        if had_selection and notify:
            self._on_selection_changed(None)

    def _clear_hover(self, *, render: bool = True) -> None:
        self._remove_actor(self._hover_actor)
        self._hover_actor = self._hover_hit = None
        if render:
            self._render()

    def _overlay_actor(self, hit: SurfaceHit, color, opacity: float):
        cells = hit.target.mesh.extract_cells(list(hit.face_ids))
        surface = cells.extract_surface(algorithm="dataset_surface")
        mapper = self._vtk.vtkPolyDataMapper()
        mapper.SetInputData(surface)
        actor = self._vtk.vtkActor()
        actor.SetMapper(mapper)
        self._style_overlay(actor, color, opacity)
        self._overlay_renderer.AddActor(actor)
        return actor

    @staticmethod
    def _style_overlay(actor, color, opacity: float) -> None:
        prop = actor.GetProperty()
        prop.SetColor(*color)
        prop.SetOpacity(opacity)
        prop.EdgeVisibilityOff()
        prop.LightingOff()
        actor.PickableOff()

    def _remove_actor(self, actor) -> None:
        if actor is not None:
            self._overlay_renderer.RemoveActor(actor)

    def _render(self) -> None:
        window = self._plotter.renderer.GetRenderWindow()
        if window is not None:
            window.Render()

    def _within_click_tolerance(self, position: tuple[int, int]) -> bool:
        if self._press_position is None:
            return False
        delta = (position[0] - self._press_position[0], position[1] - self._press_position[1])
        return hypot(*delta) <= SURFACE_CLICK_TOLERANCE_PX

    def _is_dragging(self, position: tuple[int, int]) -> bool:
        if self._press_position is None:
            return False
        return not self._within_click_tolerance(position)

    @staticmethod
    def _same_surface(first: SurfaceHit | None, second: SurfaceHit | None) -> bool:
        if first is None or second is None:
            return first is second
        return first.target.actor is second.target.actor and first.face_ids == second.face_ids
