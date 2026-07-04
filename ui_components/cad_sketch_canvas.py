from __future__ import annotations

from math import cos, hypot, pi, sin
from typing import Callable

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget

from services.sketch_mesh_constants import SKETCH_CIRCLE_SEGMENTS
from services.sketch_profile import SketchProfile
from ui_components.cad_sketch_constants import (
    SKETCH_CANVAS_MIN_HEIGHT,
    SKETCH_CANVAS_MIN_WIDTH,
    SKETCH_CANVAS_PIXELS_PER_MM,
    SKETCH_GRID_STEP_MM,
    SKETCH_POINT_RADIUS_PX,
    SKETCH_TOOL_CIRCLE,
    SKETCH_TOOL_POLYGON,
    SKETCH_TOOL_RECTANGLE,
)


class CadSketchCanvas(QWidget):
    """Interactive 2D sketch canvas that emits closed profiles."""

    def __init__(self, on_profile_changed: Callable[[SketchProfile | None], None]):
        super().__init__()
        self._tool = SKETCH_TOOL_RECTANGLE
        self._start: QPointF | None = None
        self._preview: QPointF | None = None
        self._polygon_points: list[tuple[float, float]] = []
        self._profile: SketchProfile | None = None
        self._on_profile_changed = on_profile_changed
        self.setMinimumSize(SKETCH_CANVAS_MIN_WIDTH, SKETCH_CANVAS_MIN_HEIGHT)
        self.setMouseTracking(True)

    def set_tool(self, tool: str) -> None:
        """Select the active drawing tool."""
        self._tool = tool
        self._start = None
        self._preview = None

    def clear(self) -> None:
        """Remove the current sketch profile and polygon draft."""
        self._polygon_points.clear()
        self._set_profile(None)

    def finish_polygon(self) -> None:
        """Close the current polygon draft if enough points exist."""
        if len(self._polygon_points) >= 3:
            self._set_profile(SketchProfile("Polygon Sketch", tuple(self._polygon_points)))
        self._polygon_points.clear()
        self.update()

    def current_profile(self) -> SketchProfile | None:
        """Return the latest closed profile."""
        return self._profile

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._handle_left_press(event.position())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._preview = event.position()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._tool == SKETCH_TOOL_POLYGON:
            return
        self._set_profile(self._profile_from_drag(event.position()))

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._tool == SKETCH_TOOL_POLYGON:
            self.finish_polygon()

    def paintEvent(self, event) -> None:  # noqa: ANN001, ARG002
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._draw_grid(painter)
        self._draw_profile(painter)
        self._draw_polygon_draft(painter)

    def _handle_left_press(self, position: QPointF) -> None:
        if self._tool == SKETCH_TOOL_POLYGON:
            self._polygon_points.append(self._to_model(position))
            self.update()
            return
        self._start = position

    def _profile_from_drag(self, position: QPointF) -> SketchProfile | None:
        if self._start is None:
            return None
        return self._circle_profile(position) if self._tool == SKETCH_TOOL_CIRCLE else self._rect_profile(position)

    def _rect_profile(self, position: QPointF) -> SketchProfile:
        x1, y1 = self._to_model(self._start)
        x2, y2 = self._to_model(position)
        return SketchProfile("Rectangle Sketch", ((x1, y1), (x2, y1), (x2, y2), (x1, y2)))

    def _circle_profile(self, position: QPointF) -> SketchProfile:
        cx, cy = self._to_model(self._start)
        px, py = self._to_model(position)
        radius = hypot(px - cx, py - cy)
        points = tuple(_circle_point(cx, cy, radius, index) for index in range(SKETCH_CIRCLE_SEGMENTS))
        return SketchProfile("Circle Sketch", points)

    def _set_profile(self, profile: SketchProfile | None) -> None:
        self._profile = profile
        self._on_profile_changed(profile)
        self.update()

    def _to_model(self, point: QPointF) -> tuple[float, float]:
        x = (point.x() - self.width() / 2.0) / SKETCH_CANVAS_PIXELS_PER_MM
        y = (self.height() / 2.0 - point.y()) / SKETCH_CANVAS_PIXELS_PER_MM
        return (float(x), float(y))

    def _to_screen(self, point: tuple[float, float]) -> QPointF:
        x = self.width() / 2.0 + point[0] * SKETCH_CANVAS_PIXELS_PER_MM
        y = self.height() / 2.0 - point[1] * SKETCH_CANVAS_PIXELS_PER_MM
        return QPointF(x, y)

    def _draw_grid(self, painter: QPainter) -> None:
        painter.fillRect(self.rect(), QColor("#FCFBF5"))
        painter.setPen(QPen(QColor("#E1D7B8"), 1))
        self._draw_grid_lines(painter)

    def _draw_grid_lines(self, painter: QPainter) -> None:
        step = SKETCH_GRID_STEP_MM * SKETCH_CANVAS_PIXELS_PER_MM
        for x in _grid_positions(self.width(), step):
            painter.drawLine(int(x), 0, int(x), self.height())
        for y in _grid_positions(self.height(), step):
            painter.drawLine(0, int(y), self.width(), int(y))

    def _draw_profile(self, painter: QPainter) -> None:
        if self._profile is None:
            return
        painter.setPen(QPen(QColor("#2A4D78"), 2))
        self._draw_closed_points(painter, self._profile.points)

    def _draw_polygon_draft(self, painter: QPainter) -> None:
        if not self._polygon_points:
            return
        painter.setPen(QPen(QColor("#47622C"), 2))
        self._draw_open_points(painter, self._polygon_points)

    def _draw_closed_points(self, painter: QPainter, points: tuple[tuple[float, float], ...]) -> None:
        screen = [self._to_screen(point) for point in points]
        for index, point in enumerate(screen):
            painter.drawLine(point, screen[(index + 1) % len(screen)])

    def _draw_open_points(self, painter: QPainter, points: list[tuple[float, float]]) -> None:
        screen = [self._to_screen(point) for point in points]
        for index, point in enumerate(screen):
            painter.drawEllipse(point, SKETCH_POINT_RADIUS_PX, SKETCH_POINT_RADIUS_PX)
            if index:
                painter.drawLine(screen[index - 1], point)


def _circle_point(cx: float, cy: float, radius: float, index: int) -> tuple[float, float]:
    angle = 2.0 * pi * index / SKETCH_CIRCLE_SEGMENTS
    return (cx + radius * cos(angle), cy + radius * sin(angle))


def _grid_positions(size: int, step: float) -> list[float]:
    center = size / 2.0
    count = int(center // step) + 1
    return [center + index * step for index in range(-count, count + 1)]

