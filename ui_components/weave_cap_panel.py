"""Independent end patterns for Weave shapes with planar rims."""
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QLabel, QCheckBox

from core.weave_units import MIN_SIZE_MM, SIZE_DECIMALS
from core.weave_surfaces import PATTERNS, cap_modes, cap_pattern
from .weave_pattern_controls import EN_PATTERNS, TR_PATTERNS, pattern_menu
from .weave_shape_panel import WeaveForm


class CapPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor = editor
        self.builder = builder
        self.group = builder._make_group("Surfaces")
        self.layout = self.group.layout()
        self.captions = []
        self.bottom = self.combo([], "Bottom", "Alt y\u00fczey")
        self.top = self.combo([], "Top", "\u00dcst y\u00fczey")
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.layout.addWidget(self.hint)
        self.side = self.combo([], "Density", "Yo\u011funluk")
        self.link = QCheckBox()
        self.body = QCheckBox()
        for control in (self.link, self.body):
            self.layout.addWidget(control)
        self.a = self.number("Around", "\u00c7evresel b\u00f6lme", 3, 2**31-1, 0)
        self.b = self.number("Radial", "Radyal b\u00f6lme", 2, 2**31-1, 0)
        self.hole = self.number("Bore dia. (mm)", "Bo\u015fluk \u00e7ap\u0131 (mm)", 0, 10000-MIN_SIZE_MM, SIZE_DECIMALS)
        self.side.currentIndexChanged.connect(self.sync)
        self.link.toggled.connect(self.update_spacing)
        self.body.toggled.connect(self.update_spacing)
        for field in (self.a, self.b, self.hole):
            field.valueChanged.connect(lambda _: self.update_spacing(edit=True))
        for combo in (self.bottom, self.top):
            combo.currentIndexChanged.connect(self.change)

    def bind(self, tr):
        e = self.editor
        self.group.setTitle("Y\u00fczeyler" if tr else "Surfaces")
        self.group.setVisible(bool(e.caps))
        names = dict(zip(PATTERNS, TR_PATTERNS if tr else EN_PATTERNS))
        names.update(Open="A\u00e7\u0131k" if tr else "Open", Radial="Radyal" if tr else "Radial")
        default = cap_pattern(e.shape, e.network_args[-1], "Auto")
        names["Auto"] = "Otomatik" if tr else "Auto"
        for label, en, turkish in self.captions:
            label.setText(turkish if tr else en)
        for side, combo in enumerate((self.bottom, self.top)):
            combo.parentWidget().setVisible(side < len(e.caps))
            with QSignalBlocker(combo):
                combo.clear()
                if side < len(e.caps):
                    for mode in pattern_menu(cap_modes(e.shape), e.caps[side]):
                        combo.addItem(names[mode], mode)
                    combo.setCurrentIndex(combo.findData(e.caps[side]))
        if "Auto" in e.caps:
            hint = (f"Otomatik se\u00e7im: {names[default]}" if tr else f"Automatic choice: {names[default]}")
        else:
            hint = ("Her y\u00fczey i\u00e7in A\u00e7\u0131k veya bir tel deseni se\u00e7in."
                    if tr else "Choose Open or a strand pattern for each end.")
        self.hint.setText(hint)
        self.tr = tr
        self.link.setText("Alt ve \u00fcst yo\u011funlu\u011fu e\u015fitle" if tr else "Match bottom and top density")
        self.body.setText("G\u00f6vde yo\u011funlu\u011funu kullan" if tr else "Use body density")
        self.hole.setToolTip("Kesit profili uygulanmadan \u00f6nceki \u00e7ap" if tr else "Diameter before section scaling")
        active = [i for i, mode in enumerate(e.caps) if cap_pattern(e.shape, e.network_args[-1], mode) != "Open"]
        with QSignalBlocker(self.side):
            previous = self.side.currentData()
            self.side.clear()
            for i in active:
                self.side.addItem(self.captions[i][0].text(), i)
            if previous in active:
                self.side.setCurrentIndex(self.side.findData(previous))
        self.side.parentWidget().setVisible(len(active) == 2)
        self.link.setVisible(len(active) == 2 or (bool(active) and e.spacing["linked"]))
        self.body.setVisible(bool(active))
        self.sync()

    def sync(self):
        e = self.editor
        index = self.side.currentData()
        box = e.shape in ("Cube", "Box")
        for field in (self.a, self.b, self.hole):
            field.parentWidget().setVisible(index is not None and (field != self.hole or not box))
        if index is None:
            return
        if box:
            self.a.caption.setText("X b\u00f6lme" if self.tr else "X divisions")
            self.b.caption.setText("Y b\u00f6lme" if self.tr else "Y divisions")
        body, a, b, hole = e.spacing["rows"][index]
        if body:
            a, b = e.network_args[2][:2]
            if not box and not hole:
                # The original automatic cap is a fan or a single woven annulus.
                self.b.parentWidget().hide()
        for control, value in ((self.link, e.spacing["linked"]), (self.body, body)):
            with QSignalBlocker(control):
                control.setChecked(value)
        for control, value in ((self.a, a), (self.b, b), (self.hole, hole)):
            with QSignalBlocker(control):
                if control == self.hole:
                    control.setMaximum(max(0, round(e.network_args[1][0]-MIN_SIZE_MM, SIZE_DECIMALS)))
                control.setValue(value)
                control.setEnabled(not body or control == self.hole)

    def update_spacing(self, checked=False, *, edit=False):
        e = self.editor
        index = self.side.currentData()
        if index is None:
            return
        row = e.spacing["rows"][index]
        if edit and not self.body.isChecked():
            if not e.fits_memory(e.shape, e.network_args[2], layout=[(self.a.value(), self.b.value())]*2):
                self.sync()
                e.memory_warning()
                return
        row[0] = self.body.isChecked()
        if not row[0] and edit:
            row[1:3] = [int(self.a.value()), int(self.b.value())]
        row[3] = self.hole.value()
        e.spacing["linked"] = self.link.isChecked()
        if e.spacing["linked"]:
            e.spacing["rows"][1-index] = row.copy()
        e.rebuild()

    def change(self):
        e = self.editor
        e.cap_settings[e.shape] = tuple(c.currentData() for c in (self.bottom, self.top)[:len(e.caps)])
        e.rebuild()
