"""Weave-only feature navigation around the existing live property editors."""
from PySide6.QtCore import Qt, QSize, QSettings, QSignalBlocker
from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QSplitter,
    QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

import constants
from services.app_data_paths import app_data_file
from core.weave_density import active_curve
from .command_bar_constants import (COMMAND_BUTTON_HEIGHT, COMMAND_BUTTON_PROPERTY,
                                    COMMAND_NEUTRAL, COMMAND_PRIMARY, COMMAND_WIDTH_PROPERTY)
from .command_button import configure_command_button
from .compact_inspector import CompactInspector
from .inspector_typography import enforce_inspector_font

# These panels edit the solid output, not additional geometry operations.
OUTPUT_PANELS = {"thickness", "fem"}


def feature_for(key):
    return "solid" if key in OUTPUT_PANELS else key


TOOLS = {
    "body": ("Body", "G\u00f6vde",
        'M3 8L10 4L17 8V16L10 20L3 16Z M3 8L10 12L17 8M10 12V20 M15 19L21 13L23 15L17 21L14 22Z'),
    "network": ("Weave", "\u00d6rg\u00fc",
        
'M4 6Q12 2 20 6V18Q12 22 4 18Z M4 6Q12 10 20 6M4 12Q12 16 20 12M9 8V20M15 8V20'),
    "solid": ("Solid", "Kat\u0131",
        'M4 14L14 4A5 5 0 0 1 21 11L11 21A5 5 0 0 1 4 14Z M4 14A5 5 0 0 1 11 21 M6 16A2 2 0 1 0 9 19A2 2 0 1 0 6 16'),
    "thickness": ("Wire thickness", "Tel kal\u0131nl\u0131\u011f\u0131",
        'M3 9L20 4V20L3 15Z M3 12H20 M23 5V19'),
    "fem": ("RustFEM", "RustFEM",
        'M5 6H19V18H5Z M5 12H19 M12 6V18 M3 3H21 M3 21H21'),
    "surfaces": ("Surfaces", "Y\u00fczeyler",
        'M4 6Q12 1 20 6V18Q12 23 4 18Z M4 6Q12 11 20 6M4 18Q12 13 20 18M8 6H16'),
    "wrap": ("Wrap", "Sarma", 'M18 8A9 4 0 1 0 6 8V20A9 4 0 1 1 18 20Z M18 8V20'),
    "cut": ("Cut", "Kesim", 'M3 3H21V21H3Z M8 12A4 5 0 1 0 16 12A4 5 0 1 0 8 12'),
    "frame": ("Frame", "\u00c7er\u00e7eve", 'M3 3H21V21H3Z M6 6H18V18H6Z'),
    "straps": ("Straps", "Kay\u0131\u015flar", 'M2 8H22V16H2Z M7 5H17V19H7Z M12 12H18'),
    "density": ("Density", "Yo\u011funluk",
        'M3 5H21M3 10H21M3 13H21M3 15.5H21M3 20H21M7 4V21M17 4V21'),
    "profile": ("Profile", "Profil",
        'M5 3Q13 12 5 21M19 3Q11 12 19 21M12 3V5M12 9V15M12 19V21'),
    "axis": ("Axis", "Eksen",
        'M4 20Q20 17 12 4M9 7L12 3L16 6M3 12L20 16M5 6L21 10'),
    "modifiers": ("Modifiers", "De\u011fi\u015ftiriciler",
        'M5 5C22 8 2 17 19 20M19 5C2 8 22 17 5 20M4 5H20M4 20H20'),
    "ffd": ("FFD", "FFD",
        'M3 4L19 2L22 19L5 21Z M11 3L14 20M4 12L20 10M3 3H5V5H3ZM19 18H22V21H19Z'),
    "sketch": ("Sketch", "\u00c7izim",
        'M3 20L7 8L15 15L21 4M2 19H5V22H2ZM6 6H9V9H6ZM14 13H17V16H14ZM19 2H22V5H19Z'),
    "spline": ("Spline", "Spline",
        'M3 18C10 18 11 5 21 5M3 18L8 6M21 5L16 18M2 17H5V20H2ZM19 4H22V7H19Z'),
    "links": ("Links", "Ba\u011flar",
        'M4 4L10 10M14 14L20 20M4 20L10 14M14 10L20 4M9 12A3 3 0 1 0 15 12A3 3 0 1 0 9 12'),

}


RELATED = {
    "wrap": ("cut", "frame", "straps"),
    "profile": ("axis",),
    "modifiers": ("ffd",),
}
SECONDARY = {key for members in RELATED.values() for key in members}

SHORT_NAMES = {
    "thickness": ("Thickness", "Kal\u0131nl\u0131k"),
    "modifiers": ("Deform", "Deform"), "surfaces": ("Faces", "Y\u00fczey"),
    "density": ("Density", "S\u0131kl\u0131k"), "straps": ("Straps", "Kay\u0131\u015f"),
}


def tool_icon(path, add=False):
    badge = ('<circle cx="22" cy="5" r="5" fill="white" stroke="none"/>'
             '<path d="M19 5H25M22 2V8" stroke="#15803D"/>') if add else ""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 28 26" fill="none" '
           f'stroke="#215E9C" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">'
           f'<path d="{path}"/>{badge}</svg>')
    image = QPixmap(96, 96)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(image)


def row(parent):
    box = QHBoxLayout()
    box.setContentsMargins(4, 2, 4, 2)
    box.setSpacing(4)
    parent.addLayout(box)
    return box


class WeaveRibbon(QFrame):
    """Wrap compact tools when the window or translated labels change."""
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        if not hasattr(self, "unit_box"):
            return
        x, y = 6, 4
        right = self.width() - self.unit_box.width() - 8
        self.unit_box.move(right, 4)
        height = max((b.height() for b in self.tools.values()), default=44)
        for key, button in self.tools.items():
            if key in ("density", "spline"):
                x += 3
            if x+button.width()+6 > right and x > 6:
                x, y = 6, y+height+3
            button.move(x, y)
            x += button.width()+1
        self.setFixedHeight(y+height+4)


class WeaveTree(QTreeWidget):
    def mousePressEvent(self, event):
        # A context click must not open an editor before the user picks Edit.
        if event.button() == Qt.RightButton:
            event.accept()
            return
        super().mousePressEvent(event)


class WeaveWorkbench(QWidget):
    def __init__(self, editor, scroll, sections):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.splitter = QSplitter(Qt.Vertical)
        layout.addWidget(self.splitter)
        self.editor = editor
        self.scroll = scroll
        self.sections = sections
        self.busy = False
        self.current = None
        self.shaping = False
        self.items = {}
        self.buttons = {}
        self.icons = {}
        app = editor.app
        meta = app.page_meta["Weave"]
        meta["title"].hide()
        inspector = CompactInspector(scroll, meta, app.current_language, "Weave")
        app._grouped_inspectors["Weave"] = inspector
        self.panels = {key: group.parentWidget() for key, group in sections.items()}
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        enforce_inspector_font(self)
        sections["surfaces"].setChecked(False)
        self.build_tree()
        self.build_properties()
        self.commands = [b for b in self.properties_panel.findChildren(QPushButton)
                         if b.property(COMMAND_BUTTON_PROPERTY)]
        for button in self.commands:
            button.setProperty("commandFixedSlot", True)
        self.build_ribbon(app)
        editor.solid.width.valueChanged.connect(self.summaries)
        for key, group in sections.items():
            group.toggled.connect(lambda opened, k=key: self.expanded(k, opened))
        path = app_data_file("weave_inspector.ini", create_parent=True)
        self.settings = QSettings(str(path), QSettings.IniFormat)
        self.splitter.setSizes([195, 485])
        state = self.settings.value("splitter")
        if state:
            self.splitter.restoreState(state)
        self.splitter.splitterMoved.connect(self.save_split)
        self.unit_combo.currentTextChanged.connect(self.set_unit)
        self.unit_combo.setCurrentText(self.settings.value("length_unit", "mm"))

    def save_split(self):
        self.settings.setValue("splitter", self.splitter.saveState())
        self.settings.sync()

    def build_tree(self):
        top = QWidget()
        layout = QVBoxLayout(top)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        header = row(layout)
        self.heading = QLabel()
        self.heading.setStyleSheet("font-weight:600; color:#263E56;")
        header.addWidget(self.heading)
        header.addStretch()
        self.add = QToolButton()
        self.menu = QMenu(self.add)
        self.add.setStyleSheet("QToolButton {padding: 0 18px 0 6px; font-weight: 400;}")
        self.add.setFixedHeight(COMMAND_BUTTON_HEIGHT)
        self.add.setMenu(self.menu)
        self.add.setPopupMode(QToolButton.InstantPopup)
        header.addWidget(self.add)
        self.tree = WeaveTree()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(17)
        self.tree.setMinimumHeight(56)
        self.tree.setStyleSheet("""
            QTreeWidget {background:white; border:1px solid #CBD5E1; border-radius:4px;}
            QTreeWidget::item {height:27px; padding:0 3px;}
            QTreeWidget::item:selected {background:#DBEAFE; color:#194E7B;}
            QTreeWidget::item:hover:!selected {background:#EFF6FF;}
        """)
        self.root = QTreeWidgetItem(self.tree)
        self.root.setFlags(Qt.ItemIsEnabled)
        for key in self.sections:
            if key in OUTPUT_PANELS:
                continue
            item = QTreeWidgetItem(self.root)
            item.setData(0, Qt.UserRole, key)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable |
                          (Qt.ItemIsUserCheckable if key not in ("network", "body", "solid") else Qt.NoItemFlags))
            self.items[key] = item
        self.root.setExpanded(True)
        self.tree_menu = QMenu(self.tree)
        self.edit_action = self.tree_menu.addAction("Edit", lambda: self.choose(self.context_key))
        self.delete_action = self.tree_menu.addAction("Delete", lambda: self.remove_feature(self.context_key))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_tree_menu)
        self.tree.currentItemChanged.connect(self.selected)
        self.tree.itemClicked.connect(self.reopen_editor)
        self.tree.itemChanged.connect(self.checked)
        layout.addWidget(self.tree)
        self.splitter.addWidget(top)

    def build_properties(self):
        self.properties_panel = bottom = QWidget()
        layout = QVBoxLayout(bottom)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.properties = QLabel()
        self.properties.setStyleSheet("font-weight:600; color:#263E56; padding:2px 4px;")
        layout.addWidget(self.properties)
        layout.addWidget(self.scroll, 1)
        actions = row(layout)
        self.remove, self.cancel, self.apply = (QPushButton() for _ in range(3))
        for button in (self.remove, self.cancel, self.apply):
            role = COMMAND_PRIMARY if button is self.apply else COMMAND_NEUTRAL
            configure_command_button(button, width=64, role=role, bottom=True)
            actions.addWidget(button)
            if button is self.remove:
                actions.addStretch()
        self.apply.clicked.connect(self.commit)
        self.cancel.clicked.connect(self.revert)
        self.remove.clicked.connect(self.drop)
        self.splitter.addWidget(bottom)

    def build_ribbon(self, app):
        self.ribbon = strip = WeaveRibbon()
        strip.tools = self.buttons
        strip.setObjectName("WeaveTools")
        strip.setStyleSheet("""
            #WeaveTools {background:white; border:1px solid #CBD5E1; border-radius:4px;}
            #WeaveTools QToolButton {font-weight:400; padding:0; min-height:0; border:1px solid transparent; border-radius:4px;
                                     background:transparent; color:#203C56;}
            #WeaveTools QToolButton:disabled {background:#F4F6F8; color:#7D8895;}
            #WeaveTools QToolButton:focus {border-color:#2563EB;}
            #WeaveTools QToolButton:hover {background:#EFF6FF; border-color:#A6C7ED;}
            #WeaveTools QToolButton:checked {background:#DBEAFE; color:#194E7B; border-color:#83ACD1;}
        """)
        strip.unit_box = QWidget(strip)
        strip.unit_box.setFixedSize(118, 42)
        units = QHBoxLayout(strip.unit_box)
        units.setContentsMargins(0, 0, 0, 0)
        units.setSpacing(5)
        self.unit_label = QLabel()
        self.unit_combo = QComboBox()
        self.unit_combo.setStyleSheet(self.editor.combo_style)
        self.unit_combo.setFixedSize(70, 25)
        self.unit_combo.addItems(["mm", "\u00b5m"])
        self.unit_label.setBuddy(self.unit_combo)
        units.addWidget(self.unit_label, 1)
        units.addWidget(self.unit_combo)
        strip.setFixedHeight(49)
        self.actions = {}
        for key, (_, _, path) in TOOLS.items():
            self.icons[key] = tool_icon(path), tool_icon(path, True)
            action = self.actions[key] = QAction(strip)
            action.triggered.connect(lambda checked, k=key: self.choose(k))
        for key in TOOLS:
            if key in SECONDARY:
                continue
            button = QToolButton(strip)
            if key in RELATED:
                menu = QMenu(button)
                for member in (key, *RELATED[key]):
                    menu.addAction(self.actions[member])
                button.setMenu(menu)
                button.setPopupMode(QToolButton.MenuButtonPopup)
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setIconSize(QSize(20, 20))
            button.setCheckable(True)
            button.clicked.connect(self.actions[key].trigger)
            self.buttons[key] = button
        for key, button in self.editor.body.shortcuts.items():
            menu = QMenu(button)
            for member in (key, *RELATED[key]):
                menu.addAction(self.actions[member])
            button.setMenu(menu)
        self.ribbon.hide()
        app.main_layout.insertWidget(app.main_layout.indexOf(app.content_layout), self.ribbon)

    def set_unit(self, unit):
        from .weave_shape_panel import WeaveLength

        e = self.editor
        e.unit = unit
        self.settings.setValue("length_unit", unit)
        self.settings.sync()
        for field in self.scroll.findChildren(WeaveLength):
            field.set_unit(unit)
        for row in e.panel.modifiers:
            row.display_unit(unit)
        e.advanced.units.setItemText(1, unit)
        e.solid.labels()
        e.wrap.show_unit()
        self.summaries()
        if e.workbench:
            e.advanced.summary(units_only=True)
            e.solid.refresh_measurements()
        e.view.update()
        if self.isVisible():
            self.sync_mesh_unit()

    def sync_mesh_unit(self):
        app = self.editor.app
        combo = app.sticky_mesh_unit_combo
        with QSignalBlocker(combo):
            combo.setCurrentText("mm" if self.editor.unit == "mm" else "um")
        app._sticky_mesh_previous_unit = combo.currentText()
        self.editor.solid.sync_mesh()

    def showEvent(self, event):
        super().showEvent(event)
        self.ribbon.show()
        self.previous_mesh_unit = self.editor.app.sticky_mesh_unit_combo.currentText()
        self.sync_mesh_unit()

    def hideEvent(self, event):
        self.ribbon.hide()
        app = self.editor.app
        if hasattr(self, "previous_mesh_unit"):
            with QSignalBlocker(app.sticky_mesh_unit_combo):
                app.sticky_mesh_unit_combo.setCurrentText(self.previous_mesh_unit)
            app._sticky_mesh_previous_unit = self.previous_mesh_unit
            if app.current_mode != "Weave":
                app._sync_sticky_mesh_control()
        super().hideEvent(event)

    def expanded(self, key, opened):
        if opened and not self.busy:
            self.choose(key)

    def show_tree_menu(self, position):
        item = self.tree.itemAt(position)
        if item is None or item is self.root:
            return
        self.context_key = item.data(0, Qt.UserRole)
        self.delete_action.setEnabled(bool(item.flags() & Qt.ItemIsUserCheckable))
        self.tree_menu.popup(self.tree.viewport().mapToGlobal(position))

    def reopen_editor(self, item, column):
        if item is not self.root and (self.properties_panel.isHidden() or self.current in OUTPUT_PANELS):
            self.choose(item.data(0, Qt.UserRole))

    def selected(self, item, previous):
        if item and item is not self.root:
            self.choose(item.data(0, Qt.UserRole))

    def checked(self, item, column):
        key = item.data(0, Qt.UserRole)
        if key and key not in ("network", "body", "solid"):
            self.set_active(key, item.checkState(0) == Qt.Checked)
            self.choose(key, reset=True)

    def set_active(self, key, enabled):
        e = self.editor
        if enabled == (key not in e.suppressed):
            return
        was_inactive = key in e.inactive
        if enabled:
            e.suppressed.discard(key)
        else:
            e.suppressed.add(key)
        if key == "wrap" and was_inactive != (key in e.inactive):
            e.swap_wrap_fields()
        if key in ("surfaces","density","profile") or key in e.wrap.groups:
            e.rebuild()
        else:
            e.reshape()

    def start_empty(self):
        self.current = None
        self.shaping = False
        self.editor.preview_step = None
        self.editor.features.clear()
        self.editor.body.pick.setChecked(False)
        self.properties_panel.hide()
        for key, panel in self.panels.items():
            panel.hide()
            if key in ("axis", "ffd"):
                self.sections[key].setChecked(False)
        self.tree.setCurrentItem(None)
        self.sync()
        self.editor.view.projected_paths = {}
        self.editor.view.update()
        self.before = self.editor.snapshot()

    def choose(self, key, reset=False, preview=True):
        if self.busy:
            return
        e = self.editor
        if key == "sketch" and not constants.SKETCH_UI_ENABLED:
            if reset:
                # Restore saved geometry without opening Sketch or adding a network.
                self.current = None
                self.properties_panel.hide()
                e.preview_through(None)
                self.sync()
            return
        if key == "surfaces" and not e.caps:
            key = "network"
        self.busy = True
        try:
            self.properties_panel.show()
            shaping = key == "body" or (
                self.shaping and key in ("profile", "axis", "modifiers", "ffd")
            )
            if key != self.current or reset or key=="body":
                self.before = e.snapshot()
                self.current = key
            self.shaping = shaping
            feature = feature_for(key)
            added = feature not in e.features
            was_sketch_only = e.sketch_only
            if not shaping and key != "sketch":
                e.add_features(["network"])
            if key in e.wrap.groups and not reset:
                e.add_features(["wrap"])
            e.add_features([feature])
            e.preview_through(feature if preview and feature != e.features[-1] else None)
            if was_sketch_only and not e.sketch_only:
                e.reshape()
            if key == "ffd" and shaping and e.shape not in e.body_cages and not e.ffd.offsets.any():
                e.body_cages.add(e.shape)
                e.ffd.prepare(e.ffd.nodes, e.ffd.spans)
            e.body.pick.setChecked(False)
            e.view.fit_bounds()
            e.view.update()
            if added:
                if key == "sketch" and key not in e.suppressed:
                    e.reshape()
                else:
                    self.set_active(feature, True)
            if key in e.wrap.groups and not reset and e.shape != "Wrap" and "wrap" not in e.suppressed:
                e.wrap.activate()
            if e.app.current_mode == "Weave":
                e.solid.edit()
            for k, panel in self.panels.items():
                panel.setVisible(k == key)
                if k in ("axis", "ffd") and k != key:
                    self.sections[k].setChecked(False)
            group = self.sections[key]
            enabled = key not in e.suppressed
            group.setEnabled(enabled)
            group.setChecked(enabled or key not in ("axis", "ffd"))
            e.view.canvas.clear()
            if key == "sketch" and enabled:
                e.view.canvas.face()
            if key == "surfaces":
                e.cap_panel.bind(e.app.current_language == "TR")
            if key == "solid":
                e.solid.labels()
            self.scroll.verticalScrollBar().setValue(0)
            self.sync()
        finally:
            self.busy = False

    def sync(self):
        e = self.editor
        tr = e.app.current_language == "TR"
        if self.current == "surfaces" and not e.caps:
            self.choose("network")
            return
        self.unit_label.setText("Birim" if tr else "Unit")
        self.unit_combo.setAccessibleName("Uzunluk birimi" if tr else "Length unit")
        self.unit_combo.setToolTip(self.unit_combo.accessibleName())
        self.heading.setText("Unsur a\u011fac\u0131" if tr else "Feature tree")
        self.tree.setAccessibleName(self.heading.text())
        self.properties.setText("\u00d6zellikler" if tr else "Properties")
        self.add.setText("+ Unsur ekle" if tr else "+ Add feature")
        self.edit_action.setText("D\u00fczenle" if tr else "Edit")
        self.delete_action.setText("Sil" if tr else "Delete")
        self.remove.setText("Kald\u0131r" if tr else "Remove")
        self.remove.setToolTip("A\u011fa\u00e7tan kald\u0131r ve ayarlar\u0131 sakla" if tr else "Remove from tree and retain settings")
        self.cancel.setText("\u0130ptal" if tr else "Cancel")
        self.apply.setText("Uygula" if tr else "Apply")
        self.apply.setToolTip("Canl\u0131 de\u011fi\u015fiklikleri onayla" if tr else "Confirm live changes")
        self.cancel.setToolTip("Bu unsurda yap\u0131lan de\u011fi\u015fiklikleri geri al" if tr else "Undo edits to this feature")
        self.remove.setEnabled(feature_for(self.current) not in ("network", "body", "solid"))
        rows = {}
        for button in self.commands:
            rows.setdefault(button.parentWidget(), []).append(button)
        for buttons in rows.values():
            widths = [max(26, b.fontMetrics().horizontalAdvance(b.text()) + (46 if b.menu() else 12)) for b in buttons]
            for button, width in zip(buttons, widths):
                if len(buttons) <= 4:
                    width = max(widths)
                button.setProperty(COMMAND_WIDTH_PROPERTY, width)
                button.setFixedWidth(width)
        metrics = self.buttons["network"].fontMetrics()
        labels = {k: SHORT_NAMES.get(k, tool)[int(tr)] for k, tool in TOOLS.items()}
        tool_width = max(metrics.horizontalAdvance(labels[k]) + (22 if k in RELATED else 6)
                         for k in self.buttons)
        tool_height = max(40, metrics.height() + 25)
        self.menu.clear()
        with QSignalBlocker(self.tree):
            for index, key in enumerate(e.features):
                item = self.items[key]
                if self.root.child(index) is not item:
                    self.root.takeChild(self.root.indexOfChild(item))
                    self.root.insertChild(index, item)
            self.root.setText(0, ("\u00d6rg\u00fc" if tr else "Weave") + " 01")
            self.root.setIcon(0, self.icons["body"][0])
            for key, action in self.actions.items():
                name = TOOLS[key][int(tr)]
                added = feature_for(key) in e.features
                available = key != "surfaces" or (bool(e.caps) and not (e.shape == "Cylinder" and e.volume))
                action.setText(name)
                action.setIcon(self.icons[key][not added and key not in OUTPUT_PANELS])
                tip = self.sections[key].accessibleName() or name
                if key == "sketch" and not constants.SKETCH_UI_ENABLED:
                    available = False
                    tip = "Ge\u00e7ici olarak devre d\u0131\u015f\u0131" if tr else "Temporarily disabled"
                elif not available and e.shape == "Cylinder":
                    tip = "Hedef olarak Y\u00fczeyler se\u00e7in" if tr else "Choose Faces as the target"
                elif not available:
                    tip = "D\u00fcz u\u00e7 y\u00fczeyi olan bir bi\u00e7im se\u00e7in" if tr else "Choose a shape with planar ends"
                action.setEnabled(available)
                action.setToolTip(tip)
                if key in self.buttons:
                    button = self.buttons[key]
                    members = (key, *RELATED.get(key, ()))
                    label = labels[key]
                    button.setAccessibleName(label if key in RELATED else name)
                    button.setText(label)
                    button.setFixedSize(tool_width, tool_height)
                    button.setIcon(action.icon())
                    button.setChecked(self.current in members)
                    button.setEnabled(available)
                    button.setToolTip(" / ".join(TOOLS[k][int(tr)] for k in members) if key in RELATED else tip)
                if key in OUTPUT_PANELS:
                    continue
                if available and not added:
                    self.menu.addAction(action)
                item = self.items[key]
                item.setHidden(not added or not available or (key in e.wrap.groups and e.shape != "Wrap" and e.wrap_alternate is None))
                item.setIcon(0, self.icons[key][0])
                item.setText(0, name)
                if key not in ("network", "body", "solid"):
                    item.setCheckState(0, Qt.Unchecked if key in e.suppressed else Qt.Checked)
                    item.setToolTip(0, "Etkinle\u015ftir / devre d\u0131\u015f\u0131 b\u0131rak" if tr else "Enable / suppress")
            self.ribbon.arrange()
            self.root.setHidden(self.current is None)
            self.summaries()
            self.add.setEnabled(not self.menu.isEmpty())
            if self.current:
                self.tree.setCurrentItem(self.items[feature_for(self.current)])
                self.tree.scrollToItem(self.items[feature_for(self.current)])

    def summaries(self):
        e = self.editor
        tr = e.app.current_language == "TR"
        bands = e.density["bands"]
        density = e.density_panel.mode.currentText()
        if len(bands) == 1:
            density = f"{bands[0][0]:g}-{bands[0][1]:g} %"
        elif bands:
            density = str(len(bands)) + (" b\u00f6lge" if tr else " regions")
        controls = e.density_panel.spline.axis
        axes = [controls.itemText(i) for i in range(controls.count())
                if active_curve(e.density, controls.itemData(i))]
        if axes:
            density = ", ".join(axes) + (" + " + density if bands else "")
        with QSignalBlocker(self.tree):
            self.items["body"].setText(0, f"{TOOLS['body'][int(tr)]}   \u00b7   {e.fields[0].currentText()}   {e.body.dimensions_text()}")
            c = e.wrap.effective()
            self.items["wrap"].setText(0, f"{TOOLS['wrap'][int(tr)]}   \u00b7   {c['sweep']:g}\u00b0 / {c['upper']:g}\u00b0")
            target = e.body.mode.currentText() if e.shape == "Cylinder" else e.fields[0].currentText()
            for key, value in (("network", f"{target} / {e.length_text(e.solid.width.value())}"), ("density", density)):
                self.items[key].setText(0, f"{TOOLS[key][int(tr)]}   \u00b7   {value}")

    def commit(self):
        if self.current == "spline" and self.editor.preview:
            self.editor.commit()
        self.editor.view.canvas.clear()
        self.editor.preview_through(None)
        self.editor.body.pick.setChecked(False)
        self.editor.view.fit_bounds()
        self.editor.view.update()
        self.before = self.editor.snapshot()
        self.properties_panel.hide()
        self.tree.setFocus()

    def revert(self):
        e = self.editor
        if e.snapshot() != self.before:
            orientation = e.view.view_orientation()
            zoom, offset = e.view.zoom, e.view.offset
            e.restore(self.before, [])
            e.view.set_camera(*orientation)
            e.view.zoom, e.view.offset = zoom, offset
            e.view.update()

    def drop(self):
        self.remove_feature(self.current)

    def remove_feature(self, key):
        if key in self.editor.features and key not in ("network", "body", "solid"):
            closed = self.properties_panel.isHidden()
            self.set_active(key, False)
            self.editor.features.remove(key)
            if not self.editor.features:
                self.start_empty()
                return
            if self.current == key:
                self.choose("network" if "network" in self.editor.features else "body", preview=False)
                if closed:
                    self.properties_panel.hide()
            else:
                self.sync()

