"""Regional layer distribution controls for Weave."""
import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QCheckBox, QLabel, QWidget

from core.weave_density import DEFAULT_BAND, MAX_BANDS, MODES, weights
from .weave_shape_panel import WeaveForm
from .weave_density_curve import DensityCurve


class DensityGraph(QWidget):
    """Show the combined weights at the selected azimuth and draggable band bounds."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setFixedHeight(112)
        self.drag = None
        self.setAccessibleName("Density / Z (%)")

    def x(self, value):
        return 39+(self.width()-52)*value/100

    def paintEvent(self, event):
        panel = self.panel
        bands = panel.data["bands"]
        h = np.linspace(0, 100, 501, endpoint=False)
        values = weights(h, panel.angle.value(), bands)
        peak = max(1.25, values.max())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#f8fafc"))
        if bands:
            a, b = (int(self.x(field.value())) for field in (panel.start, panel.end))
            painter.fillRect(a, 7, b-a, 79, QColor("#d9eafb"))
            painter.setPen(QPen(QColor("#5584ad"), 1))
            for x in (a, b):
                painter.drawLine(x, 7, x, 86)
                painter.setBrush(QColor("#1764ad"))
                painter.drawEllipse(QPointF(x, 86), 4, 4)
        painter.setPen(QColor("#536274"))
        painter.drawText(1, 17, f"{peak:.2g}x")
        painter.drawText(1, int(86-74/peak)+4, "1x")
        painter.drawText(34, 105, "0")
        painter.drawText(self.width()//2, 105, "Z (%)")
        painter.drawText(self.width()-36, 105, "100")
        painter.setPen(QPen(QColor("#8a97a4"), 1, Qt.DashLine))
        painter.drawLine(QPointF(39, 86-74/peak), QPointF(self.x(100), 86-74/peak))
        painter.setPen(QPen(QColor("#1764ad"), 2))
        painter.drawPolyline(QPolygonF([QPointF(self.x(z), 86-74*v/peak) for z, v in zip(h, values)]))
        painter.end()

    def mousePressEvent(self, event):
        if self.panel.data["bands"] and event.button() == Qt.LeftButton:
            self.drag = min((self.panel.start, self.panel.end),
                            key=lambda field: abs(self.x(field.value())-event.position().x()))

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.drag.setValue(100*(event.position().x()-39)/(self.width()-52))

    def mouseReleaseEvent(self, event):
        self.drag = None


class DensityPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor = editor
        self.builder = builder
        self.group = builder._make_group("Layer density")
        self.layout = self.group.layout()
        self.captions = []
        self.mode = self.combo(MODES, "Distribution", "Da\u011f\u0131l\u0131m")
        self.spline = DensityCurve(self)
        self.caption_label = QLabel()
        self.caption(self.caption_label, "Regional weights (Z)", "B\u00f6lgesel katsay\u0131lar (Z)")
        self.layout.addWidget(self.caption_label)
        self.graph = DensityGraph(self)
        self.layout.addWidget(self.graph)
        self.entry = self.combo([], "Region", "B\u00f6lge")
        self.add, self.delete = self.buttons([("+ Region", "+ B\u00f6lge", self.append), ("Delete", "Sil", self.drop)])
        self.enabled = QCheckBox()
        self.caption(self.enabled, "Enabled", "Etkin")
        self.layout.addWidget(self.enabled)
        self.start = self.number("Start Z (%)", "Ba\u015flang\u0131\u00e7 Z (%)", 0, 99)
        self.end = self.number("End Z (%)", "Biti\u015f Z (%)", 1, 100)
        self.low = self.number("Start weight", "\u0130lk katsay\u0131", .1, 10)
        self.high = self.number("End weight", "Son katsay\u0131", .1, 10)
        for field in (self.low, self.high):
            field.setSingleStep(.1)
            field.setSuffix(" x")
        self.angle = self.number("Centre (deg)", "Merkez (\u00b0)", 0, 360)
        self.width = self.number("Sector (deg)", "A\u00e7\u0131kl\u0131k (\u00b0)", 1, 360)
        self.fields = [self.start, self.end, self.low, self.high, self.angle, self.width]
        self.help = QLabel()
        self.help.setWordWrap(True)
        self.layout.addWidget(self.help)
        self.busy = True
        self.mode.currentIndexChanged.connect(self.change)
        self.entry.currentIndexChanged.connect(self.select)
        self.enabled.toggled.connect(self.change)
        for field in self.fields:
            field.valueChanged.connect(self.change)
        self.group.setChecked(False)

    def bind(self, data, tr):
        self.busy = True
        if getattr(self, "data", None) is not data:
            self.index = 0
        self.data, self.tr = data, tr
        self.spline.bind(data, tr)
        self.group.setTitle("\u00d6rg\u00fc yo\u011funlu\u011fu" if tr else "Weave density")
        for widget, en, turkish in self.captions:
            widget.setText(turkish if tr else en)
        for i, text in enumerate(("Standart", "E\u015fit aral\u0131k", "Uyarlamal\u0131") if tr else MODES):
            self.mode.setItemText(i, text)
        self.mode.setCurrentIndex(MODES.index(data["mode"]))
        self.help.setText(
            "Katman say\u0131s\u0131 sabit kal\u0131r. 1'in \u00fcst\u00fc s\u0131kla\u015ft\u0131r\u0131r, alt\u0131 seyreltir. "
            "360\u00b0 t\u00fcm \u00e7evreyi kapsar. 0\u00b0 +X, 90\u00b0 +Y y\u00f6n\u00fcd\u00fcr." if tr else
            "Layer count stays fixed. Use weights above 1 for denser regions, below 1 for sparser regions. "
            "360\u00b0 covers all sides. 0\u00b0 faces +X, 90\u00b0 faces +Y.")
        self.graph.setToolTip("Merkez a\u00e7\u0131daki katsay\u0131lar. S\u0131n\u0131rlar\u0131 s\u00fcr\u00fckleyin." if tr
                              else "Weights at the centre angle. Drag the region boundaries.")
        self.sync()

    def select(self, i):
        if not self.busy and i >= 0:
            self.index = i
            self.sync()

    def sync(self):
        self.busy = True
        bands = self.data["bands"]
        self.graph.setVisible(bool(bands))
        self.entry.parentWidget().setVisible(bool(bands))
        self.enabled.setVisible(bool(bands))
        self.help.setVisible(bool(bands))
        for field in self.fields:
            field.parentWidget().setVisible(bool(bands))
        self.entry.clear()
        self.entry.addItems([f"{i+1}   {a:g}-{b:g}%" for i, (a, b, *_) in enumerate(bands)])
        self.entry.setCurrentIndex(self.index)
        self.add.setEnabled(len(bands) < MAX_BANDS)
        for widget in (*self.fields, self.enabled, self.entry, self.delete):
            widget.setEnabled(bool(bands))
        band = bands[self.index] if bands else DEFAULT_BAND
        self.start.setMaximum(band[1]-1)
        self.end.setMinimum(band[0]+1)
        for field, value in zip(self.fields, band):
            field.setValue(value)
        self.enabled.setChecked(bool(bands) and band[-1])
        self.busy = False
        self.graph.update()

    def append(self):
        bands = self.data["bands"]
        self.index = len(bands)
        bands.append(DEFAULT_BAND.copy())
        self.sync()
        self.editor.reshape()

    def drop(self):
        self.data["bands"].pop(self.index)
        self.index = max(0, self.index-1)
        self.sync()
        self.editor.reshape()

    def change(self):
        if self.busy:
            return
        self.data["mode"] = MODES[self.mode.currentIndex()]
        if self.data["bands"]:
            self.data["bands"][self.index] = [field.value() for field in self.fields] + [self.enabled.isChecked()]
        self.sync()
        self.editor.reshape()
