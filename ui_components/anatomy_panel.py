"""Independent atlas parts in the regular CAD region editor."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QLineEdit, QPushButton, QWidget

from services import anatomy_atlas as atlas
from services.anatomy_volumes import LAYERS, DEFAULT_DEPTHS, LIMITS, depths
from services.region_project_domain import RegionRecipe
from .numeric_stepper import NumericStepper
from .form_controls import KEEP_FORM_WIDTH
from .command_button import configure_command_button
from .message_dialogs import show_warning_box


ALIASES = {
    "muscle": "kas", "fat": "yag", "dermis": "deri",
    "skin": "doku deri", "arm": "kol", "leg": "bacak", "head": "bas", "neck": "boyun", "trunk": "govde",
    "glenohumeral": "omuz", "radiocarpal": "el bilegi", "talocrural": "ayak bilegi",
    "temporomandibular": "cene", "anterior": "on", "posterior": "arka",
    "knee": "diz", "elbow": "dirsek", "hip": "kalca", "shoulder": "omuz",
    "wrist": "el bilegi", "ankle": "ayak bilegi", "foot": "ayak", "hand": "el",
    "femur": "uyluk", "patella": "diz kapagi", "tibia": "kaval", "humerus": "kol",
    "cruciate": "capraz", "ligament": "bag", "meniscus": "meniskus",
    "vertebra": "omur", "rib": "kaburga", "skull": "kafatasi", "mandible": "cene",
}


def search_text(part):
    _, name, groups = part
    text = " ".join([name, *groups]).lower()
    return text + " " + " ".join(alias for word, alias in ALIASES.items() if word in text)


class AnatomyPanel:
    def __init__(self, builder):
        self.builder, self.app = builder, builder.app
        self.group = builder._make_group("Z-Anatomy")
        content = QWidget()
        self.group.layout().addWidget(content)
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(4)
        self.target, self.kind, self.side, self.part, self.joint = (QComboBox() for _ in range(5))
        for box in (self.target, self.kind, self.side, self.part, self.joint):
            box.setProperty(KEEP_FORM_WIDTH, True)
            box.setStyleSheet(builder._combo_style())
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(3)
        self.query = QLineEdit()
        self.query.setProperty(KEEP_FORM_WIDTH, True)
        self.joint.addItem("")
        self.joint.addItems(sorted({g for k, _, groups in atlas.PARTS if k == "3"
                                    for g in groups if "joint" in g.lower()}))
        grid.addWidget(self.joint, 2, 0, 1, 4)
        grid.addWidget(self.target, 0, 0, 1, 4)
        grid.addWidget(self.kind, 1, 0, 1, 2)
        grid.addWidget(self.side, 1, 2, 1, 2)
        grid.addWidget(self.query, 3, 0, 1, 4)
        grid.addWidget(self.part, 4, 0, 1, 4)
        self.labels = [QLabel() for _ in range(3)]
        self.fields = []
        for col, axis in enumerate("XYZ", 1):
            grid.addWidget(QLabel(axis), 5, col, Qt.AlignCenter)
            grid.setColumnStretch(col, 1)
        for row, (low, high) in enumerate(((1, 1000), (-360, 360), (-3000, 3000))):
            grid.addWidget(self.labels[row], row + 6, 0)
            for col in range(1, 4):
                field = NumericStepper(low, high, 2, 1)
                field.setProperty(KEEP_FORM_WIDTH, True)
                field.setMinimumWidth(0)
                self.fields.append(field)
                grid.addWidget(field, row + 6, col)
        self.depth_panel = QWidget()
        row = QGridLayout(self.depth_panel)
        row.setContentsMargins(0, 0, 0, 0)
        self.depth_note = QLabel()
        self.depth_note.setWordWrap(True)
        row.addWidget(self.depth_note, 0, 0, 1, 4)
        self.depth_labels = [QLabel(), QLabel()]
        self.depth_fields = []
        for i, limits in enumerate(LIMITS):
            field = NumericStepper(*limits, 1, .5)
            field.setValue(DEFAULT_DEPTHS[i])
            field.setSuffix(" mm")
            self.depth_fields.append(field)
            self.depth_labels[i].setBuddy(field)
            row.addWidget(self.depth_labels[i], 1, 2*i)
            row.addWidget(field, 1, 2*i+1)
        grid.addWidget(self.depth_panel, 9, 0, 1, 4)
        self.reset, self.apply = QPushButton(), QPushButton()
        for col, button in enumerate((self.reset, self.apply)):
            configure_command_button(button, bottom=True)
            grid.addWidget(button, 10, col * 2, 1, 2)
        credit = QLabel("Z-Anatomy / BodyParts3D  |  CC BY-SA 4.0")
        credit.setProperty("role", "subtle")
        credit.setToolTip((atlas.ROOT / "CREDITS.txt").read_text(encoding="utf8"))
        grid.addWidget(credit, 11, 0, 1, 4)
        self.search = [search_text(p) for p in atlas.PARTS]
        self.target.addItem("", None)
        self.kind.addItems([""] * len(atlas.KINDS))
        self.side.addItems([""] * 4)
        self.kind.currentIndexChanged.connect(self.filter)
        self.side.currentIndexChanged.connect(self.filter)
        self.joint.currentIndexChanged.connect(self.filter)
        self.query.textChanged.connect(self.filter)
        self.part.currentIndexChanged.connect(self.describe)
        self.target.currentIndexChanged.connect(self.select)
        self.reset.clicked.connect(lambda: self.set_values(atlas.DEFAULT))
        self.apply.clicked.connect(self.commit)
        from .anatomy_motion_panel import MotionPanel
        self.motion = MotionPanel(builder)
        self.pick = QPushButton()
        configure_command_button(self.pick, bottom=True)
        self.pick.clicked.connect(self.open_picker)
        self.picker = None
        self.language()
        self.select()
        self.group.setChecked(False)

    def open_picker(self):
        if self.picker is None:
            from .anatomy_picker import BodyPicker
            self.picker = BodyPicker(self)
            self.app.right_preview_stack.addWidget(self.picker)
            self.app.stacked_widget.currentChanged.connect(self.picker.leave)
        self.picker.language(self.tr)
        self.app.right_preview_stack.setCurrentWidget(self.picker)
        self.picker.canvas.setFocus()

    def take_selection(self, items, skin, layers=()):
        from services.anatomy_motion import selection_indices
        indices = selection_indices(items, skin, layers)
        if not self.motion.commit(missing=indices):
            return False
        joint = next((x for x in reversed(items) if isinstance(x, str)), None)
        self.group.setChecked(joint is None)
        self.motion.group.setChecked(joint is not None)
        if joint:
            self.motion.joint.setCurrentIndex(self.motion.joint.findData(joint))
        else:
            for recipe, state in self.motion.entries():
                if state[0] == items[-1]:
                    self.target.setCurrentIndex(self.target.findData(recipe.input))
                    break
        return True

    def take_part(self, item):
        if isinstance(item, str):
            self.group.setChecked(False)
            self.motion.group.setChecked(True)
            self.motion.joint.setCurrentIndex(self.motion.joint.findData(item))
            self.motion.add_joint()
        else:
            self.motion.group.setChecked(False)
            self.group.setChecked(True)
            self.target.setCurrentIndex(0)
            self.query.clear()
            self.kind.setCurrentIndex(0)
            self.side.setCurrentIndex(0)
            self.part.setCurrentIndex(self.part.findData(item))
            self.commit()

    def language(self):
        self.tr = tr = self.app.current_language == "TR"
        self.motion.language(tr)
        self.pick.setText("V\u00fccuttan se\u00e7" if tr else "Pick from body")
        if self.picker:
            self.picker.language(tr)
        self.group.setTitle("Anatomi - Z-Anatomy" if tr else "Anatomy - Z-Anatomy")
        self.target.setItemText(0, "+ Yeni par\u00e7a" if tr else "+ New part")
        self.target.setAccessibleName("B\u00f6lge" if tr else "Region")
        self.query.setPlaceholderText("Ara: diz, femur, menisk\u00fcs..." if tr else "Search: knee, femur, meniscus...")
        self.query.setAccessibleName(self.query.placeholderText())
        for box, names in (
            (self.kind, ("\u0130skelet", "Eklem yap\u0131lar\u0131", "D\u0131\u015f y\u00fczey", "Kas", "Ya\u011f", "Deri") if tr else
             ("Skeleton", "Joint structures", "Outer surface", "Muscle", "Fat", "Skin")),
            (self.side, ("T\u00fcm\u00fc", "Sol", "Sa\u011f", "Orta") if tr else ("All sides", "Left", "Right", "Midline")),
        ):
            for i, name in enumerate(names):
                box.setItemText(i, name)
            box.setAccessibleName(" / ".join(names))
        self.part.setAccessibleName("Par\u00e7a" if tr else "Part")
        self.joint.setItemText(0, "T\u00fcm eklemler" if tr else "All joints")
        self.joint.setAccessibleName(self.joint.itemText(0))
        names = ("\u00d6l\u00e7ek %", "D\u00f6n\u00fc\u015f \u00b0", "Ta\u015f\u0131 mm") if tr else ("Scale %", "Rotate \u00b0", "Move mm")
        for label, name in zip(self.labels, names):
            label.setText(name)
        for i, field in enumerate(self.fields):
            field.setAccessibleName(names[i // 3] + " " + "XYZ"[i % 3])
        self.reset.setText("S\u0131f\u0131rla" if tr else "Reset")
        self.depth_note.setText("Tahmini kal\u0131nl\u0131klar bu b\u00f6lgedeki katmanlar\u0131 birlikte g\u00fcnceller." if tr else
                                "Estimated thicknesses update all layers in this region together.")
        for field, label, text in zip(self.depth_fields, self.depth_labels,
                                      ("Deri", "Ya\u011f") if tr else ("Skin", "Fat")):
            label.setText(text)
            field.setAccessibleName(text + " (mm)")
        self.filter()

    def filter(self):
        saved = self.part.currentData()
        joints = self.kind.currentIndex() == 1
        self.joint.setVisible(joints)
        words = self.query.text().lower().translate(str.maketrans("\u00e7\u011f\u0131\u00f6\u015f\u00fc", "cgiosu")).split()
        with QSignalBlocker(self.part):
            self.part.clear()
            for i, (kind, name, groups) in enumerate(atlas.PARTS):
                if joints and self.joint.currentIndex() and self.joint.currentText() not in groups:
                    continue
                side = 1 if name.endswith(".l") else 2 if name.endswith(".r") else 3
                if kind != atlas.KINDS[self.kind.currentIndex()] or self.side.currentIndex() not in (0, side):
                    continue
                if all(w in self.search[i] for w in words):
                    label = self.side.itemText(side) + " | " + name[:-2] if side != 3 else name
                    if kind in LAYERS:
                        label = label.replace(LAYERS[kind][0]+" ", "")
                    if (kind == "9" or kind in LAYERS) and self.tr:
                        for word, translated in (("Arm", "Kol"), ("Leg", "Bacak"), ("Head", "Ba\u015f"),
                                                 ("Neck", "Boyun"), ("Trunk", "G\u00f6vde")):
                            label = label.replace("Skin ", "").replace(word, translated)
                    self.part.addItem(label, i)
            self.part.setCurrentIndex(max(0, self.part.findData(saved)))
        self.describe()

    def describe(self):
        enabled = self.part.currentData() is not None
        volume = enabled and atlas.PARTS[self.part.currentData()][0] in LAYERS
        self.depth_panel.setVisible(volume)
        if volume:
            region = atlas.PARTS[self.part.currentData()][2][0]
            if getattr(self, "depth_region", None) != region:
                self.depth_region = region
                self.set_depths(self.motion.region_depths(region))
        self.apply.setEnabled(enabled)
        self.part.setToolTip(self.part.currentText())
        self.part.setPlaceholderText("Sonu\u00e7 yok" if self.tr else "No matches")
        if self.target.currentIndex():
            self.apply.setText("G\u00fcncelle" if self.tr else "Update")
        else:
            self.apply.setText("Ekle" if self.tr else "Add")

    def refresh(self):
        self.motion.refresh()
        old = self.target.currentData()
        with QSignalBlocker(self.target):
            while self.target.count() > 1:
                self.target.removeItem(1)
            for recipe in self.app.region_studio_project.regions:
                if atlas.settings(recipe.input):
                    self.target.addItem(recipe.name, recipe.input)
            self.target.setCurrentIndex(max(0, self.target.findData(old)))
        if old != self.target.currentData():
            self.select()

    def set_depths(self, values):
        for field, value in zip(self.depth_fields, values):
            field.setValue(value)

    def set_values(self, values):
        for field, value in zip(self.fields, values):
            field.setValue(value)
        self.set_depths(depths(values))

    def select(self):
        path = self.target.currentData()
        saved = atlas.settings(path) if path else None
        for widget in (self.kind, self.side, self.query, self.part, self.joint):
            widget.setEnabled(not path)
        if saved:
            index, values = saved
            if self.part.findData(index) < 0:
                self.query.clear()
                self.side.setCurrentIndex(0)
                self.joint.setCurrentIndex(0)
                self.kind.setCurrentIndex(atlas.KINDS.index(atlas.PARTS[index][0]))
            self.part.setCurrentIndex(self.part.findData(index))
            self.set_values(values)
        else:
            self.query.clear()
            self.set_values(atlas.DEFAULT)
            self.depth_region = None
        self.describe()
        if path and not saved:
            self.apply.setEnabled(False)

    def commit(self):
        self.builder._region_studio_sync_region_cards_only()
        regions = self.app.region_studio_project.regions
        old = self.target.currentData()
        index = self.part.currentData()
        editing = next((r for r in regions if r.input == old), None) if old else None
        if index is None or (old and editing is None):
            return
        kind, _, groups = atlas.PARTS[index]
        values = [field.value() for field in self.fields]
        updates = []
        try:
            if kind in LAYERS:
                thickness = tuple(field.value() for field in self.depth_fields)
                values.extend(thickness)
                for recipe, (other, previous, pose) in self.motion.entries():
                    other_kind, _, other_groups = atlas.PARTS[other]
                    if (recipe is not editing and other_kind in LAYERS and groups == other_groups
                            and depths(previous) != thickness):
                        new_path = atlas.revision(other, [*previous[:9], *thickness], pose)
                        updates.append((recipe, new_path))
            path = atlas.revision(index, values, self.motion.saved)
        except Exception as exc:
            show_warning_box(self.app, "Z-Anatomy", str(exc))
            return
        for recipe, new_path in updates:
            recipe.input = new_path
        if editing:
            editing.input = path
        else:
            base = atlas.PARTS[index][1]
            name = base
            n = 1
            while any(r.name == name for r in regions):
                n += 1
                name = f"{base} ({n})"
            _, color, transparency = LAYERS.get(kind, ("", "#DAA17D", 45) if kind == "9" else ("", None, 0))
            regions.append(RegionRecipe(name, path, family="solid", structure="Solid",
                                        color=color, invisibility=transparency))
        self.builder._region_studio_refresh_table()
        self.target.setCurrentIndex(self.target.findData(path))
        self.builder._region_contacts_refresh()
        self.builder._show_region_import_preview()
        self.app.region_studio_status.setText(self.target.currentText())
