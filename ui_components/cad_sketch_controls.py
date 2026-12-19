"""Constraint and edge controls shared by the sketch editor modes."""

from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout, QWidget,
)

from services.cad_constraints import RULES, SEGMENTS, solve
from .form_controls import with_stepper_unit


class ConstraintBar(QWidget):
    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        t = dialog.label
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.kind = QComboBox()
        names = ("Yatay", "Dikey", "Mesafe", "Delta X", "Delta Y", "Sabitle",
                 "Paralel", "Dik", "E\u015fit uzunluk")
        for key, tr in zip(RULES, names):
            self.kind.addItem(t(key, tr), key)
        self.kind.setAccessibleName(t("Constraint", "K\u0131s\u0131t"))
        row.addWidget(self.kind)
        self.a, self.b, self.c, self.d = (QSpinBox() for _ in range(4))
        self.extra = QWidget()
        second = QHBoxLayout(self.extra)
        second.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.extra)
        second.addWidget(QLabel(t("Second segment", "\u0130kinci do\u011fru par\u00e7as\u0131")))
        for letter, spin in zip("ABCD", (self.a, self.b, self.c, self.d)):
            spin.setFixedWidth(62)
            spin.setRange(1, 1)
            spin.setAccessibleName(letter)
            target = row if letter in "AB" else second
            target.addWidget(QLabel(letter))
            target.addWidget(spin)
        second.addStretch()
        self.value = QDoubleSpinBox()
        self.value.setDecimals(3)
        self.value.setRange(-200000, 200000)
        self.value.setValue(10)
        self.value.setAccessibleName(t("Dimension", "\u00d6l\u00e7\u00fc"))
        row.addWidget(with_stepper_unit(self.value, "mm"))
        dialog.button(row, t("Constrain", "K\u0131s\u0131tla"), self.add)
        row.addStretch()
        saved = QHBoxLayout()
        layout.addLayout(saved)
        saved.addWidget(QLabel(t("Constraints", "K\u0131s\u0131tlar")))
        self.listing = QComboBox()
        self.listing.setAccessibleName(t("Constraints", "K\u0131s\u0131tlar"))
        self.listing.setProperty("keepFormWidth", True)
        self.listing.setMinimumWidth(170)
        saved.addWidget(self.listing, 1)
        dialog.button(saved, t("Remove constraint", "K\u0131s\u0131t\u0131 sil"), self.remove)
        self.kind.currentIndexChanged.connect(self.changed)
        self.changed()

    def changed(self):
        kind = self.kind.currentData()
        self.extra.setVisible(kind in SEGMENTS)
        self.b.setEnabled(kind != "Fixed")
        self.value.setEnabled(kind in ("Delta X", "Delta Y", "Distance"))

    def sync(self, points, rules):
        self.rules = rules
        count = len(points)
        if count != self.b.maximum():
            for spin in (self.a, self.b, self.c, self.d):
                spin.setMaximum(max(1, count))
            self.c.setValue(1)
            self.d.setValue(min(2, max(1, count)))
            self.a.setValue(max(1, count-1))
            self.b.setValue(max(1, count))
        self.listing.clear()
        for kind, a, b, x, y in rules:
            name = self.kind.itemText(RULES.index(kind))
            text = f"{name}   {a+1} - {b+1}"
            if kind in SEGMENTS:
                text += f"   /   {x+1} - {y+1}"
            elif kind == "Fixed":
                text = f"{name}   {a+1}   ({x:g}, {y:g})"
            elif kind not in ("Horizontal", "Vertical"):
                text += f"   {x:g} mm"
            self.listing.addItem(text)
        self.listing.setCurrentIndex(len(rules)-1)

    def add(self):
        points = self.dialog.pad.points
        kind = self.kind.currentData()
        a, b = self.a.value()-1, self.b.value()-1
        x, y = self.value.value(), 0
        if kind in SEGMENTS:
            x, y = self.c.value()-1, self.d.value()-1
        elif kind == "Fixed" and points:
            b = a
            x, y = points[a]
        elif kind in ("Horizontal", "Vertical"):
            x = 0
        rule = (kind, a, b, x, y)
        if rule in self.rules:
            return
        try:
            points[:] = solve(points, self.rules+[rule])
        except ValueError as exc:
            self.dialog.hint.setText(str(exc))
            return
        self.rules.append(rule)
        self.dialog.sync()

    def remove(self):
        i = self.listing.currentIndex()
        if i >= 0:
            self.rules.pop(i)
            self.dialog.sync()


class EdgeBar(QWidget):
    def __init__(self, dialog):
        super().__init__()
        t = dialog.label
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        row.addWidget(self.label)
        self.size_box = QDoubleSpinBox()
        self.size_box.setDecimals(3)
        self.size_box.setRange(.001, 100000)
        self.size_box.setValue(1)
        self.label.setBuddy(self.size_box)
        row.addWidget(with_stepper_unit(self.size_box, "mm"))
        dialog.button(row, t("All edges", "T\u00fcm kenarlar"), dialog.all_edges)
        dialog.button(row, t("Clear", "Temizle"), dialog.clear_edges)
        row.addStretch()
