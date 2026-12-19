"""Per-coordinate spline weights in the Weave density inspector."""
from copy import deepcopy
from math import ceil

import numpy as np
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QLabel, QHBoxLayout, QWidget

from core.weave_density import PERIODIC, curve_values, default_curve, density_axes
from core.weave_shape import METHODS
from .weave_shape_panel import WeaveForm
from .weave_spline_editor import SplineEditor


class DensityCurve(WeaveForm):
    def __init__(self, panel, thickness=False):
        self.thickness = thickness
        self.editor, self.builder, self.layout = panel.editor, panel.builder, panel.layout
        self.captions = []
        self.busy = True
        self.axis = self.combo([], "Axis", "Eksen")
        self.method = self.combo(METHODS, "Interpolation", "Ge\u00e7i\u015f")
        self.factor = self.number("Multiplier", "Katsay\u0131", .1, 10)
        self.factor.setSingleStep(.1)
        self.factor.setSuffix(" \u00d7")
        self.plot = SplineEditor(colors=("#1764ad",), unit="\u00d7", step=.1)
        self.plot.setFixedHeight(196)
        self.layout.addWidget(self.plot)
        host = QWidget()
        line = QHBoxLayout(host)
        line.setContentsMargins(0, 0, 0, 0)
        self.enabled, self.snap = QCheckBox(), QCheckBox()
        self.caption(self.enabled, "Active", "Etkin")
        self.caption(self.snap, "Snap to grid", "Izgaraya yakala")
        line.addWidget(self.enabled)
        line.addWidget(self.snap)
        self.layout.addWidget(host)
        self.point = self.combo([], "Point", "Nokta")
        self.position = self.number("Position", "Konum", -90, 360, 3)
        self.add, self.remove, self.undo, self.redo, self.reset, self.fit = self.buttons([
            ("+", "+", self.insert), ("-", "-", self.drop),
            ("Undo", "Geri al", lambda: self.travel(False)),
            ("Redo", "Yinele", lambda: self.travel(True)),
            ("Reset", "S\u0131f\u0131rla", self.clear), ("Fit", "S\u0131\u011fd\u0131r", self.plot.fit)])
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.layout.addWidget(self.hint)
        self.axis.currentIndexChanged.connect(self.switch)
        self.method.currentTextChanged.connect(self.set_method)
        self.point.currentIndexChanged.connect(self.select)
        self.position.valueChanged.connect(self.edit)
        self.factor.valueChanged.connect(self.update_factor)
        self.enabled.toggled.connect(self.toggle)
        self.snap.toggled.connect(self.set_snap)
        self.plot.selected.connect(self.select)
        self.plot.started.connect(self.begin)
        self.plot.finished.connect(self.finish)
        self.plot.moved.connect(self.move)
        self.plot.inserted.connect(self.insert_at)
        self.plot.removed.connect(self.drop)
        self.plot.undo.connect(lambda: self.travel(False))
        self.plot.redo.connect(lambda: self.travel(True))

    def bind(self, data, tr):
        self.tr = tr
        for button, text in ((self.add, "Nokta ekle" if tr else "Add point"),
                             (self.remove, "Nokta sil" if tr else "Delete point")):
            button.setAccessibleName(text)
            button.setToolTip(text)
        for widget, en, turkish in self.captions:
            widget.setText(turkish if tr else en)
        shape = self.editor.shape
        names = {"theta": ("\u00c7evre" if tr else "Around"), "R": ("Radyal" if tr else "Radial"),
                 "latitude": ("Enlem" if tr else "Latitude"), "tube": ("Boru" if tr else "Tube")}
        if shape in ("Sphere", "Superellipsoid"):
            names["theta"] = "Boylam" if tr else "Longitude"
        axes = list(density_axes(shape))
        if self.thickness:
            axes = ["Z","R","theta"]
        elif shape == "Cylinder" and not self.editor.wall and not self.editor.volume:
            axes.remove("Z")
        previous = self.axis.currentData()
        new = getattr(self, "data", None) is not data
        self.data = data
        with QSignalBlocker(self.axis):
            self.axis.clear()
            for key in axes:
                self.axis.addItem(names.get(key, key), key)
            if not new and previous in axes:
                self.axis.setCurrentIndex(axes.index(previous))
        if new:
            self.history = {}
        if new or self.axis.currentData() != previous:
            self.switch()
        else:
            self.sync()

    def switch(self):
        self.key = self.axis.currentData()
        self.curve = deepcopy(self.data.get("curves", {}).get(self.key, default_curve()))
        self.past, self.future = self.history.setdefault(self.key, ([], []))
        self.drag = self.plot.drag = self.plot.pan = None
        self.index = len(self.curve["rows"])//2
        self.plot.axis = {"theta": "\u03b8", "latitude": "\u03c6", "tube": "\u03b2"}.get(self.key, self.key)
        self.plot.vertical = self.key in ("Z", "Y", "latitude")
        self.plot.domain = ((0, 360, "\u00b0") if self.key in PERIODIC else
                            (-90, 90, "\u00b0") if self.key == "latitude" else (0, 100, "%"))
        self.plot.fit()
        self.sync()
        self.editor.view.update()

    def sample(self, h):
        return curve_values(self.curve, self.key, h)[..., None]

    def sync(self):
        self.busy = True
        rows, i = self.curve["rows"], self.index
        low, high, unit = self.plot.domain
        scale = (high-low)/100
        self.plot.setAccessibleName(self.axis.currentText()+((" kal\u0131nl\u0131\u011f\u0131" if self.tr else " thickness") if self.thickness else " yo\u011funlu\u011fu" if self.tr else " density"))
        self.method.setCurrentText(self.curve["method"])
        self.enabled.setChecked(self.curve["enabled"])
        self.point.clear()
        self.point.addItems([f"{k+1}   {low+h*scale:.4g}{unit}" for k, (h, _) in enumerate(rows)])
        self.point.setCurrentIndex(i)
        interior = 0 < i < len(rows)-1
        self.position.setEnabled(interior)
        self.position.setSuffix(" "+unit)
        self.position.setSingleStep(scale)
        self.position.setRange(low+(rows[i-1][0]+1)*scale if interior else low,
                               low+(rows[i+1][0]-1)*scale if interior else high)
        self.position.setValue(low+rows[i][0]*scale)
        self.factor.setValue(rows[i][1])
        self.add.setEnabled(any(b[0]-a[0] >= 2 for a, b in zip(rows, rows[1:])))
        self.remove.setEnabled(interior)
        self.undo.setEnabled(bool(self.past))
        self.redo.setEnabled(bool(self.future))
        peak = max(max(r[1] for r in rows), self.sample(np.linspace(0, 100, 151)).max())
        self.plot.bind(rows, i, self.sample, max(2, ceil(peak*2)/2))
        if self.key == "R" and not (self.editor.shape == "Cylinder" and self.editor.volume):
            hint = ("R, kapaklardaki ara halkalar\u0131 da\u011f\u0131t\u0131r. Ara halka i\u00e7in radyal b\u00f6lmeyi art\u0131r\u0131n."
                    if self.tr else "R redistributes interior cap rings. Increase radial divisions to add rings.")
        elif self.key in PERIODIC:
            hint = ("0\u00b0 ve 360\u00b0 ayn\u0131 katsay\u0131y\u0131 kullan\u0131r." if self.tr else "0\u00b0 and 360\u00b0 share a multiplier.")
        else:
            hint = ("B\u00f6lme say\u0131s\u0131 sabittir. Katsay\u0131n\u0131n y\u00fcksek oldu\u011fu yerlerde teller s\u0131kla\u015f\u0131r."
                    if self.tr else "Division count stays fixed. Higher relative weights bring strands closer.")
        if self.editor.design["adaptive"]:
            hint = ("B\u00f6lme say\u0131s\u0131 ortalama katsay\u0131ya g\u00f6re de\u011fi\u015fir." if self.tr else
                    "Mean weight adjusts the division count.")
        if self.thickness:
            hint = ("Tel kal\u0131nl\u0131\u011f\u0131 katsay\u0131lar\u0131 birlikte uygulan\u0131r." if self.tr else
                    "Thickness factors multiply in model coordinates.")
        self.hint.setText(hint)
        self.plot.setToolTip(hint + ("\n\u00c7ift t\u0131kla: nokta ekle. Sa\u011f t\u0131kla: sil. Tekerlek: yak\u0131nla\u015ft\u0131r."
                                     if self.tr else "\nDouble-click to add. Right-click to delete. Wheel to zoom."))
        self.busy = False

    def state(self):
        return deepcopy(self.curve), self.index

    def remember(self):
        if self.drag is None:
            self.past.append(self.state())
            del self.past[:-100]
            self.future.clear()

    def begin(self):
        self.drag = self.state()

    def finish(self):
        if self.drag and self.drag != self.state():
            self.past.append(self.drag)
            del self.past[:-100]
            self.future.clear()
        self.drag = None
        self.sync()

    def travel(self, forward):
        source, target = (self.future, self.past) if forward else (self.past, self.future)
        if source and self.drag is None:
            target.append(self.state())
            self.curve, self.index = source.pop()
            self.plot.fit()
            self.apply()

    def apply(self):
        if self.curve == default_curve():
            self.data.get("curves", {}).pop(self.key, None)
            if not self.thickness and not self.data.get("curves"):
                self.data.pop("curves", None)
        else:
            self.data.setdefault("curves", {})[self.key] = self.curve
        self.sync()
        self.editor.reshape()

    def set_snap(self, on):
        self.plot.snap = on

    def set_method(self, method):
        if not self.busy:
            self.remember()
            self.curve["method"] = method
            self.apply()

    def toggle(self, on):
        if not self.busy:
            self.remember()
            self.curve["enabled"] = on
            self.apply()

    def select(self, index):
        if not self.busy and index >= 0:
            self.index = index
            self.sync()
            self.editor.view.update()

    def update_factor(self, value):
        if not self.busy:
            self.move(1, self.curve["rows"][self.index][0], value)

    def edit(self):
        if not self.busy:
            low, high, _ = self.plot.domain
            self.move(1, 100*(self.position.value()-low)/(high-low), self.factor.value())

    def move(self, channel, h, value):
        self.remember()
        rows, i = self.curve["rows"], self.index
        if 0 < i < len(rows)-1:
            rows[i][0] = min(rows[i+1][0]-1, max(rows[i-1][0]+1, round(h, 6)))
        rows[i][1] = min(10, max(.1, value))
        if self.key in PERIODIC and i in (0, len(rows)-1):
            rows[0][1] = rows[-1][1] = rows[i][1]
        self.apply()

    def insert(self):
        rows = self.curve["rows"]
        gaps = [b[0]-a[0] for a, b in zip(rows, rows[1:])]
        i = min(self.index, len(gaps)-1)
        if gaps[i] < 2:
            i = gaps.index(max(gaps))
        h = rows[i][0]+gaps[i]/2
        self.insert_at(1, h, float(self.sample(h)[0]))

    def insert_at(self, channel, h, value):
        rows = self.curve["rows"]
        if not 1 <= h <= 99 or any(abs(h-row[0]) < 1 for row in rows):
            return
        self.remember()
        self.index = sum(row[0] < h for row in rows)
        rows.insert(self.index, [h, min(10, max(.1, value))])
        self.apply()

    def drop(self):
        if 0 < self.index < len(self.curve["rows"])-1:
            self.remember()
            self.curve["rows"].pop(self.index)
            self.index -= 1
            self.apply()

    def clear(self):
        self.remember()
        self.curve, self.index = default_curve(), 1
        self.plot.fit()
        self.apply()
