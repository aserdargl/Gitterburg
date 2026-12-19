"""Axis-oriented profile canvas. Positions are percentages, values are in caller units."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


class SplineEditor(QWidget):
    selected = Signal(int)
    moved = Signal(int, float, float)
    inserted = Signal(int, float, float)
    removed = Signal()
    started = Signal()
    finished = Signal()
    undo = Signal()
    redo = Signal()

    def __init__(self, axis="Z", colors=("#1764ad", "#cc6415"), unit="%", step=5, labels=()):
        super().__init__()
        self.axis, self.colors, self.unit, self.step = axis, colors, unit, step
        self.labels = labels
        self.domain = (0, 100, "%")
        self.vertical = axis != "X"
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedHeight(225)
        self.rows = []
        self.snap = False
        self.drag = self.pan = None
        self.top = 150.
        self.fit()

    def bind(self, rows, index, evaluate, top):
        self.rows, self.index, self.evaluate = rows, index, evaluate
        if self.drag is None and self.zoom == 1:
            self.top = top
        self.full_top = top
        self.update()

    def fit(self):
        self.zoom = 1.
        self.origin = QPointF()
        self.top = getattr(self, "full_top", self.top)
        self.update()

    def area(self):
        return QRectF(39, 28, max(1, self.width()-60), self.height()-55)

    def point(self, h, value):
        a = self.area()
        x, y = (value/self.top, h/100) if self.vertical else (h/100, value/self.top)
        return QPointF(a.left()+(x-self.origin.x())*self.zoom*a.width(),
                       a.bottom()-(y-self.origin.y())*self.zoom*a.height())

    def fraction(self, pos):
        a = self.area()
        return QPointF((pos.x()-a.left())/a.width(), (a.bottom()-pos.y())/a.height())

    def values(self, pos):
        f = self.origin+self.fraction(pos)/self.zoom
        h, v = (f.y(), f.x()) if self.vertical else (f.x(), f.y())
        h, v = h*100, v*self.top
        if self.snap:
            return round(h/5)*5, round(v/self.step)*self.step
        return round(h, 2), round(v, 2)

    def paintEvent(self, event):
        if not self.rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#f8fafc"))
        a = self.area()
        ink = QColor("#405975")
        p.setPen(ink)
        low, high, symbol = self.domain
        label = f"{self.axis} ({symbol})"
        p.drawText(5, 16, label if self.vertical else self.unit)
        p.drawText(QRectF(a.left(), 0, a.width(), 20), Qt.AlignRight | Qt.AlignVCenter,
                   f"{self.zoom:g}x   " + (self.unit if self.vertical else label))
        for i, (label, color) in enumerate(zip(self.labels, self.colors)):
            left = int(a.center().x())-65+i*58
            p.setPen(QPen(QColor(color), 2, Qt.DashLine if i else Qt.SolidLine))
            p.drawLine(left, 11, left+20, 11)
            p.drawText(left+24, 16, label)
        p.setPen(ink)
        for i in range(6):
            x = a.left()+a.width()*i/5
            y = a.bottom()-a.height()*i/5
            p.setPen(QColor("#d9e3ed"))
            p.drawLine(QPointF(x, a.bottom()), QPointF(x, a.top()))
            p.drawLine(QPointF(a.left(), y), QPointF(a.right(), y))
            p.setPen(ink)
            vx = (self.origin.x()+i/5/self.zoom)*(self.top if self.vertical else 100)
            vy = (self.origin.y()+i/5/self.zoom)*(100 if self.vertical else self.top)
            if self.vertical:
                vy = low+(high-low)*vy/100
            else:
                vx = low+(high-low)*vx/100
            p.drawText(QRectF(x-21, a.bottom()+4, 42, 19), Qt.AlignCenter, f"{vx:.1f}".removesuffix(".0"))
            p.drawText(QRectF(0, y-9, 32, 18), Qt.AlignRight | Qt.AlignVCenter, f"{vy:.1f}".removesuffix(".0"))
        p.setPen(QPen(ink, 1.6))
        end = a.topLeft() if self.vertical else a.bottomRight()
        p.drawLine(a.bottomLeft(), end)
        for sign in (-1, 1):
            p.drawLine(end, end+(QPointF(sign*4, 7) if self.vertical else QPointF(-7, sign*4)))
        p.setClipRect(a.adjusted(-6, -6, 6, 6))
        h = np.unique(np.r_[np.linspace(0, 100, 301), [r[0] for r in self.rows]])
        samples = self.evaluate(h)
        for channel, color in enumerate(self.colors):
            p.setPen(QPen(QColor(color), 2, Qt.DashLine if channel else Qt.SolidLine))
            p.drawPolyline(QPolygonF([self.point(t, v) for t, v in zip(h, samples[:, channel])]))
            for i, row in enumerate(self.rows):
                p.setBrush(QColor(color) if i == self.index else Qt.white)
                r = 5 if not channel else 3
                p.drawEllipse(self.point(row[0], row[channel+1]), r, r)
        p.end()

    def nearest(self, pos, alternate=False):
        # Shift chooses the second handle when two channels overlap.
        choices = [((pos-self.point(row[0], row[c])).manhattanLength(), i, c)
                   for i, row in enumerate(self.rows) for c in range(1, len(self.colors)+1)]
        return min(choices, key=lambda item: (item[0], item[1], -item[2] if alternate else item[2]))

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self.pan = self.fraction(event.position())
        elif self.rows and event.button() in (Qt.LeftButton, Qt.RightButton):
            distance, i, c = self.nearest(event.position(), event.modifiers() & Qt.ShiftModifier)
            if distance <= 12:
                self.selected.emit(i)
                if event.button() == Qt.RightButton:
                    self.removed.emit()
                else:
                    self.drag = c
                    self.started.emit()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self.fit()
        elif self.rows and event.button() == Qt.LeftButton and self.area().contains(event.position()):
            h, v = self.values(event.position())
            current = self.evaluate(h)
            c = min(range(len(self.colors)), key=lambda i: abs(current[i]-v))
            self.inserted.emit(c+1, h, v)

    def mouseMoveEvent(self, event):
        if self.pan is not None:
            now = self.fraction(event.position())
            self.translate(self.origin+(self.pan-now)/self.zoom)
            self.pan = now
        elif self.drag is not None:
            self.moved.emit(self.drag, *self.values(event.position()))

    def mouseReleaseEvent(self, event):
        self.pan = None
        if self.drag is not None:
            self.drag = None
            self.finished.emit()
            if self.zoom == 1:
                self.fit()

    def translate(self, origin):
        bound = 1-1/self.zoom
        self.origin = QPointF(min(bound, max(0, origin.x())), min(bound, max(0, origin.y())))
        self.update()

    def wheelEvent(self, event):
        anchor = self.fraction(event.position())
        base = self.origin+anchor/self.zoom
        self.zoom = min(8., max(1., self.zoom*2**(event.angleDelta().y()/120)))
        if self.zoom == 1:
            self.fit()
        else:
            self.translate(base-anchor/self.zoom)
        event.accept()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Undo):
            self.undo.emit()
        elif event.matches(QKeySequence.Redo):
            self.redo.emit()
        elif event.key() == Qt.Key_Delete:
            self.removed.emit()
        elif event.key() == Qt.Key_Home:
            self.fit()
        else:
            super().keyPressEvent(event)
