"""Interactive camera orientation cube for the preview toolbar."""

from itertools import product
from weakref import ref

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QQuaternion, QVector3D
from PySide6.QtWidgets import QMenu, QWidget

from constants import C_BG_SOFT, C_BORDER, C_BTN_BLUE, C_TEXT_BLUE

from .camera_view_orientation import DEFAULT_CAMERA_UP, ISO_CAMERA_DIRECTION
from .render_camera_constants import CAMERA_AXIS_DIRECTIONS


_BAND_EDGES = (-0.5, -0.32, 0.32, 0.5)
_DRAG_THRESHOLD = 6
_DRAG_DEGREES_PER_PIXEL = 0.7


class ViewCube(QWidget):
    """Project the signed faces and their edge and corner targets in Qt."""

    orientation_selected = Signal(tuple)
    orbit_requested = Signal(tuple, tuple)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(79, 79)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("View cube")
        self.setToolTip("Click a face, edge or corner to align the view. Drag to orbit. Press Enter for axis views.")
        self._hover = None
        self._press = None
        self._dragging = False
        self._targets = []
        self._set_orientation(QVector3D(*ISO_CAMERA_DIRECTION), QVector3D(*DEFAULT_CAMERA_UP))

    def bind_camera(self, camera, *, active=None) -> None:
        # VTK owns the callback. Keep it from retaining the Qt window.
        cube_ref = ref(self)

        def update_orientation(source, _event):
            cube = cube_ref()
            if cube is not None and (active is None or active()):
                cube.sync_camera(source)

        observer = camera.AddObserver("ModifiedEvent", update_orientation)
        self.destroyed.connect(lambda: camera.RemoveObserver(observer))

    def sync_camera(self, camera):
        self._set_orientation(-QVector3D(*camera.GetDirectionOfProjection()), QVector3D(*camera.GetViewUp()))

    def set_camera_vectors(self, direction, up):
        self._set_orientation(QVector3D(*direction), QVector3D(*up))

    def _set_orientation(self, direction, up):
        direction = direction.normalized()
        right = QVector3D.crossProduct(up, direction).normalized()
        if right.isNull() or direction.isNull():
            return
        vertical = QVector3D.crossProduct(direction, right)
        if (direction, right, vertical) == getattr(self, "_frame", None):
            return
        self._frame = direction, right, vertical
        self._rebuild_targets()
        self.update()

    def _rebuild_targets(self):
        direction, right, vertical = self._frame
        center = self.width() / 2
        scale = self.width() * 0.53

        def project(coords):
            point = QVector3D(*coords)
            return QPointF(center + scale * QVector3D.dotProduct(point, right),
                           center - scale * QVector3D.dotProduct(point, vertical))

        self._targets = []
        for axis, component in enumerate(direction.toTuple()):
            if abs(component) < 1e-5:
                continue
            side = 1 if component > 0 else -1
            horizontal_axis, vertical_axis = (index for index in range(3) if index != axis)
            for column, row in product(range(3), repeat=2):
                target = [0, 0, 0]
                target[axis] = side
                target[horizontal_axis] = column - 1
                target[vertical_axis] = row - 1
                vertices = []
                for x, y in ((column, row), (column + 1, row), (column + 1, row + 1), (column, row + 1)):
                    coords = [0.0, 0.0, 0.0]
                    coords[axis] = side * 0.5
                    coords[horizontal_axis] = _BAND_EDGES[x]
                    coords[vertical_axis] = _BAND_EDGES[y]
                    vertices.append(project(coords))
                self._targets.append((tuple(target), QPolygonF(vertices)))

    def _target_at(self, point):
        return next((target for target, polygon in self._targets
                     if polygon.containsPoint(point, Qt.FillRule.OddEvenFill)), None)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = QColor(C_TEXT_BLUE)
        pen = QPen(edge, 0.8)
        face_color = QColor(C_BG_SOFT)
        band_color = QColor(C_BORDER)
        for target, polygon in self._targets:
            fill = face_color if target in CAMERA_AXIS_DIRECTIONS else band_color
            if target == self._hover:
                fill = QColor(C_BTN_BLUE).lighter(155)
            painter.setPen(pen)
            painter.setBrush(fill)
            painter.drawPolygon(polygon)
        font = painter.font()
        font.setBold(True)
        font.setPixelSize(11)
        painter.setFont(font)
        for target, polygon in self._targets:
            if target not in CAMERA_AXIS_DIRECTIONS:
                continue
            bounds = polygon.boundingRect()
            if min(bounds.width(), bounds.height()) < 12:
                continue
            label = CAMERA_AXIS_DIRECTIONS[target]
            if label.endswith("'"):
                label = "\u2212" + label[0]
            center = bounds.center()
            painter.drawText(QRectF(center.x() - 14, center.y() - 8, 28, 16),
                             Qt.AlignmentFlag.AlignCenter, label)
        if self.hasFocus():
            painter.setPen(QPen(QColor(C_BTN_BLUE), 1, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 4, 4)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            target = self._target_at(event.position())
            if target is not None:
                self._press = event.position(), target, self._frame
                self._dragging = False
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is not None:
            start, _target, (direction, right, up) = self._press
            delta = event.position() - start
            if self._dragging or delta.manhattanLength() > _DRAG_THRESHOLD:
                self._dragging = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                turn = (QQuaternion.fromAxisAndAngle(up, -delta.x() * _DRAG_DEGREES_PER_PIXEL)
                        * QQuaternion.fromAxisAndAngle(right, -delta.y() * _DRAG_DEGREES_PER_PIXEL))
                self.orbit_requested.emit(turn.rotatedVector(direction).toTuple(), turn.rotatedVector(up).toTuple())
            return
        self._update_hover(self._target_at(event.position()))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._press is not None:
            _start, target, _frame = self._press
            self._press = None
            if not self._dragging and target == self._target_at(event.position()):
                self.orientation_selected.emit(target)
            self._update_hover(self._target_at(event.position()))
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if self._press is None:
            self._update_hover(None)
        super().leaveEvent(event)

    def _update_hover(self, target):
        self._hover = target
        self.setCursor(Qt.CursorShape.PointingHandCursor if target else Qt.CursorShape.ArrowCursor)
        self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            menu = QMenu(self)
            for direction, axis in CAMERA_AXIS_DIRECTIONS.items():
                action = menu.addAction(axis)
                action.triggered.connect(lambda _checked=False, target=direction: self.orientation_selected.emit(target))
            menu.exec(self.mapToGlobal(self.rect().bottomLeft()))
            menu.deleteLater()
            event.accept()
            return
        super().keyPressEvent(event)
