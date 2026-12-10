"""Interactive orthographic view of the deposited toolpaths through one layer."""

from __future__ import annotations

import logging
from math import cos, hypot, radians, sin

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import QWidget

from constants import C_BORDER, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED, C_TEXT_BLUE
from services.fdm_toolpath_preview import INFILL, OTHER, SUPPORT, WALLS, ToolpathPreview
from ui_components.plate_webgl_scheme import paint_plate_placeholder, plate_scheme_registered

PATH_COLORS = {WALLS: C_BTN_BLUE, INFILL: C_BTN_GREEN, SUPPORT: C_BTN_RED, OTHER: C_TEXT_BLUE}
_VIEW_MARGIN = 30


class ToolpathStackProjection:
    """Project horizontal layers with a shared XY transform and a Z offset."""

    def __init__(self, width, height, bounds, height_range, azimuth, elevation, zoom):
        azimuth, elevation = radians(azimuth), radians(elevation)
        self.ux, self.uy = cos(azimuth), -sin(azimuth)
        self.vx, self.vy, self.vz = sin(azimuth) * sin(elevation), cos(azimuth) * sin(elevation), cos(elevation)
        x0, y0, x1, y1 = bounds
        u_values = [self.ux * x + self.uy * y for x in (x0, x1) for y in (y0, y1)]
        v_values = [self.vx * x + self.vy * y + self.vz * z
                    for x in (x0, x1) for y in (y0, y1) for z in height_range]
        u0, u1, v0, v1 = min(u_values), max(u_values), min(v_values), max(v_values)
        scale = min((width - 2 * _VIEW_MARGIN) / max(u1 - u0, 1.0),
                    (height - 2 * _VIEW_MARGIN) / max(v1 - v0, 1.0))
        self.scale = scale * zoom
        self.offset_x = (width - self.scale * (u0 + u1)) / 2
        self.offset_y = (height + self.scale * (v0 + v1)) / 2

    def transform(self, z: float) -> QTransform:
        scale = self.scale
        return QTransform(scale * self.ux, -scale * self.vx, scale * self.uy, -scale * self.vy,
                          self.offset_x, self.offset_y - scale * self.vz * z)


class ToolpathCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.data = None
        self.visible_layer = 0
        self._web = None
        self._web_checked = False
        self._web_timer = QTimer(self)
        self._web_timer.setSingleShot(True)
        self._web_timer.timeout.connect(self._sync_web_paths)

    def update(self, *args):
        self._web_timer.start(0)
        super().update(*args)

    def showEvent(self, event):
        super().showEvent(event)
        self._web_timer.start(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._web is not None:
            self._web.view.setGeometry(self.rect())
        self._web_timer.start(0)

    def paintEvent(self, _event):
        paint_plate_placeholder(self, self._web, self.data is not None)

    def _sync_web_paths(self):
        camera = self._web_camera() if self.isVisible() and self.data is not None else None
        if camera is None:
            if self._web is not None:
                self._web.set_enabled(False)
            return False
        if not self._web_checked:
            self._web_checked = True
            try:
                if plate_scheme_registered():
                    from ui_components.plate_webgl_view import PlateWebView

                    self._web = PlateWebView(self)
            except (ImportError, OSError, RuntimeError):
                logging.getLogger(__name__).exception("Could not initialize WebGL toolpaths")
        return self._web is not None and self._web.sync_toolpaths(self.data, PATH_COLORS, camera)


class ToolpathStackCanvas(ToolpathCanvas):
    """Show cumulative toolpaths with the current layer highlighted."""

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Cumulative print paths, 3D view")
        self.setToolTip("Drag to orbit, scroll to zoom, or double-click to reset the view.")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.height_range = (0.0, 0.0)
        self.drag_point = None
        self._reset_camera()

    def set_output(self, data: ToolpathPreview | None) -> None:
        self.data = data
        self.visible_layer = 0
        if data is not None:
            heights = [layer.height for layer in data.layers]
            self.height_range = (min(0.0, min(heights)), max(0.0, max(heights)))
        self._reset_camera()

    def set_layer(self, index: int) -> None:
        if index != self.visible_layer:
            self.visible_layer = index
            self.update()

    def _reset_camera(self) -> None:
        self.azimuth, self.elevation, self.zoom = -35.0, 32.0, 1.0
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_point = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self.drag_point is not None:
            delta = event.position() - self.drag_point
            self.drag_point = event.position()
            self.azimuth = (self.azimuth + delta.x() * 0.5) % 360
            self.elevation = min(85.0, max(5.0, self.elevation + delta.y() * 0.5))
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_point = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._reset_camera()
            event.accept()

    def wheelEvent(self, event) -> None:
        self.zoom = min(8.0, max(0.3, self.zoom * 1.15 ** (event.angleDelta().y() / 120)))
        self.update()
        event.accept()

    def _projection(self):
        return ToolpathStackProjection(self.width(), self.height(), self.data.bounds,
                                       self.height_range, self.azimuth, self.elevation, self.zoom)

    def _web_camera(self):
        if min(self.width(), self.height()) <= 2 * _VIEW_MARGIN:
            return None
        p = self._projection()
        right = (p.ux, p.uy, 0.0)
        up = (p.vx, p.vy, p.vz)
        toward = (p.uy * p.vz, -p.ux * p.vz, p.ux * p.vy - p.uy * p.vx)
        u = (self.width() / 2 - p.offset_x) / p.scale
        v = (p.offset_y - self.height() / 2) / p.scale
        x0, y0, x1, y1 = self.data.bounds
        z0, z1 = self.height_range
        center = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        w = sum(value * axis for value, axis in zip(center, toward))
        return {"focus": [u * a + v * b + w * c for a, b, c in zip(right, up, toward)],
                "toward": toward, "up": up, "scale": p.scale,
                "distance": 2 * hypot(x1 - x0, y1 - y0, z1 - z0) + 1,
                "toolpaths": {"layer": self.visible_layer, "cumulative": True,
                              "reference": [x0, y0, x1, y1, z0, z1, C_BORDER, C_TEXT_BLUE]}}
