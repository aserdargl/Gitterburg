"""Per-section editing of the ordered Loft sections and reusable Sweep paths."""

from dataclasses import dataclass, field

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QWidget

from services.cad_sketch import LoftSection


@dataclass
class SectionDraft:
    height: float = 20
    profile: str = "Rectangle"
    tilt_u: float = 0
    tilt_v: float = 0
    points: list = field(default_factory=list)
    rules: list = field(default_factory=list)

    def freeze(self):
        return LoftSection(**vars(self))


class SectionControls:
    def build_sections(self, left):
        t = self.label
        self.drafts = [SectionDraft()]
        self.section_index = 0
        self.tilt_u = self.number(t("Tilt U", "U e\u011fimi"), 0, -180, 180, "deg")
        self.tilt_v = self.number(t("Tilt V", "V e\u011fimi"), 0, -180, 180, "deg")
        self.path_kind = self.combo(t("Path type", "Yol tipi"), ["Polyline", "Spline"],
                                    ["K\u0131r\u0131k \u00e7izgi", "Spline"])
        self.section_tools = QWidget()
        row = QHBoxLayout(self.section_tools)
        row.setContentsMargins(0, 0, 0, 0)
        self.button(row, t("+ Section", "+ Kesit"), self.add_section)
        self.button(row, t("Remove section", "Kesiti sil"), self.remove_section)
        left.addWidget(self.section_tools)
        self.path_kind.currentIndexChanged.connect(self.path_changed)
        self.tilt_u.valueChanged.connect(self.sketch)
        self.tilt_v.valueChanged.connect(self.sketch)

    def path_changed(self, index):
        if index >= 2:
            source = self.features[self.path_kind.itemData(index)]
            x0, y0 = source.points[0]
            self.path_points[:] = [(x-x0, y-y0) for x, y in source.points[1:]]
            with QSignalBlocker(self.path_kind):
                self.path_kind.setCurrentIndex(1)
            self.target.setCurrentIndex(1)
        self.sync()

    def refresh_paths(self):
        with QSignalBlocker(self.path_kind):
            while self.path_kind.count() > 2:
                self.path_kind.removeItem(2)
            for index, feature in enumerate(self.features):
                if feature.operation == "Open spline":
                    self.path_kind.addItem(f"Spline #{index+1}", index)

    def store_section(self):
        d = self.drafts[self.section_index]
        d.height = self.depth.value()
        d.tilt_u, d.tilt_v = self.tilt_u.value(), self.tilt_v.value()
        d.profile = self.end_profile.currentData()

    def use_section(self, index):
        self.section_index = index
        d = self.drafts[index]
        self.end_points, self.end_rules = d.points, d.rules
        for spin, value in ((self.depth, d.height), (self.tilt_u, d.tilt_u), (self.tilt_v, d.tilt_v)):
            with QSignalBlocker(spin):
                spin.setValue(value)
        with QSignalBlocker(self.end_profile):
            self.end_profile.setCurrentIndex(self.end_profile.findData(d.profile))

    def sync_sections(self, loft):
        with QSignalBlocker(self.target):
            count = len(self.drafts)+1 if loft else 2
            while self.target.count() > count:
                self.target.removeItem(self.target.count()-1)
            while self.target.count() < count:
                self.target.addItem("")
            self.target.setItemText(0, self.label("Section 1", "Kesit 1") if loft else self.label("Profile", "Profil"))
            if loft:
                for i in range(1, count):
                    self.target.setItemText(i, self.label("Section ", "Kesit ")+str(i+1))
            else:
                self.target.setItemText(1, self.label("Path", "Yol"))
        index = max(0, self.target.currentIndex()-1) if loft else 0
        if index != self.section_index:
            self.store_section()
            self.use_section(index)
        self.section_tools.setVisible(loft)
        for spin in (self.tilt_u, self.tilt_v):
            self.form.setRowVisible(spin.parentWidget(), loft and self.target.currentIndex() > 0)

    def add_section(self):
        self.store_section()
        last = self.drafts[-1]
        self.drafts.append(SectionDraft(last.height + (20 if last.height >= 0 else -20), last.profile))
        self.sync_sections(True)
        self.target.setCurrentIndex(len(self.drafts))

    def remove_section(self):
        index = self.target.currentIndex()
        if index < 1 or len(self.drafts) == 1:
            self.hint.setText(self.label("Keep at least two sections.", "En az iki kesit gereklidir."))
            return
        self.store_section()
        self.drafts.pop(index-1)
        self.use_section(0)
        with QSignalBlocker(self.target):
            self.target.setCurrentIndex(min(index, len(self.drafts)))
        self.sync()

    def reset_sections(self, feature=None):
        with QSignalBlocker(self.target):
            self.target.setCurrentIndex(0)
        if feature:
            self.drafts = [SectionDraft(feature.depth, feature.end_profile, *feature.end_angles,
                                        list(feature.end_points), list(feature.end_rules))]
            self.drafts.extend(SectionDraft(f.height, f.profile, f.tilt_u, f.tilt_v,
                                            list(f.points), list(f.rules)) for f in feature.sections)
        else:
            self.drafts = [SectionDraft(self.drafts[0].height, self.drafts[0].profile)]
        self.use_section(0)
