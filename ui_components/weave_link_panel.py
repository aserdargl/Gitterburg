"""Pattern crossing controls and post-deformation network diagnostics."""
import numpy as np
from core.weave_units import MIN_SIZE_MM, SIZE_DECIMALS
from PySide6.QtCore import QSignalBlocker, Qt, QPointF
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QLabel, QCheckBox

from core.weave_links import MODES, checked, crossings, merge, inspect_graph
from core.weave_surfaces import HELICAL
from .weave_shape_panel import WeaveForm


class LinkPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor, self.builder = editor, builder
        self.group = builder._make_group("Connections")
        self.layout = self.group.layout()
        self.captions = []
        self.mode = self.combo(MODES, "Mode", "Mod")
        self.diameter = self.number("Weld dia. (mm)", "Kaynak \u00e7ap\u0131 (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.tolerance = self.number("Merge within (mm)", "Birle\u015ftir (mm)", 0, 10000, SIZE_DECIMALS)
        self.show, self.issues = QCheckBox(), QCheckBox()
        for control in (self.show, self.issues):
            self.layout.addWidget(control)
            control.toggled.connect(self.change)
        self.caption(self.show, "Show crossings", "Kesi\u015fimleri g\u00f6ster")
        self.caption(self.issues, "Highlight loose nodes and parts", "Kopuk d\u00fc\u011f\u00fcm ve par\u00e7alar\u0131 g\u00f6ster")
        self.all, self.none = self.buttons([("Join all", "T\u00fcm\u00fcn\u00fc ba\u011fla", lambda: self.select(True)),
                                           ("Clear", "Temizle", lambda: self.select(False))])
        self.info, self.hint = QLabel(), QLabel()
        for label in (self.info, self.hint):
            label.setWordWrap(True)
            self.layout.addWidget(label)
        self.mode.currentIndexChanged.connect(self.change)
        self.tolerance.valueChanged.connect(self.change)
        self.diameter.valueChanged.connect(self.change)
        self.group.toggled.connect(lambda _: editor.view.update() if hasattr(editor, "view") else None)
        self.markers = {}

    def restore(self, values):
        self.data = checked(values)
        for name, control in (("mode", self.mode), ("diameter", self.diameter), ("tolerance", self.tolerance),
                              ("show", self.show), ("issues", self.issues)):
            with QSignalBlocker(control):
                if name == "mode":
                    control.setCurrentIndex(MODES.index(self.data[name]))
                elif isinstance(control, QCheckBox):
                    control.setChecked(self.data[name])
                else:
                    control.setValue(self.data[name])

    @property
    def active(self):
        return "links" not in self.editor.inactive

    @property
    def scope(self):
        return repr(self.editor.key)

    def language(self, tr):
        self.tr = tr
        self.group.setTitle("Ba\u011flant\u0131lar" if tr else "Connections")
        for label, en, turkish in self.captions:
            label.setText(turkish if tr else en)
        names = ("Serbest", "Birle\u015fik", "Temasl\u0131", "Kaynakl\u0131", "Se\u00e7imli") if tr else MODES
        for i, name in enumerate(names):
            self.mode.setItemText(i, name)
        self.tolerance.setToolTip("0 = kapal\u0131. Yak\u0131n d\u00fc\u011f\u00fcmleri 3B uzakl\u0131kla birle\u015ftirir."
                                  if tr else "0 disables merging. Uses 3D distance between nodes.")
        self.issues.setToolTip("K\u0131rm\u0131z\u0131: bo\u015fta. Turuncu: serbest u\u00e7. Mor: ayr\u0131 par\u00e7a."
                               if tr else "Red: isolated. Orange: loose end. Purple: separate part.")
        self.options()

    def options(self):
        mode = self.data["mode"]
        self.all.parentWidget().setVisible(mode == "Selective")
        self.diameter.parentWidget().setVisible(mode == "Welded")
        self.show.setEnabled(mode != "Selective")
        with QSignalBlocker(self.show):
            self.show.setChecked(self.data["show"] or mode == "Selective")
        hints = {
            "Free": ("Original strand paths. No new junctions.", "Orijinal tel yollar\u0131 korunur."),
            "Joined": ("Four branches share one node.", "D\u00f6rt kol ortak d\u00fc\u011f\u00fcmde bulu\u015fur."),
            "Contact": ("Nominal touching at the crossing, separate nodes. Solid union may fuse strands.",
                        "Ge\u00e7i\u015fte nominal temas, ayr\u0131 teller. Kat\u0131 modelde teller birle\u015febilir."),
            "Welded": ("Spherical welds require Joint dia. above zero in Weave.",
                       "K\u00fcresel kaynak i\u00e7in \u00d6rg\u00fc panelinde eklem \u00e7ap\u0131 s\u0131f\u0131rdan b\u00fcy\u00fck olmal\u0131d\u0131r."),
            "Selective": ("Click a crossing to join or release it. Green means joined.",
                          "Ba\u011flamak veya ay\u0131rmak i\u00e7in kesi\u015fime t\u0131klay\u0131n. Ye\u015fil noktalar ba\u011fl\u0131d\u0131r.")}
        self.hint.setText(hints[mode][int(self.tr)])

    def change(self):
        self.data.update(mode=MODES[self.mode.currentIndex()], diameter=self.diameter.value(),
                         tolerance=self.tolerance.value(), issues=self.issues.isChecked())
        if self.show.isEnabled():
            self.data["show"] = self.show.isChecked()
        self.options()
        self.editor.clear()

    def select(self, all_points):
        self.data["picks"][self.scope] = sorted(self.markers) if all_points else []
        self.editor.clear()

    def resolve(self):
        e = self.editor
        mode = self.data["mode"] if self.active else "Free"
        picks = set(self.data["picks"].get(self.scope, []))
        e.nodes, e.edges, e.woven, self.markers, self.parents = crossings(
            e.nodes, e.edges, e.woven, e.pairs, mode, picks, e.solid.settings(),
            adaptive=e.network_args[-1] == HELICAL)
        first = len(e.original)
        self.welds = e.nodes[first:] if mode == "Welded" else None
        tolerance = self.data["tolerance"] if self.active else 0
        before = e.edges
        e.nodes, e.edges, e.woven, self.ids = merge(e.nodes, e.edges, e.woven, tolerance)
        if tolerance:
            original_parents = self.parents.copy()
            for key in sorted(before, reverse=True):
                mapped = tuple(sorted(self.ids[list(key)]))
                if mapped in e.edges:
                    self.parents[mapped] = original_parents.get(key, key)
            if self.welds is not None:
                self.welds = e.nodes[first:]
            for path in list(e.curves):
                remapped = tuple(dict.fromkeys(int(self.ids[i]) for i in path))
                if len(remapped) < 2:
                    del e.curves[path]
                elif remapped != path:
                    e.curves[path] = e.strand(remapped, e.path_bows[path])
        self.isolated, self.tips, self.detached, count = inspect_graph(self.ids, e.edges, e.curves)
        joined = sum(flag for _, flag in self.markers.values())
        self.merged = int(np.count_nonzero(self.ids != np.arange(len(self.ids))))
        self.info.setText(
            (f"Ba\u011fl\u0131 kesi\u015fim {joined}/{len(self.markers)}   \u00b7   Par\u00e7a {count}\n"
             f"Bo\u015fta {len(self.isolated)}   \u00b7   Serbest u\u00e7 {len(self.tips)}   \u00b7   Birle\u015fen {self.merged}")
            if self.tr else
            (f"Joined {joined}/{len(self.markers)}   \u00b7   Parts {count}\n"
             f"Isolated {len(self.isolated)}   \u00b7   Ends {len(self.tips)}   \u00b7   Merged {self.merged}"))

    def editing(self):
        return self.active and self.group.isVisible() and self.group.isChecked() and self.data["mode"] == "Selective"

    def projected(self):
        if not self.markers:
            return []
        points = self.editor.view.project(np.array([v[0] for v in self.markers.values()]))
        return sorted(zip(self.markers, points), key=lambda item: item[1][2])

    def click(self, pos):
        if not self.editing():
            return False
        candidates = [((x-pos.x())**2+(y-pos.y())**2, -z, i) for i, (x, y, z) in self.projected()]
        if not candidates or min(candidates)[0] > 64:
            return False
        _, _, i = min(candidates)
        picks = set(self.data["picks"].get(self.scope, []))
        self.data["picks"][self.scope] = sorted(picks ^ {i})
        self.editor.clear()
        return True

    def draw(self, painter, xyz):
        if not self.active:
            return
        painter.save()
        if self.data["show"] or self.editing():
            painter.setPen(QPen(Qt.white, 1))
            for i, (x, y, z) in self.projected():
                painter.setOpacity(1 if z >= 0 else .5)
                painter.setBrush(QColor("#15803d" if self.markers[i][1] else "#d97706"))
                painter.drawEllipse(QPointF(x, y), 5, 5)
        painter.setOpacity(1)
        if self.data["issues"]:
            for indices, color in ((self.detached, "#9333ea"), (self.tips, "#ea580c"), (self.isolated, "#dc2626")):
                painter.setPen(QPen(QColor(color), 9, Qt.SolidLine, Qt.RoundCap))
                for i in indices:
                    painter.drawPoint(QPointF(*xyz[i, :2]))
        painter.restore()
