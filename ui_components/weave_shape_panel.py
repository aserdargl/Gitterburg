"""Interactive section graph and modifier stack for Weave."""
from copy import deepcopy
from math import ceil

from .weave_spline_editor import SplineEditor
from PySide6.QtCore import Qt, QTimer, QSignalBlocker, QLocale
from PySide6.QtWidgets import QApplication, QLayout, QSizePolicy, QVBoxLayout, QWidget, QLabel, QComboBox, QCheckBox, QPushButton, QHBoxLayout
import numpy as np

from core.weave_shape import METHODS, LIMITS, evaluate, default_profile
from core.weave_body_profiles import REGIONS, body_sections
from PySide6.QtGui import QPainter, QColor, QDoubleValidator
from PySide6.QtWidgets import QAbstractButton
from constants import C_BORDER, C_TEXT_BLUE
from core.weave_units import SIZE_DECIMALS
from .numeric_stepper import NumericStepper
from .command_button import configure_command_button


class WeaveLength(NumericStepper):
    """Model values and signals stay in mm. Only the editable text uses the display unit."""
    factor = 1
    unit = "mm"

    def __init__(self, low, high):
        super().__init__(low, high, SIZE_DECIMALS, .001)
        self.setRange(low, high)
        self.setStepType(self.StepType.AdaptiveDecimalStepType)
        self.check = QDoubleValidator(self)
        self.check.setNotation(QDoubleValidator.StandardNotation)
        locale = QLocale.c()
        locale.setNumberOptions(QLocale.RejectGroupSeparator)
        self.check.setLocale(locale)

    def set_unit(self, unit):
        self.unit = unit
        self.caption.setText(self.caption.source)

    def set_scale(self, factor):
        if self.factor == factor:
            return
        with QSignalBlocker(self):
            self.factor = factor
            self.setValue(self.value())

    def textFromValue(self, value):
        digits = 3 if self.factor == 1000 else SIZE_DECIMALS
        return f"{value*self.factor:.{digits}f}".rstrip("0").rstrip(".")

    def validate(self, text, pos):
        if self.factor == 1:
            return super().validate(text, pos)
        raw = text.removesuffix(self.suffix()).strip().replace(",", ".")
        self.check.setRange(self.minimum()*1000, self.maximum()*1000, 3)
        state = self.check.validate(raw, min(pos, len(raw)))[0]
        return state, text, pos

    def valueFromText(self, text):
        if self.factor == 1:
            return super().valueFromText(text)
        raw = text.removesuffix(self.suffix()).strip().replace(",", ".")
        try:
            return float(raw)/1000
        except ValueError:
            return self.value()


class LengthLabel(QLabel):
    """Follow translated captions, including profiles that switch to percentages."""
    def __init__(self, field):
        super().__init__()
        self.field = field
        self.source = ""
        field.caption = self

    def setText(self, text):
        self.source = text.replace("(\u00b5m)", "(mm)")
        field = self.field
        field.set_scale(1000 if field.unit != "mm" and "(mm)" in self.source else 1)
        label = self.source.replace("(mm)", f"({field.unit})")
        super().setText(label)
        field.setAccessibleName(label)


class WeaveForm:
    def caption(self, widget, en, tr):
        self.captions.append((widget, en, tr))
        widget.setText(en)

    def row(self, control, en, tr):
        host = QWidget()
        line = QHBoxLayout(host)
        line.setContentsMargins(0, 0, 0, 0)
        label = LengthLabel(control) if isinstance(control, WeaveLength) else QLabel()
        self.caption(label, en, tr)
        label.setBuddy(control)
        line.addWidget(label, 1)
        line.addWidget(control)
        self.layout.addWidget(host)
        return control

    def buttons(self, specs):
        host = QWidget()
        line = QHBoxLayout(host)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(3)
        result = []
        for en, tr, action in specs:
            b = QPushButton()
            self.caption(b, en, tr)
            configure_command_button(b, bottom=True)
            if action is not None:
                b.clicked.connect(action)
            line.addWidget(b)
            result.append(b)
        line.addStretch()
        self.layout.addWidget(host)
        return result

    def combo(self, items, en, tr):
        control = QComboBox()
        control.addItems(list(items))
        control.setStyleSheet(self.builder._combo_style())
        return self.row(control, en, tr)

    def number(self, en, tr, low, high, decimals=2):
        control = WeaveLength(low, high) if decimals == SIZE_DECIMALS or "(mm)" in en else NumericStepper(low, high, decimals, 1)
        field = self.row(control, en, tr)
        field.caption = self.captions[-1][0]
        return field


class ShapePanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor = editor
        self.builder = builder
        self.profile = builder._make_group("Profile")
        self.mods = builder._make_group("Modifiers")
        self.captions = []
        self.layout = self.profile.layout()
        self.region = self.combo([r[0] for r in REGIONS], "Body region", "V\u00fccut b\u00f6lgesi")
        self.part = self.combo([], "Contour", "D\u0131\u015f form")
        self.region.currentIndexChanged.connect(lambda: self.refresh_parts(0))
        self.load_body, = self.buttons([("Use contour", "Formu kullan", self.use_body)])
        self.method = self.combo(METHODS, "Interpolation", "Ge\u00e7i\u015f")
        self.plot = SplineEditor("Z", labels=("X", "Y"))
        self.layout.addWidget(self.plot)
        self.plot.selected.connect(self.select)
        self.plot.moved.connect(self.drag_point)
        self.plot.inserted.connect(self.insert_at)
        self.plot.removed.connect(self.drop)
        self.plot.started.connect(self.begin_drag)
        self.plot.finished.connect(self.end_drag)
        self.plot.undo.connect(lambda: self.travel(False))
        self.plot.redo.connect(lambda: self.travel(True))
        self.undo, self.redo = self.buttons([("Undo", "Geri al", lambda: self.travel(False)),
                                             ("Redo", "Yinele", lambda: self.travel(True))])
        self.flags = {}
        for pair in ((("snap", "Snap (5%)", "Izgara (%5)"), ("symmetric", "Symmetry", "Simetri")),
                     (("start", "Lock start", "Ba\u015f\u0131 kilitle"), ("end", "Lock end", "Sonu kilitle"))):
            host = QWidget()
            line = QHBoxLayout(host)
            line.setContentsMargins(0, 0, 0, 0)
            for name, en, turkish in pair:
                control = self.flags[name] = QCheckBox()
                self.caption(control, en, turkish)
                line.addWidget(control, 1)
                control.toggled.connect(lambda on, key=name: self.option(key, on))
            self.layout.addWidget(host)
        self.reverse_button, self.fit = self.buttons([("Reverse", "Ters \u00e7evir", self.reverse),
                                                       ("Fit", "S\u0131\u011fd\u0131r", self.plot.fit)])
        self.section = self.combo([], "Section", "Kesit")
        self.add, self.remove = self.buttons([("+ Section", "+ Kesit", self.insert), ("Delete", "Sil", self.drop)])
        self.height = self.number("Height (%)", "Y\u00fckseklik (%)", 0, 100)
        self.link = QCheckBox()
        self.link.setChecked(True)
        self.link.toggled.connect(lambda on: self.option("link", on))
        self.caption(self.link, "Link X and Y (%)", "X ve Y birlikte (%)")
        self.layout.addWidget(self.link)
        self.x = self.number("X (mm)", "X (mm)", .0001, 40000, 4)
        self.y = self.number("Y (mm)", "Y (mm)", .0001, 40000, 4)
        self.angle = self.number("Rotation (deg)", "D\u00f6nme (\u00b0)", -720, 720)
        self.buttons([("Reset", "S\u0131f\u0131rla", self.reset)])
        self.layout = self.mods.layout()
        self.kind = self.combo(LIMITS.keys(), "Type", "T\u00fcr")
        self.append_button, = self.buttons([("+ Add", "+ Ekle", self.append)])
        host = QWidget()
        self.drop_line = QWidget(host)
        self.drop_line.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.drop_line.setStyleSheet("background-color: palette(highlight); border: none;")
        self.drop_line.hide()
        self.stack_layout = QVBoxLayout(host)
        self.stack_layout.setSizeConstraint(QLayout.SetMinimumSize)
        self.stack_layout.setContentsMargins(0, 0, 0, 0)
        self.layout.addWidget(host)
        self.modifiers = []
        self.busy = True
        self.section.currentIndexChanged.connect(self.select)
        for i, field in enumerate((self.height, self.x, self.y, self.angle)):
            field.valueChanged.connect(lambda value, axis=i: self.change(axis, value))
        self.method.currentTextChanged.connect(self.interpolate)
        self.profile.setChecked(False)
        self.mods.setChecked(False)

    def refresh_parts(self, index):
        self.part.clear()
        parts = REGIONS[self.region.currentIndex()][2]
        self.part.addItems([part[int(self.tr)] for part in parts])
        self.part.setCurrentIndex(max(0, index))

    def use_body(self):
        if self.busy or self.dragging:
            return
        rows = body_sections(self.region.currentIndex(), self.part.currentIndex())
        self.remember()
        options = self.data.setdefault("editing", {})
        for i, name in ((0, "start"), (-1, "end")):
            if options.get(name):
                rows[i] = self.data["sections"][i].copy()
        options.update(symmetric=False, link=False)
        self.data.update(sections=rows, method="PCHIP")
        self.index = len(rows) // 2
        self.plot.fit()
        self.apply()

    def bind(self, data, size, tr):
        if getattr(self, "data", None) is not data:
            self.index = 0
            self.past, self.future = [], []
            self.dragging = False
            self.plot.drag = self.plot.pan = None
            self.plot.fit()
        self.data, self.size = data, size
        self.tr = tr
        for i, region in enumerate(REGIONS):
            self.region.setItemText(i, region[int(tr)])
        self.refresh_parts(self.part.currentIndex())
        self.load_body.setToolTip(
            "Se\u00e7ili geometriye oransal kesitler uygular. Spline ve en az 24 katman \u00f6nerilir.\n"
            "Simetri ve eksen ba\u011f\u0131 kapan\u0131r. Temsilidir, t\u0131bbi model de\u011fildir." if tr else
            "Scales sections on the current geometry. Use Spline with at least 24 layers for detail.\n"
            "Disables symmetry and axis linking. Illustrative only, not a medical model.")
        self.profile.setTitle("Kesit profili" if tr else "Section profile")
        self.mods.setTitle("Deformasyonlar" if tr else "Modifiers")
        for widget, en, turkish in self.captions:
            widget.setText(turkish if tr else en)
        from core.weave_design import frame
        design = self.editor.design
        order, dimensions = frame(self.editor.shape,self.editor.size,design["axis"])
        self.size = dimensions[:2]
        self.plot.axis = design["axis"]
        self.plot.vertical = self.plot.axis != "X"
        self.plot.labels = tuple("XYZ"[i] for i in order[:2])
        if design["percent"] or (self.editor.shape not in ("Cube", "Box", "Cylinder", "Spline") and not design.get("mm",False)):
            # At the poles the local diameter is zero, so use relative scale.
            self.size = (100, 100)
            self.x.caption.setText("X (%)")
            self.y.caption.setText("Y (%)")
        for field, name in zip((self.x,self.y), self.plot.labels):
            unit = "%" if "%" in self.x.caption.text() else "mm"
            field.caption.setText(f"{name} ({unit})")
        first,second = self.plot.labels
        self.link.setText(f"{first} ve {second} birlikte (%)" if tr else f"Link {first} and {second} (%)")
        self.plot.setAccessibleName(f"{self.plot.axis} boyunca {first} ve {second} kesit profili" if tr else
                                    f"{first} and {second} section profile along {self.plot.axis}")
        self.plot.setToolTip(
            f"{first} (mavi), {second} (turuncu) %. Shift: {second}\n\u00c7ift t\u0131kla: ekle. Sa\u011f t\u0131kla: sil.\n"
            "Tekerlek: yak\u0131nla\u015ft\u0131r. Orta tu\u015f: kayd\u0131r." if tr else
            f"{first} (blue), {second} (orange) %. Shift: {second}\nDouble-click to add. Right-click to delete.\nWheel to zoom. Middle drag to pan.")
        self.flags["symmetric"].setToolTip(
            "Se\u00e7ili yar\u0131y\u0131 %50 etraf\u0131nda yans\u0131t\u0131r." if tr else "Mirror the selected half about 50%.")
        self.sync()

    def select(self, index):
        if not self.busy and index >= 0:
            self.index = index
            self.sync()
            self.editor.view.update()

    def sync(self):
        self.busy = True
        rows = self.data["sections"]
        i = self.index
        self.method.setCurrentText(self.data["method"])
        self.section.clear()
        self.section.addItems([f"{n+1}   {row[0]:g}%" for n, row in enumerate(rows)])
        self.section.setCurrentIndex(i)
        interior = 0 < i < len(rows)-1
        options = self.data.get("editing", {})
        for name, control in self.flags.items():
            control.setChecked(options.get(name, False))
        self.flags["symmetric"].setEnabled(not (options.get("start") and options.get("end")
                                                 and rows[0][1:] != rows[-1][1:]))
        self.link.setChecked(options.get("link", True))
        self.plot.snap = options.get("snap", False)
        self.undo.setEnabled(bool(self.past))
        self.redo.setEnabled(bool(self.future))
        for field in (self.x, self.y, self.angle):
            field.setEnabled(not self.locked())
        self.height.setEnabled(interior and not (self.symmetric and 2*i == len(rows)-1))
        self.remove.setEnabled(interior)
        self.add.setEnabled(any(b[0]-a[0] >= 2 for a, b in zip(rows, rows[1:])))
        low, high = (rows[i-1][0]+1, rows[i+1][0]-1) if interior else (0, 100)
        if self.symmetric and interior:
            if i*2 == len(rows)-2:
                high = 49.5
            elif i*2 == len(rows):
                low = 50.5
        self.height.setRange(low, high)
        h, x, y, angle = rows[i]
        self.height.setValue(h)
        for control, value, length in zip((self.x, self.y), (x, y), self.size):
            control.setRange(length*.01, length*4)
            control.setValue(value*length/100)
        self.angle.setValue(angle)
        peak = max(max(r[1:3]) for r in rows)
        if self.data["method"] in ("Cubic spline", "B-spline"):
            peak = max(peak, evaluate(self.data, np.linspace(0, 100, 151))[:, :2].max())
        self.plot.bind(rows, i, lambda h: evaluate(self.data, h), max(150, 50*ceil(peak/50)))
        stack = self.data["stack"]
        self.append_button.setEnabled(len(stack) < 24)
        while len(self.modifiers) > len(stack):
            self.remove_row(-1)
        for index, item in enumerate(stack):
            if index == len(self.modifiers):
                row = ModifierRow(self)
                self.modifiers.append(row)
                self.stack_layout.addWidget(row.group)
            self.modifiers[index].bind(index, item, len(stack), self.tr)
        self.busy = False

    def apply(self):
        self.sync()
        self.editor.reshape()

    @property
    def symmetric(self):
        return self.data.get("editing", {}).get("symmetric", False)

    def locked(self):
        opts = self.data.get("editing", {})
        start, end = opts.get("start"), opts.get("end")
        if self.symmetric:
            start = end = start or end
        return bool((self.index == 0 and start) or (self.index == len(self.data["sections"])-1 and end))

    def state(self):
        return (deepcopy(self.data["sections"]), self.data["method"],
                self.data.get("editing", {}).copy(), self.index)

    def remember(self):
        if not self.dragging:
            self.past.append(self.state())
            del self.past[:-100]
            self.future.clear()

    def begin_drag(self):
        self.before_drag = self.state()
        self.dragging = True

    def end_drag(self):
        if self.dragging and self.state() != self.before_drag:
            self.past.append(self.before_drag)
            del self.past[:-100]
            self.future.clear()
        self.dragging = False
        self.sync()

    def travel(self, forward):
        source, target = (self.future, self.past) if forward else (self.past, self.future)
        if source and not self.dragging:
            target.append(self.state())
            rows, method, options, self.index = source.pop()
            self.data.update(sections=rows, method=method)
            if options:
                self.data["editing"] = options
            else:
                self.data.pop("editing", None)
            self.plot.fit()
            self.apply()

    def option(self, name, on):
        if self.busy:
            return
        self.remember()
        opts = self.data.setdefault("editing", {})
        opts[name] = on
        if name == "symmetric" and on:
            rows = self.data["sections"]
            h = rows[self.index][0]
            upper = h > 50
            if opts.get("end"):
                rows[0][1:] = rows[-1][1:]
            elif opts.get("start"):
                rows[-1][1:] = rows[0][1:]
            half = [r for r in rows if (r[0] >= 50 if upper else r[0] <= 50)]
            if upper:
                half = [[100-r[0], *r[1:]] for r in reversed(half)]
            if half[-1][0] > 49.5:
                half[-1][0] = 50
            rows[:] = half + [[100-r[0], *r[1:]] for r in reversed(half) if r[0] != 50]
            self.index = min(range(len(rows)), key=lambda i: abs(rows[i][0]-h))
        self.apply()

    def mirror(self):
        rows = self.data["sections"]
        if self.symmetric:
            row = rows[self.index]
            rows[-1-self.index] = [100-row[0], *row[1:]]

    def drag_point(self, axis, h, value):
        if self.locked():
            return
        if self.height.isEnabled():
            self.data["sections"][self.index][0] = min(self.height.maximum(), max(self.height.minimum(), h))
        self.change(axis, value*self.size[axis-1]/100)

    def change(self, axis, value):
        if self.busy or self.locked():
            return
        self.remember()
        row = self.data["sections"][self.index]
        if axis in (1, 2):
            value = min(400, max(1, 100*value/self.size[axis-1]))
            if self.link.isChecked():
                row[1:3] = [value, value]
        row[axis] = value
        self.mirror()
        self.apply()

    def interpolate(self, method):
        if not self.busy:
            self.remember()
            self.data["method"] = method
            self.apply()

    def insert(self):
        rows = self.data["sections"]
        gaps = [b[0]-a[0] for a, b in zip(rows, rows[1:])]
        i = min(self.index, len(gaps)-1)
        if gaps[i] < 2:
            i = gaps.index(max(gaps))
        self.insert_at(0, round(rows[i][0]+gaps[i]/2, 2), None)

    def insert_at(self, axis, h, value):
        rows = self.data["sections"]
        if self.symmetric and abs(h-50) < .5:
            h = 50
        if not 1 <= h <= 99 or any(abs(r[0]-h) < 1 for r in rows):
            return
        self.remember()
        row = [h, *evaluate(self.data, h).tolist()]
        if axis:
            row[axis] = min(400, max(1, value))
            if self.link.isChecked():
                row[1:3] = [row[axis]]*2
        rows.append(row)
        if self.symmetric and h != 50:
            rows.append([100-h, *row[1:]])
        rows.sort(key=lambda r: r[0])
        self.index = rows.index(row)
        self.apply()

    def drop(self):
        rows = self.data["sections"]
        if not 0 < self.index < len(rows)-1:
            return
        self.remember()
        indices = {self.index}
        if self.symmetric:
            indices.add(len(rows)-1-self.index)
        for i in sorted(indices, reverse=True):
            rows.pop(i)
        self.index = min(self.index-1, len(rows)-1)
        self.apply()

    def reverse(self):
        self.remember()
        rows = self.data["sections"]
        opts = self.data.get("editing", {})
        new = [[100-row[0], *row[1:]] for row in reversed(rows)]
        if opts.get("start") or opts.get("end"):
            new[0], new[-1] = rows[0], rows[-1]
        rows[:] = new
        self.index = len(rows)-1-self.index
        self.apply()

    def reset(self):
        self.remember()
        new = default_profile()["sections"]
        opts = self.data.get("editing", {})
        for i, name in ((0, "start"), (-1, "end")):
            if opts.get(name) or (self.symmetric and (opts.get("start") or opts.get("end"))):
                new[i] = self.data["sections"][i]
        self.data.update(sections=new, method="PCHIP")
        self.index = 0
        self.plot.fit()
        self.apply()

    def append(self):
        kind = self.kind.currentText()
        stack = self.data["stack"]
        if len(stack) >= 24:
            return
        stack.append([kind, LIMITS[kind][2], 0, 100, True])
        self.apply()

    def remove_row(self, index):
        group = self.modifiers.pop(index).group
        self.stack_layout.removeWidget(group)
        group.hide()
        group.deleteLater()

    def move(self, row, delta):
        index = self.modifiers.index(row)
        target = index + delta
        stack = self.data["stack"]
        stack.insert(target, stack.pop(index))
        self.modifiers.insert(target, self.modifiers.pop(index))
        self.stack_layout.insertWidget(target, row.group)
        self.apply()

    def delete_item(self, row):
        index = self.modifiers.index(row)
        self.data["stack"].pop(index)
        self.remove_row(index)
        self.apply()


class ModifierGroup(QAbstractButton):
    """Keep the mouse grab on the header and commit the new order on release."""

    def __init__(self, row):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.body = QWidget()
        self.controls = QVBoxLayout(self.body)
        self.controls.setContentsMargins(0, 0, 0, 0)
        self.controls.setSpacing(3)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, self._header_height(), 0, 0)
        outer.addWidget(self.body)
        self.toggled.connect(self.body.setVisible)
        self.toggled.connect(self.updateGeometry)
        self.row = row
        self.press = None
        self.dragging = False
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.scroll_edge)

    def _header_height(self):
        return max(25, self.fontMetrics().height()+6)

    def sizeHint(self):
        return self.layout().sizeHint()

    def paintEvent(self, event):
        painter = QPainter(self)
        h = self._header_height()
        text = "<  " + self.text()
        painter.setPen(QColor(C_TEXT_BLUE) if self.hasFocus() or self.underMouse() else self.palette().windowText().color())
        painter.drawText(0, 0, self.width(), h, Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.setPen(QColor(C_TEXT_BLUE if self.hasFocus() else C_BORDER))
        painter.drawLine(self.fontMetrics().horizontalAdvance(text)+8, h//2, self.width(), h//2)
        painter.end()

    def hitButton(self, pos):
        return 0 <= pos.y() < self._header_height()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < self._header_height():
            self.setFocus(Qt.MouseFocusReason)
            self.press = event.globalPosition().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.press is None:
            super().mouseMoveEvent(event)
            if event.position().y() < self._header_height():
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
            return
        self.pointer = event.globalPosition().toPoint()
        if (self.pointer - self.press).manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
        if self.dragging:
            self.setCursor(Qt.ClosedHandCursor)
            self.drop_delta(self.pointer)
        event.accept()

    def drop_delta(self, point):
        panel = self.row.panel
        scroll = panel.editor.workbench.scroll
        viewport = scroll.viewport()
        pos = viewport.mapFromGlobal(point)
        line = panel.drop_line
        line.hide()
        self.timer.stop()
        if not viewport.rect().contains(pos) or self.row not in panel.modifiers:
            return 0
        if pos.y() < 24 or pos.y() >= viewport.height() - 24:
            self.step = -12 if pos.y() < 24 else 12
            self.timer.start()
        host = self.parentWidget()
        local = host.mapFromGlobal(point)
        if not 0 <= local.x() < host.width():
            return 0
        source = panel.modifiers.index(self.row)
        # Crossing another header moves the source into that card's slot.
        target = max((i for i, row in enumerate(panel.modifiers)
                      if row.group.y() <= local.y()), default=0)
        if target != source:
            rect = panel.modifiers[target].group.geometry()
            y = rect.top() if target < source else rect.bottom() - 2
            line.setGeometry(rect.left(), y, rect.width(), 3)
            line.raise_()
            line.show()
        return target - source

    def scroll_edge(self):
        bar = self.row.panel.editor.workbench.scroll.verticalScrollBar()
        bar.setValue(bar.value() + self.step)
        self.drop_delta(self.pointer)

    def cancel_drag(self):
        self.timer.stop()
        self.row.panel.drop_line.hide()
        self.press = None
        self.dragging = False
        self.unsetCursor()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self.press is None:
            super().mouseReleaseEvent(event)
            return
        event.accept()
        dragging = self.dragging
        delta = self.drop_delta(event.globalPosition().toPoint()) if dragging else 0
        self.cancel_drag()
        if delta:
            self.row.panel.move(self.row, delta)
        elif not dragging and 0 <= event.position().y() < self._header_height():
            self.setChecked(not self.isChecked())

    def keyPressEvent(self, event):
        if self.press is not None and event.key() == Qt.Key_Escape:
            self.cancel_drag()
            event.accept()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event):
        if self.press is not None:
            self.cancel_drag()
        super().hideEvent(event)


class ModifierRow(WeaveForm):
    def __init__(self, panel):
        self.panel = panel
        self.group = ModifierGroup(self)
        self.group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.layout = self.group.controls
        self.captions = []
        self.enabled = QCheckBox()
        self.caption(self.enabled, "Enabled", "Etkin")
        self.layout.addWidget(self.enabled)
        self.amount = self.number("Amount", "Miktar", -1000, 1000, SIZE_DECIMALS)
        self.start = self.number("Start (%)", "Başlangıç (%)", 0, 99)
        self.end = self.number("End (%)", "Bitiş (%)", 1, 100)
        self.up, self.down, self.delete = self.buttons([
            ("Up", "Yukarı", lambda: panel.move(self, -1)),
            ("Down", "Aşağı", lambda: panel.move(self, 1)),
            ("Delete", "Sil", lambda: panel.delete_item(self)),
        ])
        for field in (self.amount, self.start, self.end):
            field.valueChanged.connect(self.change)
        self.enabled.toggled.connect(self.change)

    def bind(self, index, item, count, tr):
        self.item = item
        kind, amount, start, end, enabled = item
        self.group.setText(f"{index + 1}. {kind}")
        self.group.setToolTip("S\u0131ralamak i\u00e7in ba\u015fl\u0131\u011f\u0131 s\u00fcr\u00fckleyin" if tr else "Drag the header to reorder")
        for widget, en, turkish in self.captions:
            widget.setText(turkish if tr else en)
        self.up.setEnabled(index > 0)
        self.down.setEnabled(index < count - 1)
        low, high, _, unit = LIMITS[kind]
        self.amount.setRange(low, high)
        self.amount_unit = unit
        self.display_unit(self.panel.editor.unit)
        self.amount.setValue(amount)
        self.start.setMaximum(end - 1)
        self.end.setMinimum(start + 1)
        self.start.setValue(start)
        self.end.setValue(end)
        self.enabled.setChecked(enabled)

    def display_unit(self, unit):
        length = self.amount_unit == "mm"
        self.amount.set_scale(1000 if length and unit != "mm" else 1)
        self.amount.setSuffix(" " + (unit if length else self.amount_unit))

    def change(self):
        if not self.panel.busy and self in self.panel.modifiers:
            self.item[1:] = [self.amount.value(), self.start.value(),
                             self.end.value(), self.enabled.isChecked()]
            self.panel.apply()
