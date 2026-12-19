"""Sketch editor for Region Studio."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtWidgets import (
    QComboBox, QScrollArea, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
    QListWidget, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from services.cad_sketch import Feature, PLANES, PROFILES, apply_feature, projected_edges, volume
from services.cad_constraints import solve, without_point
from services.cad_detail import DRESS, spline_outline
from .cad_sketch_sections import SectionControls
from .command_bar_constants import INSPECTOR_DEFAULT_WIDTH
from .cad_sketch_controls import ConstraintBar, EdgeBar
from services.file_dialog_history import get_open_file_name, get_save_file_name
from .cad_sketch_view import SketchPad, SolidView
from .form_controls import with_stepper_unit
from .message_dialogs import show_question_box
from .workbench_styles import command_button_style


class SketchEditor(SectionControls, QWidget):
    finished = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CadSketchEditor")
        self.step_path = None
        self.features = []
        self.bodies = []
        self.editing = None
        self.reference_key = None
        self.profile_points = []
        self.end_points = []
        self.rules, self.end_rules = [], []
        self.edges = set()
        self.path_points = []
        self.tr_mode = getattr(parent, "current_language", "") == "TR"
        t = self.label
        layout = QVBoxLayout(self)
        middle = QHBoxLayout()
        layout.addLayout(middle, 1)
        panel = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(getattr(parent, "input_panel_width_px", INSPECTOR_DEFAULT_WIDTH))
        scroll.setWidget(panel)
        middle.addWidget(scroll)
        left = QVBoxLayout(panel)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(5)
        self.form = QFormLayout()
        self.form.setVerticalSpacing(5)
        left.addLayout(self.form)
        self.plane = self.combo(t("Plane", "D\u00fczlem"), PLANES)
        self.offset = self.number(t("Offset", "Ofset"), 0)
        names = ["Dikd\u00f6rtgen", "Daire", "\u00c7okgen", "Spline"]
        self.operation = self.combo(t("Feature", "\u0130\u015flem"),
                                    ["Extrude", "Sweep", "Revolve", "Loft", *DRESS, "Open spline"],
                                    ["Extrude", "Sweep", "Revolve", "Loft", *DRESS, "A\u00e7\u0131k spline"])
        self.profile = self.combo(t("Profile", "Profil"), PROFILES, names)
        self.end_profile = self.combo(t("End profile", "Son profil"), PROFILES, names)
        self.mode = self.combo(t("Result", "Sonu\u00e7"), ["Join", "Cut"], ["Birle\u015ftir", "Kes"])
        self.depth = self.number(t("Depth", "Derinlik"), 20)
        self.angle = self.number(t("Angle", "A\u00e7\u0131"), 360, .001, 360, "deg")
        self.snap = self.combo(t("Snap", "Yakalama"), ["Auto", "Grid", "Geometry", "Off"],
                               ["Otomatik", "Izgara", "Geometri", "Kapal\u0131"])
        self.grid = self.number(t("Grid", "Izgara"), 1, .001, 1000)
        self.grid.valueChanged.connect(self.set_grid)
        self.target = self.combo(t("Sketch", "\u00c7izim"), ["Profile", "Path"], ["Profil", "Yol"])
        self.build_sections(left)
        self.use_section(0)
        self.coord_panel = QWidget()
        coords = QHBoxLayout(self.coord_panel)
        coords.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.coord_panel)
        self.xy = []
        for axis in "XY":
            name = QLabel(axis)
            spin = QDoubleSpinBox()
            spin.setRange(-100000, 100000)
            spin.setDecimals(3)
            name.setBuddy(spin)
            coords.addWidget(name)
            coords.addWidget(spin)
            self.xy.append((name, spin))
        self.button(coords, "+", self.insert, tooltip=t("Add point", "Nokta ekle"))
        self.points = QListWidget()
        self.points.setAccessibleName(t("Coordinates", "Koordinatlar"))
        self.points.setMinimumHeight(50)
        self.points.currentRowChanged.connect(self.select)
        left.addWidget(self.points, 1)
        self.edit_panel = QWidget()
        edit = QHBoxLayout(self.edit_panel)
        edit.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.edit_panel)
        self.button(edit, t("Update", "G\u00fcncelle"), self.replace)
        self.button(edit, t("Remove", "Sil"), self.remove)
        self.button(edit, t("Clear", "Temizle"), self.clear)
        left.addWidget(QLabel(t("Feature history", "\u0130\u015flem ge\u00e7mi\u015fi")))
        self.history = QListWidget()
        self.history.setMinimumHeight(50)
        self.history.setAccessibleName(t("Feature history", "\u0130\u015flem ge\u00e7mi\u015fi"))
        self.history.itemActivated.connect(self.edit_selected)
        left.addWidget(self.history, 1)
        actions = QHBoxLayout()
        left.addLayout(actions)
        self.button(actions, t("Edit", "D\u00fczenle"), self.edit_selected)
        self.button(actions, t("Undo last feature", "Son i\u015flemi geri al"), self.undo)
        right = QVBoxLayout()
        middle.addLayout(right, 1)
        tools = QHBoxLayout()
        right.addLayout(tools)
        self.button(tools, "Sketch", self.sketch)
        self.button(tools, t("Fit", "S\u0131\u011fd\u0131r"), self.fit)
        self.button(tools, t("3D preview", "3B \u00f6nizleme"), self.preview)
        tools.addStretch()
        self.button(tools, t("New part", "Yeni par\u00e7a"), self.reset_part)
        self.button(tools, t("Open", "A\u00e7"), self.load)
        self.button(tools, t("Save design", "Tasar\u0131m\u0131 kaydet"), self.save)
        self.constraints = ConstraintBar(self)
        self.edge_bar = EdgeBar(self)
        right.addWidget(self.constraints)
        right.addWidget(self.edge_bar)
        self.stack = QStackedWidget()
        self.pad = SketchPad()
        self.snap.currentIndexChanged.connect(self.sync)
        self.centers = []
        self.pad.picked.connect(self.add)
        self.pad.undo.connect(self.pop)
        self.view = SolidView()
        self.view.edge_picked.connect(self.toggle_edge)
        self.points.itemClicked.connect(self.edge_item)
        self.points.itemActivated.connect(self.activate_edge)
        self.edge_bar.size_box.valueChanged.connect(self.edge_resize)
        self.stack.addWidget(self.pad)
        self.stack.addWidget(self.view)
        right.addWidget(self.stack, 1)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(40)
        right.addWidget(self.hint)
        bottom = QHBoxLayout()
        layout.addLayout(bottom)
        self.button(bottom, t("Apply feature", "\u0130\u015flemi uygula"), self.commit, "primary")
        self.button(bottom, t("New sketch", "Yeni \u00e7izim"), self.start_sketch)
        bottom.addStretch()
        self.button(bottom, t("Save STEP + add to Studio", "STEP kaydet ve Studio'ya ekle"), self.export)
        self.button(bottom, t("Back to Studio", "Studio'ya d\u00f6n"), lambda: self.finished.emit(""))
        for combo in (self.plane, self.profile, self.end_profile, self.operation, self.target, self.mode):
            combo.currentIndexChanged.connect(self.sync)
        for spin in (self.depth, self.offset, self.angle):
            spin.valueChanged.connect(self.sketch)
        self.sync()

    def label(self, en, tr):
        return tr if self.tr_mode else en

    def button(self, row, text, callback, role="neutral", tooltip=None):
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setFixedHeight(28)
        button.setMinimumWidth(28 if text == "+" else button.sizeHint().width()+6)
        button.setStyleSheet(command_button_style(role))
        if tooltip:
            button.setAccessibleName(tooltip)
            button.setToolTip(tooltip)
        button.clicked.connect(callback)
        row.addWidget(button)

    def combo(self, name, keys, translations=None):
        box = QComboBox()
        for i, key in enumerate(keys):
            box.addItem(translations[i] if translations and self.tr_mode else key, key)
        self.form.addRow(name, box)
        return box

    def number(self, name, value, low=-100000, high=100000, unit="mm"):
        box = QDoubleSpinBox()
        box.setRange(low, high)
        box.setDecimals(3)
        box.setValue(value)
        box.setAccessibleName(name)
        self.form.addRow(name, with_stepper_unit(box, unit))
        return box

    def set_grid(self, value):
        self.pad.grid = value
        self.pad.update()

    def reset_part(self):
        if self.features or self.profile_points or self.path_points or self.end_points:
            question = self.label("Clear the current design?", "Mevcut tasar\u0131m temizlensin mi?")
            if show_question_box(self, "Sketch", question, default_button=QMessageBox.No) != QMessageBox.Yes:
                return
        self.operation.setCurrentIndex(0)
        self.features.clear()
        self.bodies.clear()
        self.mode.setCurrentIndex(0)
        self.offset.setValue(0)
        self.new()
        self.refresh()
        self.pad.fit()

    def is_edge(self):
        return self.operation.currentData() in DRESS

    def previous_body(self):
        index = len(self.bodies) if self.editing is None else self.editing
        return self.bodies[index-1] if index else None

    def edge_resize(self):
        if self.is_edge() and not self.view.edge_lines:
            self.sketch()

    def edge_item(self, item):
        if self.is_edge():
            self.toggle_edge(item.data(Qt.UserRole))

    def activate_edge(self, item):
        if self.is_edge() and item.data(Qt.UserRole) not in self.edges:
            self.edge_item(item)

    def toggle_edge(self, k):
        if not self.view.edge_lines:
            self.sketch()
        self.edges.symmetric_difference_update({k})
        self.update_edges()

    def all_edges(self):
        self.sketch()
        self.edges.update(self.view.edge_lines)
        self.update_edges()

    def clear_edges(self):
        self.edges.clear()
        self.sketch()

    def update_edges(self):
        self.view.update()
        for row in range(self.points.count()):
            item = self.points.item(row)
            item.setSelected(item.data(Qt.UserRole) in self.edges)
        self.hint.setText(self.label("Select edges on the solid or in the list. Drag to rotate.",
                                      "Modelden veya listeden kenar se\u00e7in. D\u00f6nd\u00fcrmek i\u00e7in s\u00fcr\u00fckleyin.")
                          + f"   ({len(self.edges)})")

    def edge_selection(self):
        body = self.previous_body()
        self.points.clear()
        self.points.setAccessibleName(self.label("Edges", "Kenarlar"))
        if body is None:
            self.stack.setCurrentWidget(self.pad)
            self.pad.points = []
            self.pad.reference = self.pad.section = self.pad.curve = []
            self.reference_key = None
            self.view.edge_lines.clear()
            self.pad.update()
            self.hint.setText(self.label("Create a solid first.", "\u00d6nce bir kat\u0131 olu\u015fturun."))
            return
        self.view.pick_edges(body, self.edges)
        self.stack.setCurrentWidget(self.view)
        self.points.setSelectionMode(QListWidget.MultiSelection)
        for i, k in enumerate(self.view.edge_lines):
            self.points.addItem(self.label("Edge", "Kenar")+f" {k}")
            self.points.item(i).setData(Qt.UserRole, k)
        self.update_edges()

    def sync(self):
        op = self.operation.currentData()
        edge = self.is_edge()
        t = self.label
        loft = op == "Loft"
        if op not in ("Sweep", "Loft"):
            self.target.setCurrentIndex(0)
        self.sync_sections(loft)
        self.pad.snap_mode = self.snap.currentData()
        opened = op == "Open spline"
        self.form.setRowVisible(self.path_kind, op == "Sweep")
        self.target.setEnabled(op in ("Sweep", "Loft"))
        path = op == "Sweep" and self.target.currentIndex() == 1
        end = loft and self.target.currentIndex() > 0
        self.form.setRowVisible(self.end_profile, loft)
        self.form.setRowVisible(self.angle.parentWidget(), op == "Revolve")
        self.depth.setEnabled(op in ("Extrude", "Loft"))
        self.profile.setEnabled(not (edge or end or path or opened))
        self.end_profile.setEnabled(end)
        for control in (self.plane, self.offset, self.mode, self.grid):
            control.setEnabled(not edge)
        self.mode.setEnabled(not (edge or opened))
        self.coord_panel.setVisible(not edge)
        self.edit_panel.setVisible(not edge)
        self.constraints.setVisible(not (edge or path))
        self.edge_bar.setVisible(edge)
        self.pad.setEnabled(not edge)
        if edge:
            self.edge_bar.label.setText(t("Radius", "Yar\u0131\u00e7ap") if op == "Fillet" else t("Distance", "Mesafe"))
            self.edge_selection()
            return
        self.points.setAccessibleName(t("Coordinates", "Koordinatlar"))
        self.points.setSelectionMode(QListWidget.SingleSelection)
        self.pad.points = self.path_points if path else self.end_points if end else self.profile_points
        self.pad.kind = (self.end_profile if end else self.profile).currentData()
        if path:
            self.pad.kind = "Spline path" if self.path_kind.currentIndex() else "Path"
        elif opened:
            self.pad.kind = "Open spline"
        self.pad.axes = self.plane.currentData()[:1]+"N" if path else self.plane.currentData()
        self.pad.numbered = not path
        self.constraints.sync(self.pad.points, self.end_rules if end else self.rules)
        self.pad.curve = self.pad.section = []
        try:
            if opened and len(self.profile_points) >= 2:
                self.pad.curve = spline_outline(self.profile_points, closed=False)
            if self.pad.kind == "Spline path" and self.path_points:
                self.pad.curve = spline_outline([(0, 0), *self.path_points], closed=False)
            if self.pad.kind == "Spline" and len(self.pad.points) >= 3:
                self.pad.curve = spline_outline(self.pad.points)
            if end and self.profile_points:
                first = Feature(self.profile.currentData(), self.profile_points)
                if self.section_index:
                    prev = self.drafts[self.section_index-1]
                    first = Feature(prev.profile, prev.points)
                self.pad.section = first.preview_outline()
        except (ValueError, RuntimeError):
            # An incomplete section remains editable until preview validates it.
            pass
        body = None if path else self.previous_body()
        key = (body, self.pad.axes)
        if key != self.reference_key:
            self.centers = []
            self.pad.reference = list(projected_edges(*key, self.centers)) if body is not None else []
            self.reference_key = key
        self.pad.update_targets(self.centers)
        for axis, (name, spin) in zip(self.pad.axes, self.xy):
            name.setText(axis)
            spin.setAccessibleName(axis+" (mm)")
        self.points.clear()
        self.points.addItems([f"{i+1}    ({x:g},  {y:g}) mm" for i, (x, y) in enumerate(self.pad.points)])
        self.points.setCurrentRow(len(self.pad.points)-1)
        self.sketch()

    def sketch(self):
        if self.is_edge():
            self.edge_selection()
            return
        self.stack.setCurrentWidget(self.pad)
        self.pad.update()
        t = self.label
        hints = {
            "Open spline": t("Pick at least two points. Apply to save a reusable Sweep path.",
                             "En az iki nokta se\u00e7in. Sweep yolu olarak saklamak i\u00e7in uygulay\u0131n."),
            "Spline path": t("Pick spline points starting from the profile centre (0, 0).",
                             "Spline yolu profil merkezinden (0, 0) ba\u015flar. Sonraki noktalar\u0131 se\u00e7in."),
            "Spline": t("Pick points on the closed spline.", "Kapal\u0131 spline \u00fczerinde noktalar se\u00e7in."),
            "Path": t("From profile centre, pick a distance along N, then the bends.",
                      "Profil merkezinden N boyunca mesafe, sonra yol k\u00f6\u015felerini se\u00e7in."),
            "Rectangle": t("Pick opposite corners.", "Kar\u015f\u0131l\u0131kl\u0131 iki k\u00f6\u015fe se\u00e7in."),
            "Circle": t("Pick centre and rim.", "Merkezi ve \u00e7emberde bir noktay\u0131 se\u00e7in."),
            "Polygon": t("Pick vertices. The loop closes automatically.",
                         "K\u00f6\u015feleri se\u00e7in. Profil otomatik kapan\u0131r."),
        }
        hint = hints[self.pad.kind]
        if self.operation.currentData() == "Revolve":
            hint += t(" Rotate around the vertical axis.", " Dikey eksen etraf\u0131nda d\u00f6ner.")
        if self.operation.currentData() == "Sweep" and self.target.currentIndex() == 0:
            hint += t(" Then select Path.", " Ard\u0131ndan Yol se\u00e7in.")
        if self.operation.currentData() == "Loft" and self.target.currentIndex() == 0:
            hint += t(" Then select Section 2.", " Sonra Kesit 2 se\u00e7in.")
        if self.editing is not None:
            hint = f"#{self.editing+1}   " + hint
        self.hint.setText(hint)

    def fit(self):
        if self.stack.currentWidget() == self.pad:
            self.pad.fit()
        else:
            self.view.zoom = 1.
            self.view.update()

    def select(self, index):
        if index >= 0 and not self.is_edge():
            for (_, spin), value in zip(self.xy, self.pad.points[index]):
                spin.setValue(value)

    def insert(self):
        self.add(*(spin.value() for _, spin in self.xy))

    def add(self, x, y):
        if self.pad.kind in ("Rectangle", "Circle") and len(self.pad.points) >= 2:
            self.hint.setText(self.label("Update a point or clear the profile.", "Bir noktay\u0131 g\u00fcncelleyin veya profili temizleyin."))
            return
        self.pad.points.append((x, y))
        self.sync()

    def replace(self):
        index = self.points.currentRow()
        if index >= 0:
            draft = self.pad.points.copy()
            draft[index] = tuple(spin.value() for _, spin in self.xy)
            try:
                self.pad.points[:] = solve(draft, self.active_rules(), moved=index)
            except ValueError as exc:
                self.hint.setText(str(exc))
                return
            self.sync()
            self.points.setCurrentRow(index)

    def active_rules(self):
        if self.pad.points is self.path_points:
            return []
        return self.end_rules if self.pad.points is self.end_points else self.rules

    def delete_point(self, index):
        rules = self.active_rules()
        rules[:] = list(without_point(rules, index))
        self.pad.points.pop(index)
        self.sync()

    def remove(self):
        index = self.points.currentRow()
        if index >= 0:
            self.delete_point(index)

    def pop(self):
        if self.pad.points:
            self.delete_point(len(self.pad.points)-1)

    def clear(self):
        self.active_rules().clear()
        self.pad.points.clear()
        self.sync()

    def start_sketch(self):
        if self.is_edge():
            self.operation.setCurrentIndex(0)
        self.new()

    def new(self):
        self.editing = None
        self.edges.clear()
        self.rules.clear()
        self.store_section()
        self.reset_sections()
        self.profile_points.clear()
        self.path_points.clear()
        self.target.setCurrentIndex(0)
        self.sync()

    def feature(self):
        if self.is_edge():
            return Feature("Rectangle", (), self.operation.currentData(),
                           edges=sorted(self.edges), size=self.edge_bar.size_box.value(),
                           edge_count=self.points.count())
        self.store_section()
        second = self.drafts[0]
        op = self.operation.currentData()
        return Feature(self.profile.currentData(), self.profile_points, op,
                       self.plane.currentData(), self.offset.value(), second.height,
                       self.angle.value(), self.path_points if op == "Sweep" else (),
                       self.mode.currentData() == "Cut" and op != "Open spline",
                       second.profile, second.points if op == "Loft" else (), self.rules,
                       second.rules if op == "Loft" else (),
                       end_angles=(second.tilt_u, second.tilt_v),
                       sections=[d.freeze() for d in self.drafts[1:]] if op == "Loft" else (),
                       spline_path=op == "Sweep" and self.path_kind.currentIndex() == 1)

    def show_body(self, body):
        self.view.display(body)
        self.stack.setCurrentWidget(self.view)
        self.hint.setText(self.label("Drag to rotate", "D\u00f6nd\u00fcrmek i\u00e7in s\u00fcr\u00fckleyin")
                          + f"     |     V = {volume(body):,.3f} mm\u00b3")

    def preview(self, commit=False):
        try:
            body = self.bodies[-1] if self.bodies else None
            pending = self.has_draft()
            if not self.is_edge() and self.editing is None and not pending and body is not None:
                self.show_body(body)
                return True
            feature = self.feature()
            index = len(self.features) if self.editing is None else self.editing
            features = self.features.copy()
            features[index:index+1] = [feature]
            bodies = self.bodies[:index]
            for item in features[index:]:
                bodies.append(apply_feature(bodies[-1] if bodies else None, item))
            if commit:
                self.features, self.bodies = features, bodies
                self.new()
                self.refresh()
            elif feature.operation == "Open spline":
                self.sketch()
                self.pad.fit()
            else:
                self.show_body(bodies[-1])
            return True
        except Exception as exc:
            self.hint.setText(str(exc) or "Invalid geometry")
            return False

    def commit(self):
        return self.preview(True)

    def refresh(self):
        self.refresh_paths()
        self.history.clear()
        for i, f in enumerate(self.features):
            if f.operation in DRESS:
                self.history.addItem(f"{i+1}   {f.operation}   /   {f.size:g} mm   /   {len(f.edges)}")
                continue
            if f.operation == "Open spline":
                self.history.addItem(f"{i+1}   Spline   /   {len(f.points)}   /   {f.plane}")
                continue
            profile = f"{len(f.sections)+2} {self.label('sections', 'kesit')}" if f.operation == "Loft" else f.profile
            self.history.addItem(f"{i+1}   {'-' if f.cut else '+'} {f.operation}   /   {profile}   /   {f.plane}")
        self.history.scrollToBottom()
        self.history.setCurrentRow(len(self.features)-1)
        if self.features and self.features[-1].operation == "Open spline":
            self.pad.section = spline_outline(self.features[-1].points, closed=False)
            self.pad.update_targets(self.centers)
            self.pad.update()
        elif self.bodies and not self.is_edge():
            self.show_body(self.bodies[-1])

    def edit_selected(self):
        index = self.history.currentRow()
        if index >= 0:
            self.editing = index
            self.restore_feature(self.features[index])

    def undo(self):
        if not self.features:
            return
        self.features.pop()
        self.bodies.pop()
        self.new()
        if not self.bodies:
            self.mode.setCurrentIndex(0)
        self.refresh()

    def restore_feature(self, f):
        self.edges = set(f.edges)
        self.edge_bar.size_box.setValue(f.size)
        self.reset_sections(f)
        with QSignalBlocker(self.path_kind):
            self.path_kind.setCurrentIndex(int(f.spline_path))
        self.rules[:] = f.rules
        self.end_profile.setCurrentIndex(self.end_profile.findData(f.end_profile))
        self.profile_points[:] = f.points
        self.path_points[:] = f.path
        for box, value in ((self.plane, f.plane), (self.operation, f.operation), (self.profile, f.profile)):
            box.setCurrentIndex(box.findData(value))
        self.offset.setValue(f.offset)
        self.depth.setValue(f.depth)
        self.angle.setValue(f.angle)
        self.mode.setCurrentIndex(int(f.cut))
        self.target.setCurrentIndex(0)
        self.sync()
        self.pad.fit()

    def load(self):
        name = get_open_file_name(self, "Sketch", "", "Sketch (*.json)")
        if not name:
            return
        try:
            data = json.loads(Path(name).read_text(encoding="utf-8"))
            features = [Feature(**f) for f in data["sketch_v1"]]
            bodies = []
            for feature in features:
                bodies.append(apply_feature(bodies[-1] if bodies else None, feature))
            if not bodies:
                raise ValueError("Empty design.")
            self.features, self.bodies = features, bodies
            self.new()
            self.refresh()
        except Exception as exc:
            self.hint.setText(str(exc))

    def save(self):
        self.write(False)

    def export(self):
        self.write(True)

    def has_draft(self):
        if self.is_edge():
            return bool(self.edges)
        return bool(self.profile_points or self.path_points or any(d.points for d in self.drafts))

    def write(self, step):
        if (not self.features or self.has_draft() or self.editing is not None) and not self.commit():
            return
        if step and self.bodies[-1] is None:
            self.hint.setText(self.label("STEP requires a solid.", "STEP i\u00e7in bir kat\u0131 gerekir."))
            return
        suffix = ".step" if step else ".json"
        name = get_save_file_name(self, "Sketch", "Sketch"+suffix,
                                  "STEP (*.step *.stp)" if step else "Sketch (*.json)")
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() not in ((".step", ".stp") if step else (".json",)):
            path = Path(name+suffix)
            if path.exists():
                self.hint.setText(f"{path.name} already exists.")
                return
        try:
            with TemporaryDirectory(dir=path.parent) as folder:
                temp = Path(folder)/("part"+suffix)
                if step:
                    from services.step_solid_kernel import export_native_step
                    export_native_step(temp, self.bodies[-1])
                else:
                    data = {"sketch_v1": [asdict(f) for f in self.features]}
                    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
                temp.replace(path)
            self.hint.setText(str(path))
            if step:
                self.step_path = str(path)
                self.finished.emit(self.step_path)
        except Exception as exc:
            self.hint.setText(str(exc))


# Existing callers can construct the same non-modal widget.
SketchDialog = SketchEditor
