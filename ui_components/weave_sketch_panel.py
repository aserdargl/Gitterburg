"""Viewport-only construction sketch controls for the Weave feature tree."""
import numpy as np
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QLabel

from core.weave_design import dimensions
from core.weave_sketch import CLOSED, KINDS, PLANES, MODES, axes, guide, outline
from .weave_shape_panel import WeaveForm


class SketchPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor, self.builder = editor, builder
        self.group = builder._make_group("Sketch")
        self.layout = self.group.layout()
        self.captions = []
        self.plane = self.combo(PLANES, "Plane", "D\u00fczlem")
        self.tool = self.combo(KINDS, "Draw", "\u00c7iz")
        self.selection = self.combo([], "Shape", "\u015eekil")
        self.mode = self.combo(MODES, "Action", "\u0130\u015flem")
        for combo in (self.plane, self.tool, self.selection, self.mode):
            combo.setMinimumWidth(158)
        self.buttons([("New", "Yeni", self.new), ("Undo", "Geri al", self.undo),
                      ("Delete", "Sil", self.remove)])
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.layout.addWidget(self.status)
        self.tool.currentIndexChanged.connect(lambda i: self.new(kind=KINDS[i]))
        self.selection.currentIndexChanged.connect(self.select)
        self.mode.currentIndexChanged.connect(self.change)
        self.plane.currentIndexChanged.connect(self.change)
        self.plane.currentIndexChanged.connect(lambda: editor.view.canvas.face())

    def change(self):
        self.data.update(plane=self.plane.currentText(), mode=MODES[self.mode.currentIndex()])
        self.refresh()

    def new(self, checked=False, *, kind=None, points=None):
        d = self.data
        if d["points"]:
            d["others"].insert(d["index"], dict(kind=d["kind"], points=d["points"]))
            d["index"] = len(d["others"])
        d.update(kind=kind or d["kind"], points=points or [])
        self.refresh()

    def select(self, index):
        d = self.data
        if index == d["index"] or index < 0:
            return
        rows = d["others"]
        rows.insert(d["index"], dict(kind=d["kind"], points=d["points"]))
        item = rows.pop(index)
        if not d["points"]:
            rows.pop(d["index"] - int(index < d["index"]))
            index -= int(index > d["index"])
        d.update(index=index, **item)
        self.refresh()

    def remove(self):
        d = self.data
        if d["others"]:
            index = min(d["index"], len(d["others"])-1)
            d.update(index=index, **d["others"].pop(index))
        else:
            d["points"].clear()
        self.refresh()

    def undo(self):
        if self.data["points"]:
            self.data["points"].pop()
            self.refresh()
        elif self.data["others"]:
            self.remove()

    def refresh(self):
        previous = self.spec
        self.editor.view.canvas.clear()
        self.bind()
        if previous != self.spec:
            self.editor.reshape()
        else:
            self.editor.view.fit_bounds()
            self.editor.view.update()

    def bind(self):
        e, d = self.editor, self.data
        tr = e.app.current_language == "TR"
        self.group.setTitle("\u00c7izim" if tr else "Sketch")
        for widget, en, turkish in self.captions:
            widget.setText(turkish if tr else en)
        names = (("K\u0131r\u0131k \u00e7izgi", "Spline", "\u00c7izgi", "Daire", "Elips", "Kare",
                  "Dikd\u00f6rtgen", "\u00c7okgen") if tr else KINDS)
        with QSignalBlocker(self.plane), QSignalBlocker(self.mode), QSignalBlocker(self.tool), QSignalBlocker(self.selection):
            self.plane.setCurrentText(d["plane"])
            labels = (["Yard\u0131mc\u0131 \u00e7izgi", "Merkezi hizala", "\u00dcst ucu uzat", "Alt ucu uzat", "Yolu izle"]
                      if tr else ["Reference", "Align center", "Extend top", "Extend bottom", "Follow path"])
            for i, label in enumerate(labels):
                self.mode.setItemText(i, label)
            self.mode.setCurrentIndex(MODES.index(d["mode"]))
            for i, name in enumerate(names):
                self.tool.setItemText(i, name)
            self.tool.setCurrentIndex(KINDS.index(d["kind"]))
            rows = list(d["others"])
            rows.insert(d["index"], d)
            self.selection.clear()
            for i, row in enumerate(rows, 1):
                self.selection.addItem(f"{i}  {names[KINDS.index(row['kind'])]}")
            self.selection.setCurrentIndex(d["index"])
        self.line = np.empty((0, 3))
        self.other_lines = []
        self.spec = None
        if "sketch" not in e.features or "sketch" in e.inactive:
            return
        basis = np.eye(3)[list(axes(d))]
        self.line = outline(d["kind"], d["points"]) @ basis
        self.other_lines = [outline(row["kind"], row["points"]) @ basis for row in d["others"]]
        self.spec, issue = guide(d, dimensions(e.shape, e.size))
        if e.sketch_only:
            self.spec = None
            if issue in ("width", "invert"):
                issue = None
        hints = {
            "Circle": ("Pick the center and a rim point.", "Merkezi ve \u00e7emberde bir noktay\u0131 se\u00e7in."),
            "Ellipse": ("Pick the center and a bounding corner.", "Merkezi ve s\u0131n\u0131r kutusunun k\u00f6\u015fesini se\u00e7in."),
            "Square": ("Pick opposite corners.", "Kar\u015f\u0131l\u0131kl\u0131 k\u00f6\u015feleri se\u00e7in."),
            "path": ("Click in the viewport. Drag a point to edit.", "Ana ekrana t\u0131klay\u0131n. Noktay\u0131 ta\u015f\u0131mak i\u00e7in s\u00fcr\u00fckleyin."),
            "open": ("Select an open path.", "A\u00e7\u0131k bir yol se\u00e7in."),
            "vertical": ("Draw in one vertical direction.", "Dikeyde tek y\u00f6nde ilerleyin."),
            "horizontal": ("Draw in one horizontal direction.", "Yatayda tek y\u00f6nde ilerleyin."),
            "width": ("Span the full body width.", "G\u00f6vdenin t\u00fcm geni\u015fli\u011fini kapsay\u0131n."),
            "invert": ("Stay beyond the fixed end.", "Sabit ucu ge\u00e7meyin."),
            "active": ("Guide applied.", "\u00c7izim uyguland\u0131."),
        }
        kind = d["kind"]
        hint = "Square" if kind == "Rectangle" else kind if kind in CLOSED and kind in hints else "path"
        if issue and issue != "points":
            hint = issue
        elif self.spec:
            hint = "active"
        self.status.setText(hints[hint][int(tr)])
