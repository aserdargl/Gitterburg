"""VTK viewport for sketch interaction and exact solid previews."""

from __future__ import annotations

from math import atan2, cos, hypot, pi, sin

import vtk
import numpy as np
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

from services.result import Result

from .cad_kernel import CadTopologyTessellator
from .cad_mesh_preparation import CadMeshPreparationService
from .constants import (
    GRID_COLOR, GRID_INITIAL_HALF_SIZE_MM, GRID_INITIAL_VIEWPORT_WIDTH, GRID_LINE_WIDTH,
    GRID_REFRESH_DELAY_MS,
    MODEL_COLOR, MODEL_EDGE_COLOR, MODEL_FEATURE_ANGLE_DEG, PREVIEW_COLOR,
    PREVIEW_LINE_WIDTH, SKETCH_COLOR, SKETCH_LINE_WIDTH, SKETCH_PICK_TOLERANCE,
    SKETCH_SELECTED_COLOR, SKETCH_SELECTED_LINE_WIDTH, SKETCH_Z_OFFSET_MM,
)
from .grid_layout import GridLayout, build_grid_layout
from .models import ProfileKind, SketchProfile


class CadViewport(QWidget):
    """Render the CAD scene and publish mouse positions on the XY plane."""

    point_clicked = Signal(float, float)
    pointer_moved = Signal(float, float)
    sketch_selected = Signal()
    face_selected = Signal(int)

    def __init__(self, cad_kernel: CadTopologyTessellator, mesh_preparer: CadMeshPreparationService) -> None:
        super().__init__()
        self.cad_kernel = cad_kernel
        self.mesh_preparer = mesh_preparer
        self._interaction_enabled = False
        self._grid_signature = None
        self._updating_grid = False
        self._solid_actor = None
        self._build_viewport()
        self._build_scene()
        self._bind_input()

    def set_sketch_interaction(self, enabled: bool) -> None:
        """Enable or disable publishing XY-plane mouse interaction."""
        self._interaction_enabled = enabled

    def showEvent(self, event) -> None:
        """Refresh the grid after VTK receives its final visible size."""
        super().showEvent(event)
        QTimer.singleShot(GRID_REFRESH_DELAY_MS, self._render)

    def resizeEvent(self, event) -> None:
        """Retile the visible grid after viewport geometry changes."""
        super().resizeEvent(event)
        if hasattr(self, "vtk_widget"):
            QTimer.singleShot(GRID_REFRESH_DELAY_MS, self._render)

    def enter_sketch_mode(self) -> None:
        """Align the camera normal to the XY sketch plane."""
        if self._solid_actor is not None:
            self._solid_actor.SetVisibility(False)
        camera = self.renderer.GetActiveCamera()
        camera.SetPosition(0.0, 0.0, 200.0)
        camera.SetFocalPoint(0.0, 0.0, 0.0)
        camera.SetViewUp(0.0, 1.0, 0.0)
        camera.ParallelProjectionOn()
        camera.SetParallelScale(65.0)
        self._render()

    def show_profile(self, profile: SketchProfile, preview: bool = False) -> None:
        """Show a committed or temporary sketch profile."""
        points = _profile_points(profile)
        actor = self.preview_actor if preview else self.sketch_actor
        actor.GetMapper().SetInputData(_polyline_data(points))
        actor.SetVisibility(True)
        self._render()

    def set_sketch_selected(self, selected: bool) -> None:
        """Show whether the committed sketch is selected for a feature command."""
        color = SKETCH_SELECTED_COLOR if selected else SKETCH_COLOR
        width = SKETCH_SELECTED_LINE_WIDTH if selected else SKETCH_LINE_WIDTH
        self.sketch_actor.GetProperty().SetColor(*color)
        self.sketch_actor.GetProperty().SetLineWidth(width)
        self._render()

    def clear_preview(self) -> None:
        """Hide the temporary sketch preview."""
        self.preview_actor.SetVisibility(False)
        self._render()

    def show_solid(self, shape: object) -> Result[str]:
        """Tessellate a solid, display it, and return mesh backend provenance."""
        tessellation = self.cad_kernel.tessellate_topology(shape)
        if not tessellation.is_success or tessellation.value is None:
            return Result.fail(tessellation.error or "CAD tessellation failed.")
        topology = tessellation.value
        prepared = self.mesh_preparer.prepare(topology.vertices, topology.faces)
        self._face_identifiers = topology.face_identifiers
        self._replace_solid_actor(_triangle_actor(prepared.vertices, prepared.faces))
        self._build_solid_picker()
        self.sketch_actor.SetVisibility(False)
        self.preview_actor.SetVisibility(False)
        self._set_isometric_camera()
        self.fit_view()
        return Result.ok(prepared.backend)

    def clear_solid(self) -> None:
        """Remove the current exact-body render actor."""
        if self._solid_actor is not None:
            self.renderer.RemoveActor(self._solid_actor)
            self._solid_actor = None
        self._face_identifiers = np.empty(0, dtype=np.int32)
        self._render()

    def fit_view(self) -> None:
        """Fit all visible actors in the viewport."""
        self.renderer.ResetCamera()
        self.renderer.GetActiveCamera().ParallelProjectionOff()
        self._render()

    def finalize(self) -> None:
        """Release the native VTK render-window resources."""
        self.interactor.RemoveAllObservers()
        self.vtk_widget.Finalize()

    def _build_viewport(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.vtk_widget = QVTKRenderWindowInteractor(self)
        layout.addWidget(self.vtk_widget)
        self.renderer = vtk.vtkRenderer()
        self.renderer.SetBackground(0.98, 0.985, 0.99)
        self.vtk_widget.GetRenderWindow().AddRenderer(self.renderer)
        self.interactor = self.vtk_widget.GetRenderWindow().GetInteractor()
        self.interactor.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
        self.interactor.Initialize()

    def _build_scene(self) -> None:
        self.grid_actor = _grid_actor(_initial_grid_layout())
        self.sketch_actor = _line_actor(SKETCH_COLOR, SKETCH_LINE_WIDTH)
        self.preview_actor = _line_actor(PREVIEW_COLOR, PREVIEW_LINE_WIDTH)
        self.grid_actor.PickableOff()
        self.preview_actor.PickableOff()
        self.sketch_actor.SetVisibility(False)
        self.preview_actor.SetVisibility(False)
        for actor in (self.grid_actor, self.sketch_actor, self.preview_actor):
            self.renderer.AddActor(actor)
        self._build_sketch_picker()
        self.enter_sketch_mode()

    def _bind_input(self) -> None:
        self.interactor.AddObserver("LeftButtonPressEvent", self._on_left_press, 1.0)
        self.interactor.AddObserver("MouseMoveEvent", self._on_mouse_move, 1.0)
        self.renderer.GetActiveCamera().AddObserver("ModifiedEvent", self._on_camera_changed)

    def _on_left_press(self, caller, _event) -> None:
        if self._interaction_enabled:
            point = self._xy_point(caller.GetEventPosition())
            if point is not None:
                self.point_clicked.emit(*point)
            return
        if self._pick_sketch(caller.GetEventPosition()):
            self.sketch_selected.emit()
            return
        face_identifier = self._pick_solid_face(caller.GetEventPosition())
        if face_identifier is not None:
            self.face_selected.emit(face_identifier)

    def _on_mouse_move(self, caller, _event) -> None:
        if self._interaction_enabled:
            point = self._xy_point(caller.GetEventPosition())
            if point is not None:
                self.pointer_moved.emit(*point)

    def _xy_point(self, display: tuple[int, int]) -> tuple[float, float] | None:
        near = self._world_point(display, 0.0)
        far = self._world_point(display, 1.0)
        delta_z = far[2] - near[2]
        if abs(delta_z) < 1e-12:
            return near[0], near[1]
        scale = -near[2] / delta_z
        return near[0] + scale * (far[0] - near[0]), near[1] + scale * (far[1] - near[1])

    def _world_point(self, display: tuple[int, int], depth: float) -> tuple[float, float, float]:
        self.renderer.SetDisplayPoint(float(display[0]), float(display[1]), depth)
        self.renderer.DisplayToWorld()
        x, y, z, w = self.renderer.GetWorldPoint()
        return x / w, y / w, z / w

    def _build_sketch_picker(self) -> None:
        self._sketch_picker = vtk.vtkCellPicker()
        self._sketch_picker.SetTolerance(SKETCH_PICK_TOLERANCE)
        self._sketch_picker.PickFromListOn()
        self._sketch_picker.AddPickList(self.sketch_actor)

    def _pick_sketch(self, display: tuple[int, int]) -> bool:
        self._sketch_picker.Pick(display[0], display[1], 0.0, self.renderer)
        return self._sketch_picker.GetActor() is self.sketch_actor

    def _build_solid_picker(self) -> None:
        self._solid_picker = vtk.vtkCellPicker()
        self._solid_picker.PickFromListOn()
        self._solid_picker.AddPickList(self._solid_actor)

    def _pick_solid_face(self, display: tuple[int, int]) -> int | None:
        if self._solid_actor is None or not hasattr(self, "_solid_picker"):
            return None
        self._solid_picker.Pick(display[0], display[1], 0.0, self.renderer)
        cell_identifier = self._solid_picker.GetCellId()
        if cell_identifier < 0 or cell_identifier >= len(self._face_identifiers):
            return None
        return int(self._face_identifiers[cell_identifier])

    def _on_camera_changed(self, _caller, _event) -> None:
        self._refresh_grid()

    def _refresh_grid(self) -> None:
        if self._updating_grid:
            return
        self._updating_grid = True
        try:
            self._update_grid_data()
        finally:
            self._updating_grid = False

    def _update_grid_data(self) -> None:
        bounds = self._visible_xy_bounds()
        if bounds is None:
            return
        layout = build_grid_layout(bounds, self.renderer.GetSize()[0])
        signature = (layout.x_coordinates, layout.y_coordinates)
        if signature == self._grid_signature:
            return
        self.grid_actor.GetMapper().SetInputData(_grid_data(layout))
        self._grid_signature = signature

    def _visible_xy_bounds(self) -> tuple[float, float, float, float] | None:
        width, height = self.renderer.GetSize()
        if width < 1 or height < 1:
            return None
        points = [self._xy_point(point) for point in ((0, 0), (width, 0), (0, height), (width, height))]
        visible = [point for point in points if point is not None]
        if len(visible) != 4:
            return None
        return _xy_bounds(visible)

    def _replace_solid_actor(self, actor) -> None:
        if self._solid_actor is not None:
            self.renderer.RemoveActor(self._solid_actor)
        self._solid_actor = actor
        self.renderer.AddActor(actor)

    def _set_isometric_camera(self) -> None:
        camera = self.renderer.GetActiveCamera()
        camera.SetPosition(90.0, -90.0, 75.0)
        camera.SetFocalPoint(0.0, 0.0, 0.0)
        camera.SetViewUp(0.0, 0.0, 1.0)
        camera.ParallelProjectionOff()

    def _render(self) -> None:
        self._refresh_grid()
        self.vtk_widget.GetRenderWindow().Render()


def _profile_points(profile: SketchProfile) -> list[tuple[float, float, float]]:
    if profile.kind is ProfileKind.RECTANGLE:
        return _rectangle_points(profile)
    return _circle_points(profile)


def _rectangle_points(profile: SketchProfile) -> list[tuple[float, float, float]]:
    x0, y0 = profile.first
    x1, y1 = profile.second
    z = SKETCH_Z_OFFSET_MM
    return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), (x0, y0, z)]


def _circle_points(profile: SketchProfile) -> list[tuple[float, float, float]]:
    cx, cy = profile.first
    radius = hypot(profile.second[0] - cx, profile.second[1] - cy)
    start = atan2(profile.second[1] - cy, profile.second[0] - cx)
    return [(cx + radius * cos(start + i * pi / 32), cy + radius * sin(start + i * pi / 32), SKETCH_Z_OFFSET_MM)
            for i in range(65)]


def _polyline_data(points: list[tuple[float, float, float]]):
    vtk_points = vtk.vtkPoints()
    for point in points:
        vtk_points.InsertNextPoint(*point)
    line = vtk.vtkPolyLine()
    line.GetPointIds().SetNumberOfIds(len(points))
    for index in range(len(points)):
        line.GetPointIds().SetId(index, index)
    cells = vtk.vtkCellArray()
    cells.InsertNextCell(line)
    data = vtk.vtkPolyData()
    data.SetPoints(vtk_points)
    data.SetLines(cells)
    return data


def _line_actor(color: tuple[float, float, float], width: float):
    mapper = vtk.vtkPolyDataMapper()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*color)
    actor.GetProperty().SetLineWidth(width)
    return actor


def _grid_actor(layout: GridLayout):
    actor = _line_actor(GRID_COLOR, GRID_LINE_WIDTH)
    actor.GetMapper().SetInputData(_grid_data(layout))
    return actor


def _grid_data(layout: GridLayout):
    points = vtk.vtkPoints()
    lines = vtk.vtkCellArray()
    _append_grid_lines(points, lines, layout)
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetLines(lines)
    return data


def _append_grid_lines(points, lines, layout: GridLayout) -> None:
    x_min, x_max = layout.x_coordinates[0], layout.x_coordinates[-1]
    y_min, y_max = layout.y_coordinates[0], layout.y_coordinates[-1]
    for coordinate in layout.y_coordinates:
        _append_line(points, lines, (x_min, coordinate, 0), (x_max, coordinate, 0))
    for coordinate in layout.x_coordinates:
        _append_line(points, lines, (coordinate, y_min, 0), (coordinate, y_max, 0))


def _initial_grid_layout() -> GridLayout:
    half_size = GRID_INITIAL_HALF_SIZE_MM
    bounds = (-half_size, half_size, -half_size, half_size)
    return build_grid_layout(bounds, GRID_INITIAL_VIEWPORT_WIDTH)


def _xy_bounds(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    x_values = [point[0] for point in points]
    y_values = [point[1] for point in points]
    return min(x_values), max(x_values), min(y_values), max(y_values)


def _append_line(points, lines, start, end) -> None:
    first = points.InsertNextPoint(*start)
    second = points.InsertNextPoint(*end)
    line = vtk.vtkLine()
    line.GetPointIds().SetId(0, first)
    line.GetPointIds().SetId(1, second)
    lines.InsertNextCell(line)


def _triangle_actor(vertices, faces):
    data = _triangle_data(vertices, faces)
    assembly = vtk.vtkAssembly()
    assembly.AddPart(_surface_actor(data))
    assembly.AddPart(_feature_edge_actor(data))
    return assembly


def _surface_actor(data):
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(data)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*MODEL_COLOR)
    return actor


def _feature_edge_actor(data):
    edges = _feature_edges(data)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(edges.GetOutputPort())
    mapper.ScalarVisibilityOff()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*MODEL_EDGE_COLOR)
    actor.GetProperty().SetLineWidth(1.2)
    actor.PickableOff()
    return actor


def _feature_edges(data):
    edges = vtk.vtkFeatureEdges()
    edges.SetInputData(data)
    edges.BoundaryEdgesOn()
    edges.FeatureEdgesOn()
    edges.ManifoldEdgesOff()
    edges.NonManifoldEdgesOn()
    edges.SetFeatureAngle(MODEL_FEATURE_ANGLE_DEG)
    return edges


def _triangle_data(vertices, faces):
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(np.ascontiguousarray(vertices), deep=True))
    cells = vtk.vtkCellArray()
    connectivity = _vtk_connectivity(faces)
    cells.SetCells(len(faces), numpy_to_vtkIdTypeArray(connectivity, deep=True))
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(cells)
    return data


def _vtk_connectivity(faces) -> np.ndarray:
    face_values = np.ascontiguousarray(faces, dtype=np.int64)
    connectivity = np.empty((len(face_values), 4), dtype=np.int64)
    connectivity[:, 0] = 3
    connectivity[:, 1:] = face_values
    return connectivity.ravel()
