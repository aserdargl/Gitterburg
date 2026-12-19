"""Joint controls for the CAD region editor."""
from PySide6.QtCore import QSignalBlocker, QTimer, Qt
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QPushButton, QWidget

from services import anatomy_atlas as atlas
from services.anatomy_volumes import LAYERS, DEFAULT_DEPTHS, depths
from services.anatomy_motion import JOINTS, assembly, checked, matrices
from services.region_project_domain import RegionRecipe
from .command_button import configure_command_button
from .custom_widgets import _NoScrollSlider
from .form_controls import KEEP_FORM_WIDTH
from .message_dialogs import show_warning_box
from .numeric_stepper import NumericStepper


TURKISH = {
    "Knee": "Diz", "Hip": "Kal\u00e7a", "Ankle": "Ayak bile\u011fi", "Elbow": "Dirsek",
    "Shoulder": "Omuz", "Wrist": "El bile\u011fi", "Forearm": "\u00d6n kol",
    "Jaw": "\u00c7ene", "Head": "Ba\u015f", "Hand": "El", "Foot": "Ayak",
    "Rib": "Kaburga", "Coccyx": "Kuyruk sokumu", "Larynx": "G\u0131rtlak",
}


class MotionPanel:
    def __init__(self, builder):
        self.builder, self.app = builder, builder.app
        self.saved = {}
        self.pending = {}
        self.group = builder._make_group("Joint motion")
        content = QWidget()
        self.group.layout().addWidget(content)
        layout = QGridLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        self.joint = QComboBox()
        self.joint.setProperty(KEEP_FORM_WIDTH, True)
        self.joint.setStyleSheet(builder._combo_style())
        self.joint.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for key in JOINTS:
            self.joint.addItem(key, key)
        layout.addWidget(self.joint, 0, 0, 1, 3)
        self.info = QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info, 1, 0, 1, 3)
        self.slider = _NoScrollSlider(Qt.Horizontal)
        self.angle = NumericStepper(-180, 180, 1, 1)
        self.angle.setSuffix("\u00b0")
        layout.addWidget(self.slider, 2, 0, 1, 2)
        layout.addWidget(self.angle, 2, 2)
        self.add, self.reset, self.apply = QPushButton(), QPushButton(), QPushButton()
        for i, button in enumerate((self.add, self.reset, self.apply)):
            configure_command_button(button, bottom=True)
            layout.addWidget(button, 3, i)
        self.timer = QTimer(content)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.preview)
        self.angle.valueChanged.connect(self.changed)
        self.slider.valueChanged.connect(lambda value: self.angle.setValue(value / 10))
        self.joint.currentIndexChanged.connect(self.sync)
        self.reset.clicked.connect(lambda: self.angle.setValue(0))
        self.apply.clicked.connect(self.commit)
        self.add.clicked.connect(self.add_joint)
        self.group.setChecked(False)

    def language(self, tr):
        self.tr = tr
        self.group.setTitle("Eklem hareketi" if tr else "Joint motion")
        self.joint.setAccessibleName(self.group.title())
        self.angle.setAccessibleName("A\u00e7\u0131" if tr else "Angle")
        self.slider.setAccessibleName(self.angle.accessibleName())
        for i, key in enumerate(JOINTS):
            base, _, side = key.partition(".")
            word, space, suffix = base.partition(" ")
            if tr:
                suffix = {"abduction": "yana a\u00e7ma", "rotation": "d\u00f6nme",
                          "deviation": "yana sapma"}.get(suffix, suffix)
            label = TURKISH.get(word, word) + space + suffix if tr else base
            if side:
                label += " | " + (("Sol" if tr else "Left") if side == "l" else ("Sa\u011f" if tr else "Right"))
            self.joint.setItemText(i, label)
        self.add.setText("Seti ekle" if tr else "Add set")
        self.reset.setText("S\u0131f\u0131rla" if tr else "Reset")
        self.apply.setText("Uygula" if tr else "Apply")
        self.add.setToolTip("Eksik kemik ve dokular\u0131 ekle" if tr else "Add missing bones and tissues")
        self.sync()

    @property
    def key(self):
        return self.joint.currentData()

    def entries(self):
        for recipe in self.app.region_studio_project.regions:
            state = atlas.state(recipe.input)
            if state:
                yield recipe, state

    def region_depths(self, region):
        for _, (index, values, _) in self.entries():
            kind, _, groups = atlas.PARTS[index]
            if kind in LAYERS and groups[0] == region:
                return depths(values)
        return DEFAULT_DEPTHS

    def refresh(self):
        self.timer.stop()
        self.saved = next((state[2] for _, state in self.entries()), {})
        self.pending = self.saved.copy()
        self.sync()

    def sync(self):
        joint = JOINTS[self.key]
        low, high = joint.limits
        with QSignalBlocker(self.angle), QSignalBlocker(self.slider):
            self.angle.setRange(low, high)
            self.slider.setRange(low*10, high*10)
            value = self.pending.get(self.key, 0)
            self.angle.setValue(value)
            self.slider.setValue(round(value*10))
        present = {atlas.PARTS[state[0]][1] for _, state in self.entries()}
        from services.anatomy_motion import skin_region
        self.angle.setEnabled(joint.child in present or any(
            label+" "+skin_region(joint.child) in present for label, _, _ in LAYERS.values()))
        self.slider.setEnabled(self.angle.isEnabled())
        self.reset.setEnabled(self.angle.isEnabled())
        self.apply.setEnabled(self.saved != self.pending)
        note = "Yakla\u015f\u0131k hareket" if self.tr else "Approximate motion"
        self.info.setText(f"{joint.parent} / {joint.child}\n{note}   {low}\u00b0 ... {high}\u00b0")

    def changed(self, value):
        with QSignalBlocker(self.slider):
            self.slider.setValue(round(value*10))
        self.pending = checked({**self.pending, self.key: value})
        self.apply.setEnabled(self.pending != self.saved)
        if not self.timer.isActive():
            self.app.cancel_background_key("region-import")
            self.timer.start(65)

    def preview(self):
        from services.import_preview_mesh import region_preview_from_meshes
        from services.region_geometry_loader import load_region_geometry

        recipes = self.app.region_studio_project.regions
        if not recipes or self.app.current_mode != "Region Studio":
            return
        transforms = matrices(self.pending)
        meshes = []
        for recipe in recipes:
            state = atlas.state(recipe.input)
            if state:
                mesh = atlas.mesh_for(*state[:2], transforms)
                mesh.points *= recipe.input_unit_scale
            else:
                mesh = load_region_geometry(recipe).mesh
            meshes.append(mesh)
        preview = region_preview_from_meshes(recipes, meshes)
        self.app._show_imported_mesh(preview.mesh, reset_camera=False, overlay_info=preview.overlay_info)

    def add_joint(self):
        self.commit(missing=assembly(self.key))

    def commit(self, *, missing=()):
        self.timer.stop()
        self.builder._region_studio_sync_region_cards_only()
        regions = self.app.region_studio_project.regions
        entries = list(self.entries())
        present = {state[0] for _, state in entries}
        additions = []
        updates = []
        transforms = matrices(self.pending)
        try:
            for index in dict.fromkeys(missing):
                if index in present:
                    continue
                kind, name, groups = atlas.PARTS[index]
                values = atlas.DEFAULT
                if kind in LAYERS:
                    values += self.region_depths(groups[0])
                path = atlas.revision(index, values, self.pending, transforms)
                color = "#E1CEAB" if kind == "1" else ("#339DAB" if "meniscus" in name else "#D67251")
                if kind in LAYERS:
                    _, color, transparency = LAYERS[kind]
                elif kind == "9":
                    color, transparency = "#DAA17D", 45
                elif "capsule" in name.lower():
                    transparency = 80
                else:
                    transparency = 0
                base = name
                number = 1
                while any(r.name == name for r in regions):
                    number += 1
                    name = f"{base} ({number})"
                additions.append(RegionRecipe(name, path, family="solid", structure="Solid",
                                              color=color, invisibility=transparency))
            for recipe, (index, values, pose) in entries:
                if pose != self.pending:
                    updates.append((recipe, atlas.revision(index, values, self.pending, transforms)))
        except Exception as exc:
            show_warning_box(self.app, "Z-Anatomy", str(exc))
            return False
        if not additions and not updates:
            return True
        self.app.cancel_background_key("region-import")
        for recipe, path in updates:
            recipe.input = path
        regions.extend(additions)
        if additions:
            self.builder._region_studio_refresh_table()
        else:
            # A pose changes coordinates only. Keep existing cards and their focus.
            self.app.anatomy_panel.refresh()
        self.builder._region_contacts_refresh()
        self.builder._show_region_import_preview()
        status = self.joint.currentText() + f"   {self.angle.value():g}\u00b0"
        if additions:
            status = f"{len(additions)} par\u00e7a eklendi" if self.tr else f"{len(additions)} parts added"
        self.app.region_studio_status.setText(status)
        return True
