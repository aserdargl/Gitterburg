"""Spline centreline controls and viewport handles for Weave."""
import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF
from PySide6.QtWidgets import QLabel

from core.weave_shape import apply_modifiers, axis_spline, default_axis
from .weave_shape_panel import WeaveForm


class AxisPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor, self.builder = editor, builder
        self.group = builder._make_group("Centerline spline")
        self.layout = self.group.layout()
        self.captions = []
        self.entry = self.combo([], "Point", "Nokta")
        self.add, self.remove = self.buttons([("+ Point", "+ Nokta", self.insert), ("Delete", "Sil", self.drop)])
        self.height = self.number("Height (%)", "Y\u00fckseklik (%)", 0, 100)
        self.x = self.number("X (mm)", "X (mm)", -10000, 10000)
        self.y = self.number("Y (mm)", "Y (mm)", -10000, 10000)
        self.reset, = self.buttons([("Straighten", "D\u00fczle\u015ftir", self.straighten)])
        hint = QLabel()
        hint.setWordWrap(True)
        self.caption(hint, "Drag the axis points in the preview. Use front for X, side for Y and top for both.",
                     "Eksen noktalar\u0131n\u0131 s\u00fcr\u00fckleyin. X i\u00e7in \u00f6n, Y i\u00e7in yan, "
                     "ikisi i\u00e7in \u00fcst g\u00f6r\u00fcn\u00fc\u015f\u00fc kullan\u0131n.")
        self.layout.addWidget(hint)
        self.busy = True
        self.entry.currentIndexChanged.connect(self.select)
        for field in (self.height, self.x, self.y):
            field.valueChanged.connect(self.change)
        self.group.setChecked(False)
        self.group.toggled.connect(lambda _: self.editor.view.update())

    def bind(self, profile, tr):
        if getattr(self, "profile", None) is not profile:
            self.index = 1
        self.profile = profile
        self.rows = profile["axis"]
        self.index = min(self.index, len(self.rows)-1)
        self.group.setTitle("Merkez ekseni (Spline)" if tr else "Centerline spline")
        for widget, en, turkish in self.captions:
            widget.setText(turkish if tr else en)
        axis = self.editor.design["axis"] if "profile" not in self.editor.inactive else "Z"
        for i,field in enumerate((self.x,self.y),1):
            field.caption.setText("XYZ"[("XYZ".index(axis)+i)%3]+" (mm)")
        self.height.caption.setText(axis+" (%)")
        self.sync()

    def sync(self):
        self.busy = True
        rows, i = self.rows, self.index
        self.entry.clear()
        self.entry.addItems([f"{j+1}   {row[0]:g}%" for j, row in enumerate(rows)])
        self.entry.setCurrentIndex(i)
        interior = 0 < i < len(rows)-1
        self.remove.setEnabled(interior)
        self.add.setEnabled(any(b[0]-a[0] >= 2 for a, b in zip(rows, rows[1:])))
        self.height.setEnabled(interior)
        self.height.setRange(rows[i-1][0]+1 if interior else 0, rows[i+1][0]-1 if interior else 100)
        for widget, value in zip((self.height, self.x, self.y), rows[i]):
            widget.setValue(value)
        self.busy = False

    def select(self, index):
        if not self.busy and index >= 0:
            self.index = index
            self.sync()
            self.editor.view.update()

    def apply(self):
        self.sync()
        self.editor.reshape()

    def change(self):
        if not self.busy:
            self.rows[self.index] = [self.height.value(), self.x.value(), self.y.value()]
            self.apply()

    def insert(self):
        gaps = [b[0]-a[0] for a, b in zip(self.rows, self.rows[1:])]
        i = min(self.index, len(gaps)-1)
        if gaps[i] < 2:
            i = gaps.index(max(gaps))
        h = round(self.rows[i][0]+gaps[i]/2, 2)
        xy = axis_spline(self.profile)(h).clip(-10000, 10000).round(2)
        self.index = i+1
        self.rows.insert(self.index, [h, *xy.tolist()])
        self.apply()

    def drop(self):
        self.rows.pop(self.index)
        self.index -= 1
        self.apply()

    def straighten(self):
        self.rows[:] = default_axis()
        self.index = 1
        self.apply()

    def world(self, h, xy):
        height = self.editor.local_size[2]
        points = np.column_stack((xy, height*(h/100-.5)))
        from core.weave_sketch import transform
        points = apply_modifiers(points, height, h, self.profile)[:, self.editor.inverse]
        return self.editor.ffd.transform(transform(points, self.editor.sketch.spec))

    def handles(self):
        rows = np.asarray(self.rows)
        return self.editor.view.project(self.world(rows[:, 0], rows[:, 1:]))

    def draw(self, painter):
        h = np.unique(np.r_[np.linspace(0, 100, 161), [row[0] for row in self.rows]])
        points = self.editor.view.project(self.world(h, axis_spline(self.profile)(h)))
        painter.setPen(QPen(QColor("#963d91"), 2, Qt.DashLine))
        painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points[:, :2]]))
        painter.setPen(QPen(QColor("white"), 1.5))
        for i, (x, y, _) in enumerate(self.handles()):
            if i != self.index:
                painter.setBrush(QColor("#963d91"))
                painter.drawEllipse(QPointF(x, y), 6, 6)
        x, y, _ = self.handles()[self.index]
        painter.setBrush(QColor("#d46115"))
        painter.drawEllipse(QPointF(x, y), 8, 8)

    def begin_drag(self, pos):
        distance = np.linalg.norm(self.handles()[:, :2]-[pos.x(), pos.y()], axis=1)
        if distance.min() > 10:
            return None
        if distance[self.index] > distance.min()+1:
            self.select(int(distance.argmin()))
        h, x, y = self.rows[self.index]
        # Project the local plane after the ordered modifiers, including roll.
        world = self.world(np.full(3, h), np.array([[x, y], [x+1, y], [x, y+1]]))
        screen = self.editor.view.project(world)[:, :2]
        inverse = np.linalg.pinv((screen[1:]-screen[0]).T, rcond=.08)
        return np.array([x, y]), inverse

    def drag(self, state, delta):
        origin, inverse = state
        xy = origin + inverse @ [delta.x(), delta.y()]
        self.rows[self.index][1:] = xy.clip(-10000, 10000).round(2).tolist()
        self.apply()
