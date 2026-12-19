"""Feature trees for Truss Lattice, TPMS and Porous property pages."""

from PySide6.QtCore import QEvent, QSettings, QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import QMenu, QScrollArea
from .truss_ribbon import TrussRibbon
from .truss_instances import LatticeInstances
from .truss_modifiers import ModifierEditor, restore_editors
from services.truss_chain import GRID, accepts, compose, conflict
from .collapsible_group_box import CollapsibleGroupBox
from .assembly_gradient_controls import AssemblyGradientControls
from .gui_slices import drain_slices
from PySide6.QtWidgets import QLabel, QStyle, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from modules.truss.catalog import MAIN_TAB
from modules.porous.catalog import MODES as POROUS_MODES, STANDARD_MODES as POROUS_FIELDS
from services.app_data_paths import app_data_file
from .printing_section_resize import _SectionResizeGrip


class TrussFeatureTree(QWidget):
    def __init__(self, app, panel, main_tab=MAIN_TAB):
        super().__init__(panel)
        self.main_tab = main_tab
        self.state_key = "truss_features" if main_tab[0] == "lattice" else main_tab[0] + "_features"
        self.app = app
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.heading = QLabel()
        self.properties = QLabel()
        self.tree = self.scroll = tree = QTreeWidget()
        tree.setObjectName("FeatureTree")
        tree.setHeaderHidden(True)
        tree.setIndentation(17)
        self.root = QTreeWidgetItem(tree, [self.main_tab[1]])
        self.root.setFlags(Qt.ItemIsEnabled)
        tree.setExpandsOnDoubleClick(False)
        self.root.setIcon(0, self.style().standardIcon(QStyle.SP_DirIcon))
        self.modes = tuple(app.sub_tabs_by_main.get(self.main_tab[0], ()))
        self.commands = set(self.modes)
        if main_tab[0] == "porous":
            self.commands.update(("Gradient", "Shift"))
        self.ribbon = TrussRibbon(self)
        self.ribbon.setParent(self)
        self.items = {}
        self.features = {}
        self.pages = {}
        self.instances = LatticeInstances(self)
        self.pending_instances = []
        self.names = {}
        self.bound = set()
        self.gradient = None
        self.editors = {}
        self.busy = False
        self.root.setExpanded(True)
        tree.setContextMenuPolicy(Qt.CustomContextMenu)
        tree.customContextMenuRequested.connect(self._menu)
        tree.currentItemChanged.connect(self._select)
        tree.itemChanged.connect(self._changed)
        tree.itemDoubleClicked.connect(self._rename)
        self.grip = _SectionResizeGrip(self, self.main_tab[1])
        for label in (self.heading, self.properties):
            label.setStyleSheet("font-weight:600; color:#263E56; padding:2px 4px;")
        for widget in (self.heading, tree, self.grip, self.properties):
            layout.addWidget(widget)
        self.set_language(app.current_language)
        path = app_data_file(self.state_key.replace("_features", "_inspector.ini"), create_parent=True)
        self.settings = QSettings(str(path), QSettings.IniFormat)
        default_height = 152
        try:
            self.preferred_height = int(self.settings.value("tree_height", default_height))
        except (TypeError, ValueError):
            self.preferred_height = default_height
        self.resize_body(self.preferred_height)
        panel.installEventFilter(self)
        self.hide()

    def set_language(self, language):
        tr = language == "TR"
        self.heading.setText("Unsur a\u011fac\u0131" if tr else "Feature tree")
        self.properties.setText("\u00d6zellikler" if tr else "Properties")
        self.tree.setAccessibleName(self.heading.text())
        self.heading.setBuddy(self.scroll)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize:
            self.resize_body(self.preferred_height)
        return super().eventFilter(watched, event)

    def resize_body(self, height):
        self.tree.setFixedHeight(max(56, min(height, self.parentWidget().height() - 220)))

    def save_height(self):
        self.preferred_height = self.tree.minimumHeight()
        self.settings.setValue("tree_height", self.preferred_height)
        self.settings.sync()

    def sync(self):
        active = self.app.current_main_tab == self.main_tab[0]
        visible = active and not self.app.stacked_widget.isHidden()
        self.setVisible(visible)
        self.ribbon.setVisible(visible)
        if self.gradient:
            self.gradient_group.setVisible(active and "Gradient" in self.features.get("Normal", ()))
        for (owner, key), editor in self.editors.items():
            editor.group.setVisible(active and key in self.features.get(owner, ()))
        pitch_button = getattr(self.app, "_gradient_btn_cell", None)
        cartesian = getattr(self.app, "_gradient_coord_system", "cartesian") == "cartesian"
        if not active or self.busy:
            return active
        mode = self.app.current_mode
        if mode in self.modes and mode in self.app._created_mode_pages:
            self._bind(mode)
            for branch in self.features:
                if branch == mode or branch not in self.items:
                    self._refresh(branch)
        if self.pending_instances and self.items:
            self.instances.restore(self.pending_instances)
            self.pending_instances = []
        if mode == "Gradient" and pitch_button is not None:
            incompatible = any(k in GRID or k == "Hierarchic" for k in self.features.get(mode, ())
                               if self._enabled(mode, k))
            pitch_button.setEnabled(cartesian and not incompatible)
        gradient = self._branch_gradient(mode)
        if gradient and mode in self.features:
            blocked = mode in POROUS_FIELDS or mode in GRID | {"Hierarchic", "Hybrid"} or any(
                self._enabled(mode, k) for k in self.features[mode] if k in GRID or k == "Hierarchic")
            gradient.mode.model().item(1).setEnabled(not blocked)
            gradient.enabled.setEnabled(gradient.enabled.isChecked() or not self.conflict_reason(mode, "Gradient"))
        for key, action in self.ribbon.commands.items():
            if key == "Normal":
                continue
            if key in POROUS_MODES:
                action.setVisible(key == mode)
                action.setToolTip(("Kopyala" if self.app.current_language == "TR" else "Duplicate")
                                  if key in self.items else self.label(key))
                continue
            available = mode in self.items and (accepts(mode, key) or
                        (mode == "Advanced" and key in ("Hybrid", "Gradient", "Twist")) or
                        (key in ("Twist", "Sandwich", "Boundary") and self._supported(mode, key)))
            action.setVisible(available)
            if available:
                reason = self.conflict_reason(mode, key)
                action.setEnabled(not reason)
                action.setToolTip(reason or self.label(key))
                if (mode, key) in self.editors:
                    editor = self.editors[mode, key]
                    editor.enabled.setEnabled(editor.enabled.isChecked() or not reason)
            else:
                action.setEnabled(False)
        if mode in self.items:
            current = self.tree.currentItem()
            if current is None or current is self.root or current.data(0, Qt.UserRole)[0] != mode:
                with QSignalBlocker(self.tree):
                    self.tree.setCurrentItem(self.items[mode])
        return active

    def _branch_gradient(self, mode):
        if mode == "Normal":
            return self.gradient
        return getattr(self.editors.get((mode, "Gradient")), "gradient", None)

    def conflict_reason(self, mode, key):
        if mode in POROUS_MODES:
            return ""
        if self.main_tab[0] == "tpms" and mode != "Advanced":
            morphology = self.app.tpms_morphology
            if key == "Wall Layers" and morphology != "Sheet":
                return "Wall Layers requires Sheet morphology."
            if morphology == "Surface" and key == "Hierarchic":
                return "Hierarchic requires a nonzero thickness."
            if morphology == "Surface" and key == "Gradient":
                gradient = self._branch_gradient(mode)
                if not gradient or gradient.mode.currentText() != "cell_pitch":
                    return "A zero-level surface has no density. Use Cell Size or change morphology."
        enabled = {k for k in self.features[mode] if self._enabled(mode, k)}
        reason = conflict(enabled | {mode, key})
        if reason:
            return reason
        gradient = self._branch_gradient(mode)
        if key == "Gradient" and gradient:
            if (enabled & (GRID | {"Hierarchic"})) and gradient.mode.currentText() == "cell_pitch":
                return "Switch Gradient to density first."
        if key in ("Anisotropic", "Graded", "Hierarchic"):
            if mode == "Gradient" and getattr(self.app, "_gradient_mode", "") == "cell_pitch":
                return "Switch Gradient to density first."
            if gradient and "Gradient" in enabled and gradient.mode.currentText() == "cell_pitch":
                return "Switch Gradient to density first."
        return ""

    def choose_base(self, mode):
        if self.app.current_main_tab != self.main_tab[0]:
            self.app.switch_main_tab(self.main_tab[0])
        self.open_mode(mode)

    def ensure_editor(self, mode, key):
        if (mode, key) not in self.editors:
            self.editors[mode, key] = ModifierEditor(self, mode, key)
        return self.editors[mode, key]

    def editor_state(self, mode):
        return {key: self.editors[mode, key].snapshot() for key in self.features.get(mode, ())
                if (mode, key) in self.editors}

    def can_duplicate(self, mode):
        return mode == "Normal" or mode in POROUS_MODES

    def label(self, key):
        if key in POROUS_MODES:
            return key
        if key == "Normal":
            return "TPMS" if self.main_tab[0] == "tpms" else "Lattice"
        return self.app.mode_titles.get(key, key)

    def _bind(self, mode):
        if mode in self.bound:
            return
        self.bound.add(mode)
        for key in ("Twist", "Sandwich", "Boundary"):
            for widget in self._controls(mode, key):
                widget.toggled.connect(lambda checked, m=mode: self._refresh(m))
        selector = self.app.inputs.get(mode + "_type")
        if selector is not None:
            selector.currentTextChanged.connect(lambda text, m=mode: self._refresh(m))

    def _controls(self, mode, key):
        if (mode, key) in self.editors:
            return [self.editors[mode, key].enabled]
        if mode == "Advanced" and key in ("Twist", "Gradient", "Hybrid"):
            return []
        if mode in ("Gyroid-Diamond Morphing", "Architecture Regions", "Core Layers") and key == "Twist":
            return []
        if key == "Twist":
            controls = self.app.twist_controls.get(mode)
            return [controls[k] for k in ("group", "toggle", "after_toggle")] if controls else []
        if key == "Gradient":
            return [self.gradient.enabled] if self.gradient else []
        suffix = {"Sandwich": "_sandwich_en", "Boundary": "_boundary_layers_en"}.get(key)
        control = self.app.inputs.get(mode + suffix) if suffix else None
        return [control] if control is not None else []

    def _supported(self, mode, key):
        if mode == "Advanced" and key in ("Twist", "Gradient", "Hybrid"):
            return hasattr(self.app, "assembly_feature_stack")
        return bool(self._controls(mode, key))

    def _enabled(self, mode, key):
        if mode == "Advanced" and key in ("Twist", "Gradient", "Hybrid"):
            return key in self.app.assembly_feature_stack.order()
        controls = self._controls(mode, key)
        if key == "Twist":
            return bool(controls and controls[0].isChecked() and any(c.isChecked() for c in controls[1:]))
        return bool(controls and controls[0].isChecked())

    def _item(self, parent, mode, key):
        item = QTreeWidgetItem(parent)
        item.setData(0, Qt.UserRole, (mode, key))
        item.setIcon(0, self.ribbon.icons[key or mode])
        item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsEditable |
                      (Qt.ItemIsUserCheckable if key else Qt.NoItemFlags))
        item.setExpanded(True)
        return item

    def _refresh(self, mode):
        if (self.busy or mode not in self.features or self.app.current_main_tab != self.main_tab[0]
                or mode not in self.app._created_mode_pages):
            return
        keys = self.features[mode]
        for key in ("Twist", "Sandwich", "Boundary"):
            if key not in keys and self._supported(mode, key) and self._enabled(mode, key):
                keys.append(key)
        if mode in POROUS_MODES:
            # Sampling transforms precede thresholding. Generated Twist also deforms the panels.
            controls = self._controls(mode, "Twist")
            after = bool(controls and controls[2].isChecked())
            stages = {"Twist": 5 if after else 0, "Shift": 1, "Gradient": 2, "Boundary": 3, "Sandwich": 4}
            keys.sort(key=lambda key: stages.get(key, 0))
        if mode == "Advanced":
            for key in self.app.assembly_feature_stack.order():
                if key not in keys:
                    keys.append(key)
        with QSignalBlocker(self.tree):
            if mode not in self.items:
                self.items[mode] = self._item(self.root, mode, "")
            branch = self.items[mode]
            title = self.label(mode)
            selector = self.app.inputs.get(mode + "_type")
            if selector is not None:
                title += "  (" + selector.currentText() + ")"
            branch.setText(0, self.names.get(mode + "/", title))
            branch.setToolTip(0, title)
            children = [branch.child(i).data(0, Qt.UserRole)[1] for i in range(branch.childCount())]
            if children != keys:
                branch.takeChildren()
                for key in keys:
                    self._item(branch, mode, key)
                branch.setExpanded(True)
            for i, key in enumerate(keys):
                child = branch.child(i)
                child.setText(0, self.names.get(mode + "/" + key, self.label(key)))
                child.setCheckState(0, Qt.Checked if self._enabled(mode, key) else Qt.Unchecked)

    def open_mode(self, mode):
        if mode not in self.modes or self.busy:
            return
        self.features.setdefault(mode, [])
        if self.app.current_mode != mode or mode not in self.app._created_mode_pages:
            self.app.request_sub_tab_switch(mode)
            return
        self.sync()
        self.tree.setCurrentItem(self.items[mode])
        self._focus(mode, "")

    def add(self, key):
        mode = self.app.current_mode
        if key == mode and self.can_duplicate(mode) and mode in self.items:
            self.instances.duplicate(mode)
            return
        if mode == "Advanced" and mode in self.items and key in ("Gradient", "Hybrid", "Twist"):
            self._toggle(mode, key, True)
        elif key == "Gradient" and mode == "Normal" and mode in self.items:
            self._ensure_gradient()
            self._toggle(mode, key, True)
        elif mode in self.items and accepts(mode, key):
            self.ensure_editor(mode, key)
            self._toggle(mode, key, True)
        elif key in self.modes:
            self.open_mode(key)
            return
        elif mode in self.features and self._supported(mode, key):
            self._toggle(mode, key, True)
        else:
            return
        if key in self.features[mode]:
            self._focus(mode, key)

    def _toggle(self, mode, key, enabled):
        keys = self.features[mode]
        reason = self.conflict_reason(mode, key) if enabled else ""
        if reason:
            self.app.status.setText(reason)
            self._refresh(mode)
            return
        newly_added = key not in keys
        if newly_added:
            keys.append(key)
        self.busy = True
        try:
            if mode == "Advanced" and key in ("Gradient", "Hybrid", "Twist"):
                stack = self.app.assembly_feature_stack
                stack.set_order([k for k in keys if k in stack.groups and
                                 (enabled if k == key else k in stack.order())])
            elif key == "Twist":
                group, toggle, after = self._controls(mode, key)
                group.setChecked(enabled)
                if enabled and mode in POROUS_MODES and mode not in ("Voronoi Cell", "Advanced Voronoi"):
                    after.setChecked(True)
                elif enabled and not after.isChecked():
                    toggle.setChecked(True)
                # Suppression closes the group without losing the chosen transform.
                if newly_added and "Gradient" in keys:
                    toggle.setChecked(False)
                    after.setChecked(True)
            else:
                self._controls(mode, key)[0].setChecked(enabled)
        finally:
            self.busy = False
        self.sync()
        self.app.schedule_live_preview(mode)

    def assembly_changed(self, order):
        if self.busy or "Advanced" not in self.features or self.app.current_main_tab != self.main_tab[0]:
            return
        keys = self.features["Advanced"]
        self.features["Advanced"] = list(order) + [k for k in keys if k not in order]
        self._refresh("Advanced")

    def _focus(self, mode, key):
        page = self.app.stacked_widget.currentWidget()
        if not isinstance(page, QScrollArea):
            return
        if not key:
            page.verticalScrollBar().setValue(0)
            return
        branch = self.items[mode]
        with QSignalBlocker(self.tree):
            self.tree.setCurrentItem(branch.child(self.features[mode].index(key)))
        if mode == "Advanced" and key in ("Twist", "Gradient", "Hybrid"):
            target = self.app.assembly_feature_stack.groups[key]
            if not self._enabled(mode, key):
                return
            target.setChecked(True)
        elif (mode, key) in self.editors:
            target = self.editors[mode, key].group
            target.setChecked(True)
        elif key == "Gradient":
            target = self.gradient_group
            target.setChecked(True)
        else:
            target = self._controls(mode, key)[0]
        ancestor = target.parentWidget()
        while ancestor and ancestor is not page:
            if isinstance(ancestor, CollapsibleGroupBox):
                ancestor.setChecked(True)
            ancestor = ancestor.parentWidget()
        def reveal():
            if self.app.stacked_widget.currentWidget() is page and target.isVisible():
                page.verticalScrollBar().setValue(target.mapTo(page.widget(), target.rect().topLeft()).y())
        QTimer.singleShot(0, self, reveal)

    def _select(self, item, previous):
        if item is None or item is self.root or self.busy:
            return
        mode, key = item.data(0, Qt.UserRole)
        if self.app.current_mode != mode:
            if getattr(self.app, "_navigation_page_building", False):
                self.app.request_sub_tab_switch(mode)
                return
            self.app.switch_sub_tab(mode)
        if self.can_duplicate(mode):
            self.instances.activate(item.parent() if key else item)
        self._focus(mode, key)

    def _changed(self, item, column):
        if item is self.root or self.busy:
            return
        mode, key = item.data(0, Qt.UserRole)
        if key and (item.checkState(0) == Qt.Checked) != self._enabled(mode, key):
            self._toggle(mode, key, item.checkState(0) == Qt.Checked)
        elif item.text(0).strip():
            self.names[mode + "/" + key] = item.text(0).strip()
        self._refresh(mode)

    def _rename(self, item, column=0):
        if item is not self.root:
            self.tree.editItem(item, 0)

    def _ordered(self, mode):
        if mode in POROUS_MODES and mode not in ("Voronoi Cell", "Advanced Voronoi"):
            return []
        supported = ("Twist", "Gradient", "Hybrid") if mode == "Advanced" else ("Twist", "Gradient")
        return [k for k in self.features[mode] if k in supported]

    def move_feature(self, mode, key, step):
        ordered = self._ordered(mode)
        index = ordered.index(key) + step
        if not 0 <= index < len(ordered):
            return
        keys = self.features[mode]
        a, b = keys.index(key), keys.index(ordered[index])
        keys[a], keys[b] = keys[b], keys[a]
        self.busy = True
        try:
            if mode == "Advanced":
                stack = self.app.assembly_feature_stack
                stack.set_order([k for k in keys if k in stack.order()])
            else:
                _, field, mesh = self._controls(mode, "Twist")
                first = keys.index("Twist") < keys.index("Gradient")
                field.setChecked(first)
                mesh.setChecked(not first)
        finally:
            self.busy = False
        self._refresh(mode)
        self._focus(mode, key)
        self.app.schedule_live_preview(mode)

    def _menu(self, pos):
        item = self.tree.itemAt(pos)
        if item is None or item is self.root:
            return
        self.tree.setCurrentItem(item)
        mode, key = item.data(0, Qt.UserRole)
        tr = self.app.current_language == "TR"
        menu = QMenu(self.tree)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.addAction("Yeniden adland\u0131r" if tr else "Rename", lambda: self._rename(item))
        if self.can_duplicate(mode) and not key:
            menu.addAction("Kopyala" if tr else "Duplicate", lambda: self.instances.duplicate(mode))
        ordered = self._ordered(mode)
        if key in ordered:
            if ordered.index(key) > 0:
                menu.addAction("Yukar\u0131 ta\u015f\u0131" if tr else "Move up",
                               lambda: self.move_feature(mode, key, -1))
            if ordered.index(key) + 1 < len(ordered):
                menu.addAction("A\u015fa\u011f\u0131 ta\u015f\u0131" if tr else "Move down",
                               lambda: self.move_feature(mode, key, 1))
        if key:
            menu.addAction("Sil" if tr else "Remove", lambda: self.remove(mode, key))
        else:
            menu.addAction("A\u011fa\u00e7tan kald\u0131r" if tr else "Remove from tree",
                           lambda: self.remove(mode, key))
        menu.popup(self.tree.viewport().mapToGlobal(pos))

    def remove(self, mode, key):
        if key:
            self._toggle(mode, key, False)
            if key == "Twist" and mode != "Advanced":
                _, toggle, after = self._controls(mode, key)
                toggle.setChecked(False)
                after.setChecked(False)
            self.features[mode].remove(key)
            self.names.pop(mode + "/" + key, None)
            self._refresh(mode)
        else:
            for child in list(self.features[mode]):
                self.remove(mode, child)
            self.features.pop(mode)
            self.pages.pop(mode, None)
            self.names.pop(mode + "/", None)
            with QSignalBlocker(self.tree):
                self.root.removeChild(self.items.pop(mode))
            if self.can_duplicate(mode) and self.instances.parked(mode):
                branch = self.instances.parked(mode)[0][1]
                self.instances.activate(branch)
                self.tree.setCurrentItem(branch)
            elif self.items:
                self.tree.setCurrentItem(next(iter(self.items.values())))
            else:
                self.app.clear_feature_render()
        self.sync()

    def _ensure_gradient(self):
        if self.gradient:
            return
        page = self.app.stacked_widget.widget(self.app.page_index_by_mode["Normal"])
        self.gradient_group = CollapsibleGroupBox("Gradient")
        self.gradient_group.use_compact_header()
        self.gradient = AssemblyGradientControls()
        drain_slices(self.gradient.build_steps(self.app, owner_mode="Normal", family=self.main_tab[0]))
        self.gradient.connect_dimensions()
        self.gradient_group.layout().addWidget(self.gradient)
        page.widget().layout().insertWidget(1, self.gradient_group)
        for widget in self.gradient.storage.values():
            self.app.live_preview_signal_binder.connect(widget, lambda: self.app.schedule_live_preview("Normal"))
        self.gradient.enabled.toggled.connect(lambda checked: self.sync())
        self.gradient.mode.currentTextChanged.connect(lambda text: self.sync())

    def apply_features(self, mode, values):
        modifiers = {}
        for key in self.features[mode]:
            if not accepts(mode, key) or not self._enabled(mode, key):
                continue
            reason = self.conflict_reason(mode, key)
            if reason:
                raise ValueError(reason)
            if (mode, key) == ("Normal", "Gradient"):
                modifiers[key] = self.gradient.values()
            else:
                modifiers[key] = self.editors[mode, key].values()
        if mode in ("Wall Layers", "Custom Field") and "Twist" in self.features[mode]:
            self.app._add_twist_values(values, mode)
        compose(mode, values, modifiers)

    def gradient_state(self):
        return {k: self.app._serialize_widget_value(w)
                for k, w in self.gradient.storage.items()} if self.gradient else {}

    def restore_gradient(self, values):
        self._ensure_gradient()
        for k, widget in self.gradient.storage.items():
            self.app._apply_widget_value(widget, values.get(k))

    def snapshot(self):
        from .family_feature_state import capture_pages
        data = {"pages": capture_pages(self), "features": {m: list(keys) for m, keys in self.features.items()},
                "names": dict(self.names),
                "editors": {m: self.editor_state(m) for m in self.features},
                "instances": self.pending_instances or self.instances.snapshot()}
        if self.gradient and "Gradient" in self.features.get("Normal", ()):
            data["gradient"] = self.gradient_state()
        if self.main_tab[0] == "tpms":
            data.update(morphology=self.app.tpms_morphology, phase=self.app.tpms_solid_phase)
        data["twist"] = {m: self._enabled(m, "Twist") for m in self.features
                         if "Twist" in self.features[m] and m != "Advanced"}
        return data

    def restore(self, state):
        data = state.get(self.state_key) or {}
        modes = data.get("features", {})
        if not data and state.get("main_tab_id") == self.main_tab[0]:
            modes = {state.get("sub_tab_id", next(iter(self.modes), "Normal")): []}
        self.busy = True
        try:
            self.pages = dict(data.get("pages", {}))
            if self.main_tab[0] == "tpms" and "morphology" in data:
                self.app._set_tpms_morphology(data["morphology"], data["phase"])
            self.root.takeChildren()
            self.items.clear()
            self.features.clear()
            self.names = dict(data.get("names", {}))
            self.pending_instances = data.get("instances", [])
            for mode, keys in modes.items():
                if mode not in self.modes:
                    continue
                self.app._ensure_mode_page(mode)
                if mode == "Normal" and "Gradient" in keys:
                    self.restore_gradient(data.get("gradient", {}))
                restore_editors(self, mode, keys, data.get("editors", {}).get(mode, {}))
                self.features[mode] = list(dict.fromkeys(
                    k for k in keys if (k in self.commands and accepts(mode, k))
                    or (k in ("Sandwich", "Boundary", "Twist") and self._supported(mode, k))
                    or (mode == "Advanced" and k in ("Gradient", "Hybrid"))))
                if (mode not in self.pages and mode in data.get("twist", {})
                        and mode in self.app.twist_controls
                        and (mode not in self.app.family_defaults or self.app.current_main_tab == self.main_tab[0])):
                    self.app.twist_controls[mode]["group"].setChecked(data["twist"][mode])
                self._bind(mode)
        finally:
            self.busy = False
        if self.pages and self.app.current_main_tab == self.main_tab[0]:
            from .family_feature_state import apply_pages
            apply_pages(self)
        self.sync()
