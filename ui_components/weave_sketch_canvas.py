"""Direct editing of the construction plane in the orthographic Weave viewport."""
import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF

from core.weave_sketch import TWO_POINT, axes, outline


class SketchCanvas:
    def __init__(self, view):
        self.view = view
        self.panel = view.editor.sketch
        self.clear()
        self.writing = False

    def clear(self):
        self.start = self.index = self.hover = None

    def active(self):
        e = self.view.editor
        w = e.workbench
        return (w and w.current == "sketch" and w.properties_panel.isVisible()
                and "sketch" not in e.inactive and self.panel.group.isChecked())

    def basis(self):
        return np.eye(3)[list(axes(self.panel.data))]

    def face(self):
        a, b = self.basis()
        self.view.set_camera(np.cross(a, b), b)
        self.clear()

    def coordinates(self, pos):
        # Invert the same orthographic map used for rendering, including pan and zoom.
        projected = self.view.project(np.vstack((np.zeros(3), self.basis())))[:, :2]
        origin = projected[0]
        matrix = (projected[1:] - origin).T
        if np.linalg.cond(matrix) > 30:
            return None
        uv = np.linalg.solve(matrix, [pos.x(), pos.y()] - origin)
        return np.round(uv, 3).tolist()

    def press(self, pos):
        self.start = self.coordinates(pos)
        if self.start is None:
            self.face()
            return
        self.index = None
        self.hover = self.start
        if self.panel.data["points"]:
            pixels = self.view.project(np.array(self.panel.data["points"]) @ self.basis())[:, :2]
            distance = np.linalg.norm(pixels - [pos.x(), pos.y()], axis=1)
            if distance.min() <= 8:
                self.index = int(distance.argmin())

    def draft(self, point, moved):
        data = self.panel.data
        kind = data["kind"]
        points = list(data["points"])
        new = False
        if self.index is not None:
            if moved:
                points[self.index] = point
        else:
            if kind in TWO_POINT and len(points) == 2:
                if self.start is None:
                    return points, False
                points, new = [], True
            if moved and not points:
                points.append(self.start)
            if not points or points[-1] != point:
                points.append(point)
        if kind == "Square" and len(points) == 2:
            points[1] = outline(kind, points)[2].tolist()
        return points, new

    def release(self, pos, moved):
        point = self.coordinates(pos)
        if point is None or self.start is None:
            self.clear()
            return
        points, new = self.draft(point, moved)
        self.writing = True
        try:
            if new:
                self.panel.new(points=points)
            else:
                self.panel.data["points"] = points
                self.panel.refresh()
        finally:
            self.writing = False

    def draw(self, painter):
        panel, v = self.panel, self.view
        active = self.active()
        if not active and not len(panel.line) and not panel.other_lines:
            return
        painter.save()
        painter.setBrush(Qt.NoBrush)
        basis = self.basis()

        def project(uv):
            x, y, _ = v.project(np.array([uv]) @ basis)[0]
            return QPointF(x, y)

        def polyline(line):
            return QPolygonF([QPointF(x, y) for x, y, _ in v.project(line)])

        painter.setPen(QPen(QColor("#138579"), 2, Qt.SolidLine if active else Qt.DashLine))
        for line in panel.other_lines:
            painter.drawPolyline(polyline(line))
        points = panel.data["points"]
        line = panel.line
        if not active and not len(line):
            painter.restore()
            return
        if active:
            tr = v.editor.app.current_language == "TR"
            plane = panel.data["plane"]
            origin = project([0, 0])
            painter.setPen(QPen(QColor("#7893ac"), 1, Qt.DotLine))
            for axis in range(2):
                direction = project(np.eye(2)[axis]) - origin
                span = (abs(origin.x()) + abs(origin.y()) + v.width() + v.height()) / max(.001, direction.manhattanLength())
                painter.drawLine(origin-direction*span*2, origin+direction*span*2)
            label = plane + "   |   " + ("Sol: \u00e7iz    Sa\u011f: geri al    Alt + sol: d\u00f6nd\u00fcr" if tr
                                        else "Left: draw    Right: undo    Alt + left: orbit")
            painter.setPen(QColor("#203c56"))
            painter.drawText(12, 21, label)
            if self.hover is not None:
                cursor = project(self.hover)
                if self.start is not None or points:
                    points, new = self.draft(self.hover, self.start is not None)
                    if new:
                        painter.setPen(QPen(QColor("#138579"), 2))
                        painter.drawPolyline(polyline(line))
                    line = outline(panel.data["kind"], points) @ basis
                painter.setPen(QPen(QColor("#c54513"), 1.5))
                painter.drawEllipse(cursor, 5, 5)
                u, w = np.asarray(self.hover)*v.editor.unit_factor
                painter.drawText(12, v.height()-12, f"{plane[0]} {u:g}    {plane[1]} {w:g} {v.editor.unit}")
        if points:
            painter.setPen(QPen(QColor("#c54513"), 2, Qt.SolidLine if active else Qt.DashLine))
            painter.drawPolyline(polyline(line))
            if active:
                handles = polyline(np.asarray(points) @ basis)
                painter.setPen(QPen(QColor("#c54513"), 8, Qt.SolidLine, Qt.RoundCap))
                painter.drawPoints(handles)
                for i, point in enumerate(handles, 1):
                    painter.drawText(point + QPointF(7, -7), str(i))
        painter.restore()
