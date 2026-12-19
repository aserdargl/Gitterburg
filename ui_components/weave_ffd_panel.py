"""Interactive FFD cage for the Weave viewport."""
import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QLabel

from core.weave_ffd import LIMIT, blank, lattice_points, moved, resize_lattice, warp
from .weave_shape_panel import WeaveForm


class FFDPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor, self.builder = editor, builder
        self.group = builder._make_group("Free deformation (FFD)")
        self.layout = self.group.layout()
        self.captions = []
        self.counts = [self.number(f"{axis} points", f"{axis} nokta", 2, 7, 0) for axis in "XYZ"]
        self.lock = self.combo(["Free", "X", "Y", "Z"], "Movement", "Hareket")
        self.mirror = self.combo(["Off", "X", "Y", "Z"], "Mirror", "Simetri")
        self.radius = self.number("Radius (cells)", "Yar\u0131\u00e7ap (h\u00fccre)", 0, 12, 1)
        self.radius.setSingleStep(.5)
        self.radius.setValue(2)
        self.status = QLabel()
        self.layout.addWidget(self.status)
        self.fields = [self.number(f"{axis} offset (mm)", f"{axis} fark\u0131 (mm)", -LIMIT, LIMIT)
                       for axis in "XYZ"]
        self.undo, self.reset = self.buttons([("Undo FFD", "Geri al", self.revert),
                                             ("Reset FFD", "S\u0131f\u0131rla", self.clear)])
        help_text = QLabel()
        help_text.setWordWrap(True)
        self.caption(help_text, "Drag a handle. Ctrl+click selects several. Close this section to hide the cage.",
                     "Noktalar\u0131 s\u00fcr\u00fckleyin. Ctrl ile birden fazla nokta se\u00e7in. "
                     "Kafesi gizlemek i\u00e7in bu b\u00f6l\u00fcm\u00fc kapat\u0131n.")
        self.layout.addWidget(help_text)
        self.group.setChecked(False)
        self.group.toggled.connect(self.toggle)
        self.busy = True
        self.selection = []
        self.drag = None
        self.history = []
        for field in self.counts:
            field.valueChanged.connect(self.resize)
        for axis, field in enumerate(self.fields):
            field.valueChanged.connect(lambda value, i=axis: self.adjust(i, value))

    @property
    def offsets(self):
        return self.editor.cages[self.shape]

    def bind(self, tr):
        shape = self.editor.shape
        if getattr(self, "shape", None) != shape or getattr(self, "source", None) is not self.editor.cages:
            self.shape, self.source = shape, self.editor.cages
            self.source.setdefault(shape, blank())
            self.selection = []
            self.history = []
            self.drag = None
        self.tr = tr
        self.group.setTitle("Serbest \u015fekillendirme (FFD)" if tr else "Free deformation (FFD)")
        for widget, en, turkish in self.captions:
            widget.setText(turkish if tr else en)
        self.lock.setItemText(0, "Serbest" if tr else "Free")
        self.mirror.setItemText(0, "Kapal\u0131" if tr else "Off")
        self.sync()

    def sync(self):
        self.busy = True
        for field, n in zip(self.counts, self.offsets.shape):
            field.setValue(n)
        index = self.selection[-1] if self.selection else None
        for i, field in enumerate(self.fields):
            field.setEnabled(index is not None)
            field.setValue(self.offsets[index][i] if index is not None else 0)
        label = "Se\u00e7im" if self.tr else "Selected"
        point = " / ".join(str(k+1) for k in index) if index is not None else "-"
        self.status.setText(f"{label} ({len(self.selection)})    {point}")
        self.undo.setEnabled(bool(self.history))
        self.reset.setEnabled(bool(self.offsets.any()))
        self.busy = False

    def toggle(self, visible):
        if visible:
            self.editor.axis_panel.group.setChecked(False)
        self.editor.view.fit_bounds()
        self.editor.view.update()

    def prepare(self, nodes, spans):
        self.nodes = nodes
        if self.shape in self.editor.body_cages:
            # A body cage must stay fixed when strand counts or target faces change.
            from core.weave_volume import body_mesh
            samples = body_mesh(**self.editor.solid.reference_body(include_cage=False)).vertices
        else:
            samples = np.concatenate([nodes, *spans.values()])
        if not len(samples):
            samples = np.array([-1.,1.])[:,None]*np.array(self.editor.size)/2
        lo, hi = samples.min(axis=0), samples.max(axis=0)
        pad = np.maximum((hi-lo)*.035, 1e-6)
        self.bounds = lo-pad, hi+pad
        self.spans = spans
        self.sampled = None
        self.evaluate()

    def deformation(self):
        pulls = self.editor.pulls.get(self.shape, [])
        offsets = self.offsets if "ffd" not in self.editor.inactive else np.zeros_like(self.offsets)
        if pulls or offsets.any():
            return self.bounds, offsets, np.asarray(pulls, dtype=float)
        return None

    def transform(self, points):
        params = self.deformation()
        return warp(points, *params) if params else points

    def evaluate(self):
        editor = self.editor
        if self.deformation() is None:
            editor.raw_nodes, editor.raw_woven = self.nodes, self.spans
            return
        if self.sampled is None:
            paths = self.spans.copy()
            for i, j in editor.base - paths.keys():
                paths[i, j] = np.linspace(self.nodes[i], self.nodes[j], 17)
            pieces = [self.nodes, *paths.values()]
            self.sampled = np.concatenate(pieces), np.cumsum([len(p) for p in pieces])[:-1], list(paths)
        points, breaks, keys = self.sampled
        nodes, *lines = np.split(self.transform(points), breaks)
        editor.raw_nodes, editor.raw_woven = nodes, dict(zip(keys, lines))

    def apply(self, values):
        self.source[self.shape] = values
        self.sync()
        self.evaluate()
        self.editor.refresh()

    def remember(self, reference=None):
        self.history.append((self.offsets if reference is None else reference, self.selection.copy()))
        self.history = self.history[-40:]

    def resize(self):
        if self.busy:
            return
        self.remember()
        self.selection.clear()
        self.apply(resize_lattice(self.offsets, tuple(int(f.value()) for f in self.counts)))

    def clear(self):
        self.remember()
        self.apply(np.zeros_like(self.offsets))

    def revert(self):
        values, self.selection = self.history.pop()
        self.apply(values)

    def move(self, reference, delta):
        self.apply(moved(reference, self.selection, delta, self.mirror.currentIndex()-1, self.radius.value()))

    def adjust(self, axis, value):
        if not self.busy and self.selection:
            delta = np.zeros(3)
            delta[axis] = value - self.offsets[self.selection[-1]][axis]
            self.remember()
            self.move(self.offsets, delta)

    def points(self):
        return lattice_points(self.offsets.shape[:3], self.bounds) + self.offsets

    def projected(self):
        return self.editor.view.project(self.points().reshape(-1, 3)).reshape(self.offsets.shape)

    def draw(self, painter):
        coords = self.projected()
        painter.setPen(QPen(QColor(96, 74, 156, 85), 1))
        for axis in range(3):
            lines = np.moveaxis(coords, axis, 0)
            for a, b in zip(lines[:-1].reshape(-1, 3), lines[1:].reshape(-1, 3)):
                painter.drawLine(QPointF(*a[:2]), QPointF(*b[:2]))
        painter.setPen(QPen(QColor("white"), 1))
        for index in sorted(np.ndindex(coords.shape[:3]), key=lambda k: coords[k][2]):
            if index in self.selection:
                continue
            x, y, depth = coords[index]
            painter.setBrush(QColor("#6746a0" if depth >= 0 else "#aea1cb"))
            painter.drawEllipse(QPointF(x, y), 4, 4)
        painter.setBrush(QColor("#dd6215"))
        for index in self.selection:
            painter.drawEllipse(QPointF(*coords[index][:2]), 7, 7)

    def press(self, pos, multi):
        coords = self.projected().reshape(-1, 3)
        distance = np.linalg.norm(coords[:, :2]-[pos.x(), pos.y()], axis=1)
        if distance.min() > 9:
            return
        hits = np.flatnonzero(distance <= distance.min()+.5)
        nearest = hits[coords[hits, 2].argmax()]
        index = tuple(int(k) for k in np.unravel_index(nearest, self.offsets.shape[:3]))
        if multi and index in self.selection:
            self.selection.remove(index)
        else:
            if not multi and index not in self.selection:
                self.selection.clear()
            if index in self.selection:
                self.selection.remove(index)
            self.selection.append(index)
        self.drag = self.offsets, index in self.selection
        self.sync()
        self.editor.view.update()

    def translate(self, delta):
        reference, active = self.drag
        if not active:
            return
        view = self.editor.view
        scale = view.radius/(.44*min(view.width(), view.height())*view.zoom)
        movement = (view.right*delta.x()-view.up*delta.y())*scale
        axis = self.lock.currentIndex()-1
        if axis >= 0:
            length2 = view.right[axis]**2 + view.up[axis]**2
            value = movement[axis]/length2 if length2 > .01 else -delta.y()*scale
            movement = np.eye(3)[axis]*value
        self.move(reference, movement)

    def release(self, cancel=False):
        reference, _ = self.drag
        self.drag = None
        if cancel:
            self.apply(reference)
        elif not np.array_equal(reference, self.offsets):
            self.remember(reference)
            self.sync()
        self.editor.view.fit_bounds()
        self.editor.view.update()
