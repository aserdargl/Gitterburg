"""Topology-only entity picking with stable Qt pointer handling and owned overlays."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
from PySide6.QtCore import QEvent, QObject, Qt
from vtkmodules.vtkRenderingCore import vtkActor, vtkCellPicker, vtkPolyDataMapper

from services.surface_interaction_constants import (
    SURFACE_CLICK_TOLERANCE_PX, SURFACE_MODE_EDGE_COLOR, SURFACE_SELECTED_COLOR,
    SURFACE_SELECTED_OPACITY,
)
from services.topology_models import COORDINATE_SELECTION, LINE_SELECTION, POINT_SELECTION, SURFACE_SELECTION
from services.topology_selection import TopologyPickGeometry, selection_bounds, selection_geometry

POINT_DISPLAY_SIZE = 7
SELECTED_POINT_SIZE = 12
EDGE_DISPLAY_WIDTH = 2
SELECTED_EDGE_WIDTH = 5
PICK_TOLERANCE = 0.006


class TopologyPicker(QObject):
    """Pick only the independent source actor; leave the main selection system intact."""

    def __init__(self, app, viewport, on_picked):
        super().__init__(app)
        self.app, self.viewport, self._on_picked = app, viewport, on_picked
        self.source = None
        self.geometry = None
        self.region = None
        self.active = False
        self._press = None
        self._widget = None
        self._candidates = None
        self._highlight = None
        self._offset_mode = None
        self._picker = vtkCellPicker()
        self._picker.SetTolerance(PICK_TOLERANCE)
        self._picker.PickFromListOn()

    def set_source(self, source):
        """Discard every source-bound identifier after replacing the source model."""
        self.stop()
        self.source = source
        self.geometry = TopologyPickGeometry(source)
        self.region = None

    def start(self, region):
        """Show selectable entities and attach one event filter to the live viewport."""
        self.stop()
        self.region = region
        if self.source is None or region.selection == COORDINATE_SELECTION:
            return
        self.active = True
        self._widget = self.app.preview_vtk_widget
        self._widget.installEventFilter(self)
        self.refresh()
        self.app.plotter.render()

    def stop(self):
        """Release pointer handling and all temporary visual actors."""
        if self._widget is not None:
            self._widget.removeEventFilter(self)
        self.active, self._widget, self._press = False, None, None
        self._clear_visuals()

    def set_region(self, region):
        """Highlight a saved or in-progress assignment without changing its geometry."""
        self.region = region
        self.refresh()
        if self.app.plotter is not None:
            self.app.plotter.render()

    def refresh(self):
        """Rebind overlays after the base source actor is rebuilt."""
        self._clear_visuals()
        if self.source is None or self.viewport.mesh is not self.source or self.viewport._saved_props is None:
            return
        self._offset_mode = vtkPolyDataMapper.GetResolveCoincidentTopology()
        if self.active and self.region.selection in (POINT_SELECTION, LINE_SELECTION):
            mesh = self.source if self.region.selection == POINT_SELECTION else self.geometry.edge_geometry
            self._candidates = self._actor(mesh, SURFACE_MODE_EDGE_COLOR)
            prop = self._candidates.GetProperty()
            if self.region.selection == POINT_SELECTION:
                prop.SetRepresentationToPoints()
                prop.SetPointSize(POINT_DISPLAY_SIZE)
            else:
                prop.SetLineWidth(EDGE_DISPLAY_WIDTH)
            self.app.plotter.renderer.AddActor(self._candidates)
        if self.region is not None and self.region.selection != COORDINATE_SELECTION:
            selected = selection_geometry(self.source, self.region)
            if selected.is_success:
                self._highlight = self._actor(selected.value, SURFACE_SELECTED_COLOR)
                self._highlight.PickableOff()
                prop = self._highlight.GetProperty()
                prop.SetPointSize(SELECTED_POINT_SIZE)
                prop.SetLineWidth(SELECTED_EDGE_WIDTH)
                if self.region.selection == SURFACE_SELECTION:
                    prop.SetOpacity(SURFACE_SELECTED_OPACITY)
                    prop.EdgeVisibilityOff()
                self.app.plotter.renderer.AddActor(self._highlight)

    def eventFilter(self, watched, event):
        """Distinguish clicks from camera drags without consuming navigation events."""
        if not self.active or watched is not self._widget:
            return False
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position()
        elif event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if self._press is not None and (event.position() - self._press).manhattanLength() <= SURFACE_CLICK_TOLERANCE_PX:
                x, y = event.position().x(), event.position().y()
                width, height = self.app.preview_interactor.GetRenderWindow().GetSize()
                self.pick_at(x * width / max(1, watched.width()),
                             height - 1 - y * height / max(1, watched.height()))
            self._press = None
        return False

    def pick_at(self, x, y):
        """Resolve a real VTK display-position hit and toggle the selected entity."""
        if not self.active or self.viewport.actor is None:
            return False
        target = self._candidates if self.region.selection == LINE_SELECTION else self.viewport.actor.actor
        self._picker.InitializePickList()
        self._picker.AddPickList(target)
        self._picker.Pick(float(x), float(y), 0, self.app.plotter.renderer)
        cell = int(self._picker.GetCellId())
        if cell < 0:
            return False
        hit = np.asarray(self._picker.GetPickPosition())
        if self.region.selection == POINT_SELECTION:
            point = self.geometry.point(cell, hit)
            selected = set(self.region.point_ids)
            selected.symmetric_difference_update((point,))
            self.region = replace(self.region, point_ids=tuple(sorted(selected)))
        elif self.region.selection == LINE_SELECTION:
            if self._edge_is_occluded(x, y, hit):
                return False
            self.region = replace(self.region, edges=self._toggle(self.region.edges, self.geometry.edge(cell)))
        else:
            self.region = replace(self.region, face_ids=self._toggle(self.region.face_ids, self.geometry.surface(cell)))
        geometry = selection_geometry(self.source, self.region)
        if geometry.is_success:
            self.region = replace(self.region, bounds=selection_bounds(self.source, geometry.value))
        self.refresh()
        self.app.plotter.render()
        self._on_picked(self.region)
        return True

    def _edge_is_occluded(self, x, y, edge_hit):
        self._picker.InitializePickList()
        self._picker.AddPickList(self.viewport.actor.actor)
        self._picker.Pick(float(x), float(y), 0, self.app.plotter.renderer)
        if self._picker.GetCellId() < 0:
            return False
        camera = np.asarray(self.app.plotter.renderer.GetActiveCamera().GetPosition())
        surface_hit = np.asarray(self._picker.GetPickPosition())
        tolerance = max(float(self.source.length) * 0.01, 1e-9)
        return np.linalg.norm(edge_hit - camera) > np.linalg.norm(surface_hit - camera) + tolerance

    @staticmethod
    def _toggle(previous, selected):
        previous, selected = set(previous), set(selected)
        return tuple(sorted(previous - selected if selected.issubset(previous) else previous | selected))

    @staticmethod
    def _actor(mesh, color):
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(mesh)
        mapper.ScalarVisibilityOff()
        mapper.SetResolveCoincidentTopologyToPolygonOffset()
        mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(-1, -2)
        mapper.SetRelativeCoincidentTopologyLineOffsetParameters(-1, -2)
        mapper.SetRelativeCoincidentTopologyPointOffsetParameter(-2)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*color)
        actor.GetProperty().LightingOff()
        return actor

    def _clear_visuals(self):
        if self.app.plotter is None:
            return
        for actor in (self._candidates, self._highlight):
            if actor is not None:
                self.app.plotter.renderer.RemoveActor(actor)
        self._candidates = self._highlight = None
        if self._offset_mode is not None:
            vtkPolyDataMapper.SetResolveCoincidentTopology(self._offset_mode)
            self._offset_mode = None
