"""Orthographic editor for the indexed line network."""
from math import cos, sin

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


from .weave_overlay import Overlay
from .weave_sketch_canvas import SketchCanvas


class WeaveView(QWidget):
    orientation_changed = Signal(tuple, tuple)

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.overlay = Overlay(editor)
        self.canvas = SketchCanvas(self)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Weave 3D")
        self.drag = self.axis_drag = None
        self.mark_click = False
        self.reset()

    def reset(self):
        self.zoom = 1.
        self.offset = QPointF()
        self.set_camera((sin(.55)*cos(.38), -cos(.55)*cos(.38), -sin(.38)), (0, 0, 1))

    def camera_axes(self):
        return self.right, self.up, self.direction

    def view_orientation(self):
        return tuple(self.direction), tuple(self.up)

    def request_camera(self, direction, up):
        self.offset = QPointF()
        self.zoom = 1.
        self.set_camera(direction, up)
        return True

    def set_camera(self, direction, up):
        direction = np.asarray(direction, dtype=float)
        right = np.cross(up, direction)
        if np.linalg.norm(right) < 1e-10:
            return
        self.direction = direction / np.linalg.norm(direction)
        self.right = right / np.linalg.norm(right)
        self.up = np.cross(self.direction, self.right)
        self.orientation_changed.emit(*self.view_orientation())
        self.update()

    def orbit_by(self, dx, dy):
        yaw, pitch = -.01*dx, .01*dy
        forward = self.direction*cos(yaw) + self.right*sin(yaw)
        self.set_camera(forward*cos(pitch) + self.up*sin(pitch),
                        self.up*cos(pitch) - forward*sin(pitch))

    def fit_bounds(self):
        editor = self.editor
        if self.canvas.writing or editor.ffd.drag is not None or self.overlay.drag is not None:
            return
        pieces = [editor.nodes, *editor.woven.values(), *editor.curves.values()]
        if editor.sketch_only:
            pieces = [np.array([[-40., -40., -40.], [40., 40., 40.]])]
        pieces.extend(editor.sketch.other_lines)
        if len(editor.sketch.line):
            pieces.append(editor.sketch.line)
        if editor.ffd.group.isChecked():
            pieces.append(editor.ffd.points().reshape(-1, 3))
        if editor.workbench and editor.workbench.shaping and editor.workbench.current != "body":
            pieces.append(editor.body.mesh.vertices)
        points = np.concatenate(pieces)
        if not len(points):
            points = np.array(editor.ffd.bounds)
        if self.axis_drag is None:
            self.center = (points.min(axis=0) + points.max(axis=0))/2
            self.radius = max(1e-8, np.linalg.norm(points-self.center, axis=1).max())

    def project(self, points):
        basis = np.array([self.right, -self.up, self.direction])
        radius = self.radius
        xyz = (points-self.center) @ basis.T * (.44 * min(self.width(), self.height()) * self.zoom / radius)
        xyz[:, :2] += (self.width()/2 + self.offset.x(), self.height()/2 + self.offset.y())
        return xyz

    def paintEvent(self, event):
        model = self.editor
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#f8fafc"))
        if model.workbench.current is None:
            p.end()
            return
        p.setRenderHint(QPainter.Antialiasing)
        if model.sketch_only:
            self.projected_paths = {}
            self.canvas.draw(p)
            p.end()
            return
        if model.body.showing():
            model.body.draw_body(self, p)
            p.end()
            return
        if model.workbench.shaping:
            model.body.draw_body(self, p, tools=True)
            self.overlay.draw(p, {})
            self.draw_handles(p)
            p.end()
            return
        xyz = self.project(model.nodes)
        pts = [QPointF(x, y) for x, y, _ in xyz]
        paths = {}
        if model.edges:
            indices = list(model.edges)
            if model.woven:
                curved = [key for key in indices if key in model.woven]
                if curved:
                    samples = [model.woven[key] for key in curved]
                    ends = np.cumsum([len(curve) for curve in samples])
                    projected = self.project(np.concatenate(samples))
                    paths.update(zip(curved, np.split(projected, ends[:-1])))
            straight = [key for key in indices if key not in model.woven]
            if straight:
                paths.update(zip(straight, xyz[straight]))
        paths.update((key, self.project(curve)) for key, curve in model.curves.items())
        self.projected_paths = paths
        colors = self.overlay.colors()
        for key, curve in sorted(paths.items(), key=lambda pair: pair[1][len(pair[1])//2, 2]):
            front = curve[len(curve)//2, 2] > 0
            color = "#416e90" if front else "#b6c8d7"
            color = colors.get(key,color)
            if key in model.curves and not colors:
                color = "#008a77"
            if key == model.active_path:
                color = "#d46115"
            line = QPolygonF([QPointF(x, y) for x, y in curve[:, :2]])
            width = 3 if key == model.active_path or key in model.curves else 1.6
            if front and key in model.woven:
                p.setPen(QPen(QColor("#f8fafc"), width + 3))
                p.drawPolyline(line)
            p.setPen(QPen(QColor(color), width))
            p.drawPolyline(line)
        dot = 3 if model.shape == "Cylinder" and model.volume else 5
        for front, color in ((False, "#8299af"), (True, "#153d60")):
            p.setPen(QPen(QColor(color), dot, Qt.SolidLine, Qt.RoundCap))
            p.drawPoints(QPolygonF([pts[i] for i in range(len(pts)) if (xyz[i, 2] > 0) == front]))
        p.setPen(QPen(QColor("#d46115"), 3))
        model.links.draw(p, xyz)
        self.overlay.draw(p,colors)
        for curve in model.preview:
            p.drawPolyline(QPolygonF([QPointF(x, y) for x, y, _ in self.project(curve)]))
        p.setBrush(QColor("#d46115"))
        p.setPen(Qt.white)
        for order, index in enumerate(model.selected, 1):
            pos = pts[index]
            p.drawEllipse(pos, 11, 11)
            p.drawText(int(pos.x())-11, int(pos.y())-11, 22, 22, Qt.AlignCenter, str(order))
        self.canvas.draw(p)
        self.draw_handles(p)
        p.end()

    def draw_handles(self, p):
        model = self.editor
        if model.ffd.group.isChecked():
            model.ffd.draw(p)
        elif model.axis_panel.group.isChecked():
            model.axis_panel.draw(p)

    def mousePressEvent(self, event):
        if self.editor.workbench.current is None:
            return
        self.start = self.drag = event.position()
        self.moved = False
        if self.canvas.active() or self.editor.sketch_only:
            self.canvas.clear()
            if self.canvas.active() and event.button() == Qt.LeftButton and not event.modifiers() & Qt.AltModifier:
                self.canvas.press(event.position())
            return
        self.mark_click = (self.editor.workbench.current == "body" and event.button() == Qt.LeftButton
                           and event.modifiers() == Qt.ShiftModifier
                           and self.editor.workbench.properties_panel.isVisible())
        panel = self.editor.axis_panel
        if self.editor.body.showing():
            if event.button() == Qt.LeftButton and not self.mark_click:
                self.editor.body.press(event.position(), event.modifiers())
            return
        if event.button() == Qt.LeftButton and self.overlay.press(event.position()):
            return
        if event.button() == Qt.LeftButton and self.editor.ffd.group.isChecked():
            self.editor.ffd.press(event.position(), bool(event.modifiers() & Qt.ControlModifier))
        elif event.button() == Qt.LeftButton and panel.group.isChecked():
            self.axis_drag = panel.begin_drag(event.position())

    def leaveEvent(self, event):
        self.canvas.hover = None
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        if self.canvas.active() and (self.drag is None or self.canvas.start is not None):
            self.canvas.hover = self.canvas.coordinates(event.position())
            if self.drag is not None and (event.position()-self.start).manhattanLength() >= 4:
                self.moved = True
            self.update()
            return
        if self.drag is None:
            return
        threshold = 1 if self.editor.body.brush.node is not None else 4
        if not self.moved and (event.position() - self.start).manhattanLength() < threshold:
            return
        self.moved = True
        if self.editor.body.brush.origin is not None:
            self.editor.body.brush.move(event.position()-self.start)
            return
        if self.editor.body.drag is not None:
            self.editor.body.move(event.position()-self.start)
            return
        if self.overlay.drag:
            self.overlay.move(event.position()-self.start)
            return
        if self.editor.ffd.drag is not None:
            self.editor.ffd.translate(event.position()-self.start)
            return
        if self.axis_drag is not None:
            self.editor.axis_panel.drag(self.axis_drag, event.position()-self.start)
            return
        delta = event.position() - self.drag
        self.drag = event.position()
        if event.buttons() & Qt.LeftButton:
            self.orbit_by(delta.x(), delta.y())
        else:
            self.offset += delta
        self.update()

    def mouseReleaseEvent(self, event):
        if self.editor.workbench.current is None:
            return
        if self.drag is None:
            return
        self.drag = None
        if self.canvas.active():
            if event.button() == Qt.LeftButton:
                self.canvas.release(event.position(), self.moved)
            elif event.button() == Qt.RightButton and not self.moved:
                self.editor.sketch.undo()
            self.update()
            return
        if self.editor.sketch_only:
            return
        if self.overlay.drag:
            self.overlay.release()
            return
        if self.editor.body.showing():
            self.editor.body.release()
            if not self.moved and event.button() == Qt.LeftButton:
                if self.mark_click:
                    self.editor.body.brush.toggle_mark(event.position())
                else:
                    self.editor.body.click(event.position())
            return
        if self.editor.ffd.drag is not None:
            self.editor.ffd.release()
            return
        if self.editor.ffd.group.isChecked():
            if not self.moved and event.button() == Qt.LeftButton:
                self.editor.ffd.selection.clear()
                self.editor.ffd.sync()
                self.update()
            return
        if self.axis_drag is not None:
            self.axis_drag = None
            self.fit_bounds()
            self.update()
            return
        if self.moved or event.button() not in (Qt.LeftButton, Qt.RightButton):
            return
        if self.editor.workbench.shaping:
            return
        right_click = event.button() == Qt.RightButton
        if right_click and not self.editor.selected:
            return
        if not right_click and self.editor.links.click(event.position()):
            return
        xyz = self.project(self.editor.nodes[:len(self.editor.original)])
        distance = np.linalg.norm(xyz[:, :2] - [event.position().x(), event.position().y()], axis=1)
        if len(distance) and distance.min() <= 7:
            near = np.where(distance <= distance.min() + .5)[0]
            index = int(near[xyz[near, 2].argmax()])
            if right_click:
                self.editor.unpick(index)
            else:
                self.editor.pick(index)
        elif not right_click:
            path = self.path_at(event.position())
            if path is not None or self.editor.active_path is not None:
                self.editor.select_path(path)

    def path_at(self, position):
        """Find the nearest projected segment, preferring the front strand on ties."""
        paths = getattr(self, "projected_paths", {})
        if not paths:
            return None
        starts = np.concatenate([curve[:-1] for curve in paths.values()])
        delta = np.concatenate([curve[1:] for curve in paths.values()]) - starts
        offset = [position.x(), position.y()] - starts[:, :2]
        lengths = (delta[:, :2] ** 2).sum(axis=1)
        t = np.clip((offset * delta[:, :2]).sum(axis=1) / lengths.clip(min=1e-12), 0, 1)
        closest = starts + t[:, None] * delta
        distance = np.linalg.norm(closest[:, :2] - [position.x(), position.y()], axis=1)
        if distance.min() > 6:
            return None
        near = np.where(distance <= distance.min() + 1)[0]
        index = near[closest[near, 2].argmax()]
        ends = np.cumsum([len(curve)-1 for curve in paths.values()])
        return list(paths)[np.searchsorted(ends, index, side="right")]

    def wheelEvent(self, event):
        if self.editor.workbench.current is None:
            return
        zoom = max(.2, min(20, self.zoom * 1.15 ** (event.angleDelta().y()/120)))
        anchor = event.position() - QPointF(self.rect().center())
        self.offset = anchor + (self.offset - anchor) * (zoom / self.zoom)
        self.zoom = zoom
        self.update()

    def keyPressEvent(self, event):
        if self.editor.workbench.current is None:
            return
        if self.canvas.active():
            if event.key() == Qt.Key_Escape:
                self.drag = None
                self.canvas.clear()
                self.update()
            elif event.key() == Qt.Key_Backspace or (event.key() == Qt.Key_Z and event.modifiers() & Qt.ControlModifier):
                self.editor.sketch.undo()
            elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.editor.workbench.commit()
            else:
                super().keyPressEvent(event)
            return
        if self.editor.sketch_only:
            return super().keyPressEvent(event)
        if self.editor.body.showing():
            brush = self.editor.body.brush
            if brush.origin is not None and event.key() == Qt.Key_Escape:
                brush.release(cancel=True)
                self.drag = None
                return
            if (brush.enabled.isChecked() and self.editor.workbench.current == "body"
                    and self.editor.workbench.properties_panel.isVisible() and brush.origin is None
                    and event.key() == Qt.Key_Z and event.modifiers() & Qt.ControlModifier):
                brush.undo.click()
                return
            if event.key()==Qt.Key_Escape and self.editor.body.drag:
                field,original,_=self.editor.body.drag
                self.editor.body.release()
                self.drag=None
                field.setValue(original)
                return
            return super().keyPressEvent(event)
        if self.editor.ffd.group.isChecked():
            ffd = self.editor.ffd
            if event.key() == Qt.Key_Escape:
                if ffd.drag is not None:
                    ffd.release(cancel=True)
                    self.moved = True
                    self.drag = None
                else:
                    ffd.selection.clear()
                    ffd.sync()
                    self.update()
            elif event.key() == Qt.Key_Z and event.modifiers() & Qt.ControlModifier and ffd.drag is None:
                ffd.undo.click()
            else:
                super().keyPressEvent(event)
        elif self.editor.workbench.shaping:
            return super().keyPressEvent(event)
        elif event.key() == Qt.Key_Escape:
            self.editor.clear()
        elif event.key() == Qt.Key_Delete:
            self.editor.remove.click()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.editor.add.click()
        else:
            super().keyPressEvent(event)
