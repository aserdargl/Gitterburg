"""Orthographic sketch pad and lightweight solid preview."""

from math import cos, sin, hypot

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from constants import C_BG_PANEL, C_BORDER, C_BTN_BLUE, C_BTN_GREEN, C_TEXT_BLUE, MODEL_COLOR


class SketchPad(QWidget):
    picked = Signal(float, float)
    undo = Signal()

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Sketch")
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.scale = 5.
        self.center = QPointF()
        self.drag = self.hover = None
        self.grid = 1.
        self.snap_mode = "Auto"
        self.snap_label = ""
        self.targets = []
        self.axes = "XY"
        self.points = []
        self.reference = []
        self.curve = []
        self.section = []
        self.numbered = False
        self.kind = "Rectangle"

    def fit(self):
        self.center = QPointF()
        span = max((max(abs(x), abs(y)) for x, y in self.points), default=40)
        if self.kind == "Circle" and len(self.points) == 2:
            (x, y), (a, b) = self.points
            span = max(abs(x), abs(y)) + hypot(a-x, b-y)
        extent = max((max(abs(x), abs(y)) for line in self.reference+[self.curve, self.section]
                      for x, y in line), default=0)
        self.scale = min(self.width(), self.height()) / (2.5*max(span, extent, .01))
        self.update()

    def origin(self):
        return QPointF(self.width()/2, self.height()/2) + self.center

    def coordinates(self, pos):
        delta = (pos-self.origin()) / self.scale
        raw = (delta.x(), -delta.y())
        x, y = raw
        self.snap_label = ""
        if self.snap_mode in ("Auto", "Grid"):
            x, y = (round(round(v/self.grid)*self.grid, 3) for v in raw)
            self.snap_label = "Grid"
        if self.snap_mode in ("Auto", "Geometry"):
            tol = 8/self.scale
            def distance(item):
                return hypot(item[0]-raw[0], item[1]-raw[1])
            best = min(self.targets, key=distance, default=None)
            if best and distance(best) <= tol:
                x, y, self.snap_label = best
            elif abs(raw[0]) <= tol or abs(raw[1]) <= tol:
                if abs(raw[0]) < abs(raw[1]):
                    x = 0
                else:
                    y = 0
                self.snap_label = "Axis"
        if self.kind == "Path" and not self.points:
            x = 0
        return round(x, 9), round(y, 9)

    def update_targets(self, centers=()):
        self.targets = [(0, 0, "Origin")]
        self.targets.extend((x, y, "Center") for x, y in centers)
        self.targets.extend((x, y, "Point") for x, y in self.points)
        lines = list(self.reference)
        if self.section:
            lines.extend([[a, b] for a, b in zip(self.section, self.section[1:])]
                         if len(self.section) <= 5 else [self.section])
        if self.kind in ("Polygon", "Path"):
            lines.extend([[a, b] for a, b in zip(self.points, self.points[1:])])
        for line in lines:
            if len(line) < 2:
                continue
            self.targets.extend((*p, "Endpoint") for p in (line[0], line[-1]))
            if len(line) == 2:
                (a, b), (c, d) = line
                self.targets.append(((a+c)/2, (b+d)/2, "Midpoint"))
        self.hover = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.picked.emit(*self.coordinates(event.position()))
        elif event.button() == Qt.RightButton:
            self.undo.emit()
        else:
            self.drag = event.position()

    def mouseReleaseEvent(self, event):
        self.drag = None

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.center += event.position()-self.drag
            self.drag = event.position()
        self.hover = self.coordinates(event.position())
        self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def wheelEvent(self, event):
        before = self.scale
        self.scale = max(.001, min(10000, before * 1.2**(event.angleDelta().y()/120)))
        self.center += (event.position()-self.origin())*(1-self.scale/before)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(C_BG_PANEL))
        o = self.origin()
        w, h = self.width(), self.height()
        step = self.grid*self.scale
        while step < 20:
            step *= 5
        painter.setPen(QColor(C_BORDER))
        for i in range(int(w/step)+1):
            x = round(o.x()%step+i*step)
            painter.drawLine(x, 0, x, h)
        for i in range(int(h/step)+1):
            y = round(o.y()%step+i*step)
            painter.drawLine(0, y, w, y)
        painter.setPen(QColor(C_TEXT_BLUE))
        painter.drawLine(0, round(o.y()), w, round(o.y()))
        painter.drawLine(round(o.x()), 0, round(o.x()), h)
        painter.drawText(w-24, round(o.y())-6, self.axes[0])
        painter.drawText(round(o.x())+6, 20, self.axes[1])
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(MODEL_COLOR), 1.5, Qt.DashLine))
        for line in self.reference + [self.section]:
            painter.drawPolyline(QPolygonF([o+QPointF(x, -y)*self.scale for x, y in line]))
        pts = [o+QPointF(x, -y)*self.scale for x, y in self.points]
        if self.kind in ("Path", "Spline path"):
            pts.insert(0, o)
        painter.setPen(QPen(QColor(C_BTN_BLUE), 2))
        fill = QColor(C_BTN_BLUE)
        fill.setAlpha(32)
        painter.setBrush(fill)
        if self.kind == "Path":
            painter.drawPolyline(QPolygonF(pts))
        elif self.kind in ("Open spline", "Spline path"):
            line = [o+QPointF(x, -y)*self.scale for x, y in self.curve]
            painter.drawPolyline(QPolygonF(line or pts))
        elif self.kind == "Spline":
            if self.curve:
                painter.drawPolygon(QPolygonF([o+QPointF(x, -y)*self.scale for x, y in self.curve]))
            else:
                painter.drawPolyline(QPolygonF(pts))
        elif self.kind == "Polygon":
            painter.drawPolygon(QPolygonF(pts))
        elif len(pts) == 2:
            a, b = pts
            if self.kind == "Circle":
                r = hypot(b.x()-a.x(), b.y()-a.y())
                painter.drawEllipse(a, r, r)
                label = f"R {r/self.scale:g} mm"
            else:
                painter.drawPolygon(QPolygonF([a, QPointF(b.x(), a.y()), b, QPointF(a.x(), b.y())]))
                label = f"{abs(a.x()-b.x())/self.scale:g} x {abs(a.y()-b.y())/self.scale:g} mm"
            painter.drawText((a+b)/2+QPointF(5, -8), label)
        painter.setBrush(QColor(C_BG_PANEL))
        for i, p in enumerate(pts):
            painter.drawEllipse(p, 4, 4)
            if self.numbered:
                painter.drawText(p+QPointF(6, -6), str(i+1))
        if self.hover:
            x, y = self.hover
            painter.drawText(10, h-10, f"{self.axes[0]} {x:g}    {self.axes[1]} {y:g} mm    {self.snap_label}")
            p = o + QPointF(x, -y)*self.scale
            if self.snap_label not in ("", "Grid"):
                painter.setPen(QPen(QColor(C_BTN_GREEN), 2))
                painter.drawRect(round(p.x())-6, round(p.y())-6, 12, 12)
            painter.drawEllipse(p, 3, 3)
            if pts and (self.kind in ("Polygon", "Spline", "Open spline", "Path", "Spline path") or len(pts) == 1):
                painter.setPen(QPen(QColor(C_BTN_BLUE), 1, Qt.DashLine))
                painter.drawLine(pts[-1], p)
        painter.end()


class SolidView(QWidget):
    edge_picked = Signal(int)

    def __init__(self):
        super().__init__()
        self.setAccessibleName("3D")
        self.vertices = None
        self.edge_lines = {}
        self.screen_edges = {}
        self.selected = set()
        self.yaw, self.pitch, self.zoom = .6, .5, 1.

    def display(self, shape):
        from services.brep_tessellation import tessellate_shape
        vertices, self.faces = tessellate_shape(shape, .05, .25)
        self.center = (vertices.max(0)+vertices.min(0))/2
        self.vertices = vertices - self.center
        self.edge_lines.clear()
        self.screen_edges.clear()
        self.zoom = 1.
        self.update()

    def pick_edges(self, shape, selected):
        from services.cad_detail import sharp_edges, sample_edge
        self.display(shape)
        self.selected = selected
        self.edge_lines = {k: np.asarray(sample_edge(e))-self.center for k, e in sharp_edges(shape)}
        self.update()

    def mousePressEvent(self, event):
        self.start = self.press = event.position()

    def mouseReleaseEvent(self, event):
        if (event.position()-self.press).manhattanLength() > 4 or event.button() != Qt.LeftButton:
            return
        point = np.array([event.position().x(), event.position().y()])
        nearest = (8., None)
        for k, line in self.screen_edges.items():
            delta = np.diff(line, axis=0)
            rel = point-line[:-1]
            t = (rel*delta).sum(1)/np.maximum((delta*delta).sum(1), 1e-12)
            distance = np.linalg.norm(rel-delta*t.clip(0, 1)[:, None], axis=1).min()
            if distance < nearest[0]:
                nearest = distance, k
        if nearest[1] is not None:
            self.edge_picked.emit(nearest[1])

    def mouseMoveEvent(self, event):
        delta = event.position()-self.start
        self.start = event.position()
        self.yaw += delta.x()*.01
        self.pitch += delta.y()*.01
        self.update()

    def wheelEvent(self, event):
        self.zoom = max(.1, min(10, self.zoom*1.2**(event.angleDelta().y()/120)))
        self.update()

    def paintEvent(self, event):
        if self.vertices is None:
            return
        c, s, a, b = cos(self.yaw), sin(self.yaw), cos(self.pitch), sin(self.pitch)
        rotation = np.array([[c, s, 0], [-s*b, c*b, a], [s*a, -c*a, b]]).T
        coords = self.vertices @ rotation
        w, h = self.width(), self.height()
        scale = .43*self.zoom*min(w, h)/np.linalg.norm(self.vertices, axis=1).max()
        tris = coords[self.faces]
        normals = np.cross(tris[:, 1]-tris[:, 0], tris[:, 2]-tris[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
        light = normals @ [-.35, .55, .75]
        pixels = tris[:, :, :2]*[scale, -scale] + [w/2, h/2]
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(C_BG_PANEL))
        painter.setRenderHint(QPainter.Antialiasing)
        for i in np.argsort(tris[:, :, 2].mean(1)):
            if normals[i, 2] <= 0:
                continue
            color = QColor(MODEL_COLOR).darker(int(128-42*light[i]))
            painter.setPen(QPen(color, 1))
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([QPointF(*p) for p in pixels[i]]))
        painter.setBrush(Qt.NoBrush)
        for k in sorted(self.edge_lines, key=lambda key: key in self.selected):
            line = self.edge_lines[k] @ rotation[:, :2]*[scale, -scale]+[w/2, h/2]
            self.screen_edges[k] = line
            chosen = k in self.selected
            painter.setPen(QPen(QColor(C_BTN_BLUE if chosen else C_TEXT_BLUE), 4 if chosen else 1))
            painter.drawPolyline(QPolygonF([QPointF(*p) for p in line]))
        painter.end()
