"""Dimensions for parametric shapes and repeating over/under tiles."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGridLayout, QLabel, QToolButton, QWidget

from core.weave_surfaces import DEFAULT_TILE, INTERLACED, PATTERNS, SHAPES
from .weave_shape_panel import WeaveForm
from .form_controls import KEEP_FORM_WIDTH

TR_SHAPES = ("K\u00fcre", "Silindir", "K\u00fcp", "Prizma", "Torus", "Koni", "Kaps\u00fcl",
             "Hiperboloit", "S\u00fcperelipsoit", "Spline y\u00fczey", "Sarma")
TR_PATTERNS = ("Izgara", "\u00c7apraz", "D\u00fc\u011f\u00fcmler", "\u00dcstten/alttan", "Dimi", "Sepet", "Zikzak",
               "Sa\u011f sarmal", "Sol sarmal", "\u00dc\u00e7gen", "\u00d6zel", "\u00dcstten/alttan", "Uyarlamal\u0131 Sarmal")
EN_PATTERNS = tuple({"Woven": "Over/under", "Reverse Woven": "Over/under"}.get(p, p) for p in PATTERNS)


# A single menu slot represents both saved crossing phases. Never renumber PATTERNS.
OVER_UNDER = "Reverse Woven"
WOVEN_SLOT = PATTERNS.index("Woven")
MENU_PATTERNS = tuple(p for p in PATTERNS if p != OVER_UNDER)


def pattern_menu(modes, selected):
    phase = "Woven" if selected == "Woven" else OVER_UNDER
    return tuple(phase if p == "Woven" else p for p in modes if p != OVER_UNDER)


def size_pattern_menu(combo):
    combo.setProperty(KEEP_FORM_WIDTH, True)
    combo.setMaxVisibleItems(combo.count())
    width = max(combo.fontMetrics().horizontalAdvance(text) for text in (*TR_PATTERNS, *EN_PATTERNS))
    combo.setFixedWidth(max(158, width + 36))


def select_pattern(combo, pattern):
    modes = pattern_menu(PATTERNS, pattern)
    combo.setItemData(WOVEN_SLOT, modes[WOVEN_SLOT])
    combo.setCurrentIndex(modes.index(pattern))


def crossing_icon(forward):
    pixmap = QPixmap(26, 26)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    a, b = (22, 4) if forward else (4, 22)
    painter.setPen(QPen(QColor("#6a879d"), 3))
    painter.drawLine(4, b, 22, a)
    painter.setPen(QPen(QColor("#ffffff"), 7))
    painter.drawLine(4, a, 22, b)
    painter.setPen(QPen(QColor("#165d99" if forward else "#ae5019"), 3))
    painter.drawLine(4, a, 22, b)
    painter.end()
    return QIcon(pixmap)


class PatternControls(WeaveForm):
    def __init__(self, editor):
        self.editor = editor
        self.layout = editor.grid.layout()
        self.captions = []
        self.exponent = self.number("Exponent", "\u00dcs", .2, 2)
        self.exponent.setSingleStep(.05)
        self.waist = self.number("Waist (%)", "Bel (%)", 5, 100)
        self.lift = self.number("Lift (% pitch)", "Ge\u00e7i\u015f (% ad\u0131m)", 1, 40)
        for field in (self.exponent, self.waist, self.lift):
            field.valueChanged.connect(self.changed)
        self.tile = QWidget()
        layout = QGridLayout(self.tile)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.icons = [crossing_icon(False), crossing_icon(True)]
        self.cells = []
        for i in range(16):
            button = QToolButton()
            button.setCheckable(True)
            button.setFixedSize(34, 32)
            button.setIconSize(self.icons[0].actualSize(button.size()))
            button.clicked.connect(self.changed)
            layout.addWidget(button, 3-i//4, i%4)
            self.cells.append(button)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint, 0, 4, 4, 1)
        layout.setColumnStretch(4, 1)
        self.layout.addWidget(self.tile)

    def bind(self, tr):
        e = self.editor
        self.tr = tr
        shape = e.shape
        pattern = e.network_args[-1]
        labels = dict(zip(PATTERNS, TR_PATTERNS if tr else EN_PATTERNS))
        for i, name in enumerate(TR_SHAPES if tr else SHAPES):
            e.fields[0].setItemText(i, name)
        size_pattern_menu(e.fields[1])
        for i, mode in enumerate(MENU_PATTERNS):
            e.fields[1].setItemText(i, labels[mode])
        for label, en, turkish in self.captions:
            label.setText(turkish if tr else en)
        self.exponent.parentWidget().setVisible(shape == "Superellipsoid")
        self.waist.parentWidget().setVisible(shape == "Hyperboloid")
        self.lift.parentWidget().setVisible(pattern in INTERLACED or any(m in INTERLACED for m in e.caps))
        self.tile.setVisible(pattern == "Custom")
        self.hint.setText("4 \u00d7 4 motif\n\u00dcstten ge\u00e7en teli de\u011fi\u015ftirmek i\u00e7in t\u0131klay\u0131n." if tr else
                          "4 x 4 repeat\nClick a cell to swap the upper strand.")
        self.busy = True
        self.exponent.setValue(e.options["exponent"])
        self.waist.setValue(e.options["waist"])
        self.lift.setValue(e.options["lift"])
        for cell, state in zip(self.cells, e.options["tile"]):
            cell.setChecked(bool(state))
        self.busy = False
        self.update_icons()

    def update_icons(self):
        for i, button in enumerate(self.cells):
            button.setIcon(self.icons[int(button.isChecked())])
            label = "Ge\u00e7i\u015f" if self.tr else "Crossing"
            button.setAccessibleName(f"{label} {i%4+1}, {i//4+1}")

    def changed(self):
        if self.busy:
            return
        self.editor.options.update(waist=self.waist.value(), exponent=self.exponent.value(),
                                   lift=self.lift.value(), tile=[int(c.isChecked()) for c in self.cells])
        self.update_icons()
        self.editor.reshape()


def checked_options(data):
    values = dict(waist=55, exponent=.65, lift=9, tile=DEFAULT_TILE.copy())
    for name, low, high in (("waist", 5, 100), ("exponent", .2, 2), ("lift", 1, 40)):
        value = data.get(name, values[name])
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError
        values[name] = value
    tile = data.get("tile", values["tile"])
    if not isinstance(tile, list) or len(tile) != 16 or any(type(v) is not int or v not in (0, 1) for v in tile):
        raise ValueError
    values["tile"] = tile.copy()
    return values
