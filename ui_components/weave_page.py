"""Surface grid and spline tools for the Weave workspace."""
from math import isfinite
import json
import numpy as np
from core.weave_units import MIN_SIZE_MM
from core.weave_design import defaults, checked_design, topology, topology_key, validate_topology, frame
from core.weave_sketch import checked_sketch, transform, transform_path
from .weave_sketch_panel import SketchPanel
from .weave_design_panel import DesignPanel
from copy import deepcopy

from core.weave_shape import checked_profile, default_profile, deform_strands, shape_network
from .weave_wrap_panel import WrapPanel
from core.weave_wrap import checked as checked_wrap
from .weave_shape_panel import ShapePanel, WeaveLength, LengthLabel
from .weave_axis_panel import AxisPanel
from .weave_ffd_panel import FFDPanel
from .weave_link_panel import LinkPanel
from .weave_solid_panel import SolidPanel
from core.weave_ffd import checked_lattice, checked_pulls
from .weave_density_panel import DensityPanel
from core.weave_density import checked_density, default_density

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget

from core.weave import network, spline
from .command_bar_constants import COMMAND_NEUTRAL, COMMAND_PRIMARY
from .command_button import configure_command_button
from .numeric_stepper import NumericStepper
from .weave_cylinder import BodyPanel
from .weave_view import WeaveView
from .weave_workbench import TOOLS, OUTPUT_PANELS, feature_for, WeaveWorkbench

from core.weave_surfaces import PATTERNS, SHAPES, surface_height
from core.weave_caps import checked_spacing, default_spacing, resolved_spacing
from core.weave_surfaces import CAP_COUNT, checked_caps
from .weave_cap_panel import CapPanel
from .weave_pattern_controls import MENU_PATTERNS, OVER_UNDER, PatternControls, checked_options, select_pattern

DEFAULTS = (0, PATTERNS.index(OVER_UNDER), 60, 40, 80, 12, 6, 4, 3)


def fits_memory(shape, divisions, volume=False, layout=(), rings=()):
    """Estimate live grid storage before constructing Python edges and sampled curves."""
    u, v, w = divisions
    cells = u*v
    if shape in ("Cube", "Box"):
        cells = 2*(cells + (u+v)*w)
    elif shape == "Cylinder" and volume:
        cells *= w
    cells += sum(row[0]*row[1] for row in layout or () if row)
    if rings:
        cells += sum(rings)
    if cells < 50000:
        return True
    from services.system_resources import current_system_resources
    available = current_system_resources().available_memory_bytes
    # Several paths per cell, plus temporary 13-point samples and projected copies.
    return cells * 8192 < (available or 2**31)


class WeaveEditor:
    fits_memory = staticmethod(fits_memory)

    def __init__(self, builder):
        app = builder.app
        self.app = app
        self.unit = "mm"
        self.combo_style = builder._combo_style()
        self.page, _, layout = builder._make_scroll_page()
        title, subtitle = builder._add_mode_page_header(layout, "Weave")
        self.grid = builder._make_group("Network")
        self.edit = builder._make_group("Spline")
        self.cap_panel = CapPanel(self, builder)
        self.panel = ShapePanel(self, builder)
        self.density_panel = DensityPanel(self, builder)
        self.axis_panel = AxisPanel(self, builder)
        self.ffd = FFDPanel(self, builder)
        self.sketch = SketchPanel(self, builder)
        self.links = LinkPanel(self, builder)
        self.solid = SolidPanel(self, builder)
        self.axis_panel.group.toggled.connect(lambda visible: visible and self.ffd.group.setChecked(False))
        self.view = WeaveView(self)
        self.body = BodyPanel(self, builder)
        self.wrap = WrapPanel(self, builder)
        self.thickness_group = builder._make_group("Wire thickness")
        self.fem_group = builder._make_group("RustFEM")
        sections = {"thickness": self.thickness_group, "fem": self.fem_group, "body": self.body.group, "network": self.grid, "solid": self.solid.group, "surfaces": self.cap_panel.group,
                    **self.wrap.groups, "density": self.density_panel.group, "profile": self.panel.profile,
                    "axis": self.axis_panel.group, "modifiers": self.panel.mods,
                    "ffd": self.ffd.group, "sketch": self.sketch.group, "spline": self.edit, "links": self.links.group}
        app.page_meta["Weave"] = dict(title=title, subtitle=subtitle, groups=list(sections.values()),
                                      inspector_sections=sections)
        for group in app.page_meta["Weave"]["groups"]:
            layout.addWidget(group)
        self.grid.setChecked(True)
        self.edit.setChecked(True)
        layout.addStretch()
        app.right_preview_stack.addWidget(self.view)
        self.fields, self.rows, self.labels = [], [], []
        for items in (SHAPES, MENU_PATTERNS):
            combo = QComboBox()
            for item in items:
                combo.addItem(item, item)
            combo.setStyleSheet(builder._combo_style())
            self.field(self.grid, combo)
        for i in range(3):
            self.field(self.grid, WeaveLength(MIN_SIZE_MM, 10000))
        for minimum in (3, 2, 1):
            self.field(self.grid, NumericStepper(minimum, 2**31-1, 0, 1))
        self.field(self.edit, WeaveLength(-10000, 10000))
        self.pattern_controls = PatternControls(self)
        self.info = QLabel()
        self.edit.layout().addWidget(self.info)
        self.add, self.remove, self.undo, self.cancel, self.fit = self.buttons(
            self.commit, self.delete, self.revert, self.clear, self.view.reset)
        self.help = QLabel()
        self.help.setWordWrap(True)
        self.edit.layout().addWidget(self.help)
        self.advanced = DesignPanel(self, builder)
        self.workbench = None
        self.restore(None, [])
        self.page = self.workbench = WeaveWorkbench(self, self.page, sections)
        self.workbench.start_empty()
        for field in self.fields[:-1]:
            signal = field.currentIndexChanged if isinstance(field, QComboBox) else field.valueChanged
            signal.connect(self.rebuild)
        self.fields[-1].valueChanged.connect(self.refresh)

    @property
    def unit_factor(self):
        return 1 if self.unit == "mm" else 1000

    def length_text(self, mm):
        return f"{mm*self.unit_factor:.10g} {self.unit}"

    def field(self, group, widget):
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        label = LengthLabel(widget) if isinstance(widget, WeaveLength) else QLabel()
        label.setBuddy(widget)
        line.addWidget(label, 1)
        line.addWidget(widget)
        group.layout().addWidget(row)
        self.fields.append(widget)
        self.rows.append(row)
        self.labels.append(label)

    def buttons(self, *actions):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        buttons = []
        for action in actions:
            button = QPushButton()
            configure_command_button(button, bottom=True, role=COMMAND_PRIMARY if action == self.commit else COMMAND_NEUTRAL)
            button.clicked.connect(action)
            layout.addWidget(button)
            buttons.append(button)
        layout.addStretch()
        self.edit.layout().addWidget(row)
        return buttons

    def language(self):
        tr = self.app.current_language == "TR"
        self.grid.setTitle("\u00d6rg\u00fc" if tr else "Weave")
        self.wrap.bind(tr)
        self.cap_panel.bind(tr)
        self.pattern_controls.bind(tr)
        rounded = self.shape not in ("Cube", "Box")
        labels = (["Bi\u00e7im", "Desen", "\u00c7ap (mm)" if rounded else "X (mm)", "Y (mm)", "Z (mm)",
                   "\u00c7evre" if rounded else "X b\u00f6lme", "Katman" if rounded else "Y b\u00f6lme",
                   "Z b\u00f6lme", "Sehim (mm)"] if tr else
                  ["Shape", "Pattern", "Diameter (mm)" if rounded else "X (mm)", "Y (mm)", "Z (mm)",
                   "Around" if rounded else "X divisions", "Layers" if rounded else "Y divisions",
                   "Z divisions", "Bow (mm)"])
        cylinder = self.shape == "Cylinder"
        if cylinder:
            labels[4] = "Y\u00fckseklik (mm)" if tr else "Height (mm)"
            labels[7] = "Radyal b\u00f6lme" if tr else "Radial divisions"
        if self.shape == "Torus":
            labels[2:4] = ["\u0130\u00e7 \u00e7ap (mm)", "Boru \u00e7ap\u0131 (mm)"] if tr else ["Bore (mm)", "Tube dia. (mm)"]
            labels[6] = "Boru b\u00f6lme" if tr else "Tube divisions"
        elif self.shape == "Capsule":
            labels[4] = "D\u00fcz boy (mm)" if tr else "Straight (mm)"
        elif self.shape in ("Superellipsoid", "Wrap"):
            labels[2] = "X (mm)"
        for field, label, name in zip(self.fields, self.labels, labels):
            label.setText(name)
            field.setAccessibleName(label.text())
        self.rows[3].setVisible(self.shape in ("Box", "Torus", "Superellipsoid", "Wrap"))
        for field in self.fields[2:4]:
            field.setEnabled(self.shape != "Wrap" or not self.wrap.effective()["scan_on"])
        self.rows[4].setVisible(self.shape not in ("Cube", "Sphere", "Torus"))
        self.body.bind(tr)
        self.rows[7].setVisible(not rounded or (cylinder and self.volume))
        self.rows[6].setVisible(not cylinder or self.volume or self.wall)
        self.add.setText("Ekle" if tr else "Add")
        self.add.setToolTip("Spline ekle" if tr else "Add spline")
        self.remove.setText("Sil" if tr else "Delete")
        self.undo.setText("Geri al" if tr else "Undo")
        self.cancel.setText("Temizle" if tr else "Clear")
        self.fit.setText("S\u0131\u011fd\u0131r" if tr else "Fit")
        self.help.setText(
            "D\u00fc\u011f\u00fcmleri s\u0131rayla se\u00e7in. Bir hatta t\u0131klay\u0131p Sil tu\u015funa bas\u0131n.\n"
            "Se\u00e7imden \u00e7\u0131karmak i\u00e7in noktaya sa\u011f t\u0131klay\u0131n. Esc se\u00e7imi temizler.\n"
            "Sol tu\u015fla d\u00f6nd\u00fcr\u00fcn, sa\u011f tu\u015fla kayd\u0131r\u0131n. Tekerlekle yakla\u015f\u0131n." if tr else
            "Pick nodes in order. Click a strand and press Delete to remove it.\n"
            "Right-click a node to deselect it. Esc clears picks.\n"
            "Drag to rotate, right-drag to pan, scroll to zoom.")
        self.links.language(tr)
        self.solid.language(tr)
        self.density_panel.bind(self.density, tr)
        self.ffd.bind(tr)
        self.axis_panel.bind(self.profile, tr)
        self.advanced.bind(tr)
        self.panel.bind(self.profile, self.section_size, tr)
        self.reshape()
        if self.workbench:
            self.workbench.sync()

    def add_features(self, keys):
        for key in keys:
            if key not in self.features:
                if key == "body":
                    self.features.insert(1 if self.features[:1] == ["sketch"] else 0, key)
                elif "solid" in self.features:
                    self.features.insert(self.features.index("solid"), key)
                else:
                    self.features.append(key)

    @property
    def inactive(self):
        # Editing a step rolls back the preview only. Never change saved checkboxes.
        if self.preview_step in self.features:
            return self.suppressed.union(self.features[self.features.index(self.preview_step) + 1:])
        return self.suppressed

    @property
    def sketch_only(self):
        return "sketch" in self.features and not ({"body", "network"} & (set(self.features) - self.inactive))

    def preview_through(self, key):
        previous = self.inactive
        # The solid is an output. Editing the last modeling step still shows the full network.
        self.preview_step = (None if key in self.features and
                             self.features[self.features.index(key)+1:] == ["solid"] else key)
        if ("wrap" in previous) != ("wrap" in self.inactive):
            self.swap_wrap_fields()
        if previous != self.inactive:
            # Navigation alone must not invalidate the generated solid.
            self.switching_step = True
            try:
                self.rebuild()
            finally:
                self.switching_step = False
            self.solid.preview_key = (
                self.solid.fingerprint() if self.preview_step and (self.solid.key or self.solid.pending) else None
            )
            self.solid.check_geometry()

    def load_fields(self, values):
        with QSignalBlocker(self.fields[6]):
            self.fields[6].setMinimum(2)
        if len(values) != len(self.fields):
            raise ValueError
        for field, value in zip(self.fields, values):
            with QSignalBlocker(field):
                if field is self.fields[1]:
                    if type(value) is not int or not 0 <= value < len(PATTERNS):
                        raise ValueError
                    select_pattern(field, PATTERNS[value])
                elif isinstance(field, QComboBox):
                    if type(value) is not int or not 0 <= value < field.count():
                        raise ValueError
                    field.setCurrentIndex(value)
                else:
                    if not field.minimum() <= value <= field.maximum():
                        raise ValueError
                    field.setValue(value)
        if not fits_memory(SHAPES[values[0]], values[5:8], self.volume):
            raise ValueError

    def alternate_fields(self):
        if self.wrap_alternate is None:
            return None
        values = list(self.wrap_alternate)
        if self.wrap_source is not None:
            # Forward edits made before Wrap, keeping its own shape and preset overrides.
            for index, (before, now) in enumerate(zip(self.wrap_source, self.values())):
                if index and before != now:
                    values[index] = now
        return values

    def swap_wrap_fields(self):
        # The sleeve preset can replace the shape, pattern and dimensions together.
        if self.wrap_alternate is not None:
            current = self.values()
            self.load_fields(self.alternate_fields())
            self.wrap_alternate = current
            self.wrap_source = self.values() if "wrap" in self.inactive else None

    def memory_warning(self):
        from PySide6.QtWidgets import QToolTip
        from PySide6.QtGui import QCursor
        QToolTip.showText(QCursor.pos(), "Bu a\u011f i\u00e7in yeterli bellek yok."
                          if self.app.current_language == "TR" else "Insufficient memory for this grid.")

    def values(self):
        return [self.fields[0].currentIndex(), PATTERNS.index(self.fields[1].currentData()),
                *(f.value() for f in self.fields[2:])]

    def rebuild(self):
        shape, pattern, x, y, z, u, v, w, _ = self.values()
        if not fits_memory(SHAPES[shape], (u,v,w), self.volume):
            previous = getattr(self, "last_counts", DEFAULTS[5:8])
            if not fits_memory(SHAPES[shape], previous, self.volume):
                previous = DEFAULTS[5:8]
            for field, value in zip(self.fields[5:8], previous):
                with QSignalBlocker(field):
                    field.setValue(value)
            self.memory_warning()
            u, v, w = previous
        self.shape = SHAPES[shape]
        with QSignalBlocker(self.fields[6]):
            self.fields[6].setMinimum(4 if self.shape in ("Torus", "Capsule") else 2)
        divisions = (int(u), int(self.fields[6].value()), int(w))
        self.last_counts = divisions
        if self.shape == "Spline" and self.shape not in self.profiles:
            template = default_profile()
            template["method"] = "Cubic spline"
            template["sections"] = [[0, 85, 85, 0], [30, 110, 110, 0], [75, 48, 48, 0], [100, 70, 70, 0]]
            self.profiles[self.shape] = template
        self.options = self.pattern_options.setdefault(self.shape, checked_options({}))
        self.profile = self.profiles.setdefault(self.shape, default_profile())
        self.section_size = (x, y if self.shape in ("Box","Wrap") else x)
        self.height = surface_height(self.shape, (x, y, z))
        self.size = (x,y,z)
        self.density = self.distributions.setdefault(self.shape, default_density())
        self.design = self.design_options.setdefault(self.shape, defaults())
        self.key = (shape, pattern, *divisions)
        self.caps = self.cap_settings.get(self.shape, ("Auto",) * CAP_COUNT.get(self.shape, 0))
        if "surfaces" in self.inactive:
            self.caps = ("Auto",) * CAP_COUNT.get(self.shape, 0)
        if self.shape == "Cylinder":
            if self.features != ["sketch"]:
                self.add_features(["body"])
            if self.volume:
                self.key += ("volume",)
                self.caps = ("Auto", "Auto")
            elif not self.wall:
                if self.caps == ("Open", "Open"):
                    self.wall = True
                else:
                    self.key += ("ends",)
        # A cap change can renumber interior nodes. Keep each configuration's edits separate.
        if any(mode != "Auto" for mode in self.caps):
            self.key += self.caps
        divisions, self.topology = self.layout_for(divisions)
        self.key = (shape, pattern, *divisions, *self.key[5:])
        self.network_args = (self.shape, self.size, divisions, PATTERNS[pattern])
        self.spacing = self.surface_spacing.setdefault(self.shape, default_spacing(self.shape, divisions))
        if "surfaces" in self.inactive:
            self.spacing = default_spacing(self.shape, divisions)
        self.cap_layout = resolved_spacing(*self.network_args, self.caps, self.spacing)
        if self.shape == "Cylinder" and self.volume:
            self.cap_layout = [None, None]
        if not fits_memory(self.shape, divisions, self.volume, self.cap_layout, self.topology.get("rings")):
            self.memory_warning()
            if self.last_counts != DEFAULTS[5:8]:
                for field, value in zip(self.fields[5:8], DEFAULTS[5:8]):
                    with QSignalBlocker(field):
                        field.setValue(value)
                self.rebuild()
                return
            self.cap_layout = [None] * len(self.cap_layout)
        if any(self.cap_layout):
            # Only the presence of a bore changes indexing, not its diameter.
            self.key += ("layout", *(None if row is None else (row[0], row[1], int(row[2] > 0))
                                     for row in self.cap_layout))
        if self.topology:
            self.key += ("topology", topology_key(self.topology))
        if self.shape == "Wrap":
            if "wrap" not in self.suppressed:
                self.add_features(["wrap"])
            self.key += ("wrap", self.wrap.key())
        self.history = self.designs.setdefault(self.key, [])
        self.active_path = None
        self.selected = []
        self.language()

    def layout_for(self, divisions):
        design = self.design.copy()
        if "surfaces" in self.inactive:
            design.update(sides=["Auto"]*4,polar=[0,0])
        if "density" in self.inactive:
            design["adaptive"] = False
        return topology(self.shape, divisions, design, self.density,
                        self.shape=="Cylinder" and self.volume, self.shape!="Cylinder" or self.wall, self.caps)

    def reshape(self):
        if self.design["adaptive"]:
            divisions, options = self.layout_for(tuple(int(f.value()) for f in self.fields[5:8]))
            if divisions != self.network_args[2] or options != self.topology:
                self.rebuild()
                return
        # Evaluate suppressed features without modifying the editable project data.
        profile = self.profile.copy()
        defaults = default_profile()
        for key, fields in (("profile", ("method", "sections")), ("axis", ("axis",)),
                            ("modifiers", ("stack",))):
            if key in self.inactive:
                for field in fields:
                    profile[field] = defaults[field]
        self.effective_profile = profile
        density = default_density() if "density" in self.inactive else self.density
        axis = self.design["axis"] if "profile" not in self.inactive else "Z"
        self.order, self.local_size = frame(self.shape,self.size,axis)
        self.inverse = np.argsort(self.order)
        metric_profile = dict(profile,metric_frame=(self.order,self.local_size[2])) if axis!="Z" else profile
        self.pairs = []
        self.original, self.base, self.original_woven = network(
            *self.network_args, density=density, profile=metric_profile, caps=self.caps,
            cap_layout=self.cap_layout, intersections=self.pairs, wall=self.shape != "Cylinder" or self.wall,
            volume=self.shape == "Cylinder" and self.volume, wrap=self.wrap.effective(), **self.options, **self.topology)
        if axis == "Z":
            nodes, spans = shape_network(self.original,self.base,self.original_woven,self.height,profile)
        else:
            nodes, spans = shape_network(self.original[:,self.order],self.base,
                {key:path[:,self.order] for key,path in self.original_woven.items()},self.local_size[2],profile)
            nodes = nodes[:,self.inverse]
            spans = {key:path[:,self.inverse] for key,path in spans.items()}
        if self.workbench:
            self.workbench.summaries()
        self.sketch.bind()
        spec = self.sketch.spec
        if spec is not None:
            if spec[0] != "align":
                spans = spans.copy()
                for edge in self.base - spans.keys():
                    spans[edge] = nodes[list(edge)]
            spans = {k: transform_path(path, spec) for k, path in spans.items()}
            nodes = transform(nodes, spec)
        self.ffd.prepare(nodes, spans)
        self.refresh()

    def strand(self, ids, bow):
        raw = spline(self.original[list(ids)], bow)[:,self.order]
        points = deform_strands(raw[None], self.local_size[2], self.effective_profile)[0][:,self.inverse]
        return self.ffd.transform(transform_path(points, self.sketch.spec))

    def select_path(self, path):
        self.selected.clear()
        self.active_path = path
        self.refresh()

    def pick(self, index):
        if index not in self.selected:
            self.active_path = None
            self.selected.append(index)
            self.refresh()

    def unpick(self, index):
        if index in self.selected:
            self.selected.remove(index)
            self.refresh()

    def clear(self):
        self.select_path(None)

    def track_spline_edit(self):
        if "spline" not in self.features:
            self.add_features(["spline"])
            self.workbench.sync()

    def commit(self):
        self.track_spline_edit()
        self.history.append((tuple(self.selected), self.fields[-1].value()))
        self.clear()

    def delete(self):
        self.track_spline_edit()
        path = self.active_path or tuple(self.selected)
        self.history.append((self.links.parents.get(path, path), None))
        self.clear()

    def revert(self):
        self.history.pop()
        self.clear()

    def refresh(self):
        self.body.invalidate()
        self.nodes, self.woven = self.raw_nodes, self.raw_woven
        self.edges = self.base.copy()
        paths = {}
        spline_on = "spline" not in self.inactive
        for ids, bow in (self.history if spline_on else ()):
            key = min(ids, ids[::-1])
            self.edges.discard(key)
            if bow is None:
                paths.pop(key, None)
            else:
                paths[key] = bow
        self.path_bows = paths
        self.curves = {ids: self.strand(ids, bow) for ids, bow in paths.items()}
        self.links.resolve()
        ids = tuple(self.selected)
        self.preview = [self.strand(ids, self.fields[-1].value())] if spline_on and len(ids) >= 2 else []
        self.add.setEnabled(bool(self.preview))
        key = min(ids, ids[::-1])
        self.remove.setEnabled(spline_on and (bool(self.active_path) or key in self.edges or key in paths))
        self.undo.setEnabled(bool(self.history))
        self.cancel.setEnabled(bool(ids or self.active_path))
        names = ("nokta", "hat") if self.app.current_language == "TR" else ("nodes", "paths")
        self.info.setText(f"{len(self.nodes)-self.links.merged} {names[0]}   /   {len(self.edges)+len(self.curves)} {names[1]}")
        if not getattr(self, "switching_step", False):
            self.solid.check_geometry()
        self.advanced.summary()
        self.view.fit_bounds()
        self.view.update()

    def snapshot(self):
        return {"workbench": {"features": list(self.features), "ordered": True,
                              "preview_step": self.preview_step, "suppressed": sorted(self.suppressed),
                              "pull_mesh_density": int(self.body.brush.density.value()),
                              "surface_marks": {k: sorted(v) for k, v in self.body.brush.marks.items() if v},
                              "show_pull_mesh": self.body.brush.show_mesh.isChecked(),
                              "shaping": bool(self.workbench and self.workbench.shaping),
                              "current": self.workbench.current if self.workbench else "network"},
                "cylinder": {"wall": self.wall, "volume": self.volume},
                "wrap_alternate": self.alternate_fields(),
                "fields": self.values(), "profiles": deepcopy(self.profiles),
                "sketch": deepcopy(self.sketch.data),
                "links": deepcopy(self.links.data),
                "wrap": deepcopy(self.wrap.data),
                "advanced": deepcopy(self.design_options),
                "solid": self.solid.snapshot(),
                "density": deepcopy(self.distributions),
                "caps": dict(self.cap_settings),
                "surface_spacing": deepcopy(self.surface_spacing),
                "weaving": deepcopy(self.pattern_options),
                "pulls": deepcopy(self.pulls),
                "body_cages": sorted(self.body_cages),
                "ffd": {name: offsets.tolist() for name, offsets in self.cages.items()},
                "designs": [[key, list(log)] for key, log in self.designs.items() if log]}

    def restore(self, data, warnings):
        ui = data.get("workbench") if isinstance(data, dict) else None
        ui = ui if isinstance(ui, dict) else {}
        def keys(name):
            raw = ui.get(name)
            return {k for k in TOOLS if k not in OUTPUT_PANELS and isinstance(raw, list) and k in raw}
        # Older projects saved an alphabetical set. Use the former visual order.
        self.features = []
        self.preview_step = None
        order = ui.get("features") if ui.get("ordered") is True else None
        valid = keys("features")
        self.add_features(k for k in (order if isinstance(order, list) else TOOLS)
                          if isinstance(k, str) and k in valid)
        if not ui or "features" not in ui:
            self.add_features(["network"])
        if ui.get("preview_step") == ui.get("current") and ui.get("current") in self.features:
            self.preview_step = ui["current"]
        self.suppressed = keys("suppressed") - {"network", "solid"}
        self.designs = {}
        self.design_options = {}
        self.profiles = {}
        self.distributions = {}
        self.cages = {}
        self.pulls = {}
        self.body.brush.reset(ui)
        self.body_cages = set()
        self.cap_settings = {}
        self.surface_spacing = {}
        self.pattern_options = {}
        with QSignalBlocker(self.fields[6]):
            self.fields[6].setMinimum(2)
        try:
            cylinder = (data or {}).get("cylinder", {})
            self.wall = cylinder.get("wall", True)
            self.volume = cylinder.get("volume", False)
            if type(self.wall) is not bool or type(self.volume) is not bool:
                raise ValueError
            self.body.pick.setChecked(False)
            self.wrap.data = checked_wrap((data or {}).get("wrap", {}))
            self.design_options = {k:checked_design(v) for k,v in (data or {}).get("advanced",{}).items() if k in SHAPES}
            self.sketch.data = checked_sketch((data or {}).get("sketch", {}))
            self.links.restore((data or {}).get("links", {}))
            self.solid.restore((data or {}).get("solid", {}))
            self.surface_spacing = {
                name: checked_spacing(name, value)
                for name, value in (data or {}).get("surface_spacing", {}).items() if name in CAP_COUNT}
            for name, spacing in self.surface_spacing.items():
                if not fits_memory(name, DEFAULTS[5:8], layout=[row[1:] for row in spacing["rows"] if not row[0]]):
                    raise ValueError
            self.cap_settings = {name: checked_caps(name, modes)
                                 for name, modes in (data or {}).get("caps", {}).items() if name in CAP_COUNT}
            self.pattern_options = {name: checked_options(options)
                                    for name, options in (data or {}).get("weaving", {}).items() if name in SHAPES}
            self.pulls = {name: checked_pulls(rows)
                          for name, rows in (data or {}).get("pulls", {}).items() if name in SHAPES}
            self.cages = {name: checked_lattice(values)
                          for name, values in (data or {}).get("ffd", {}).items() if name in SHAPES}
            self.body_cages = {name for name in (data or {}).get("body_cages", []) if name in SHAPES}
            self.distributions = {name: checked_density(density)
                                  for name, density in (data or {}).get("density", {}).items() if name in SHAPES}
            self.profiles = {name: checked_profile(profile)
                             for name, profile in (data or {}).get("profiles", {}).items() if name in SHAPES}
            values = data["fields"] if data else DEFAULTS
            self.wrap_alternate = (data or {}).get("wrap_alternate")
            if self.wrap_alternate is not None:
                self.load_fields(self.wrap_alternate)
            self.load_fields(values)
            self.wrap_source = self.values() if "wrap" in self.inactive else None
            for key, log in (data or {}).get("designs", []):
                shape, pattern, u, v, w, *caps = key
                if not all(type(i) is int and lo <= i <= hi for i, lo, hi in
                           zip(key, (0, 0, 3, 2, 1), (len(SHAPES)-1, len(PATTERNS)-1, np.inf, np.inf, np.inf))):
                    raise ValueError
                extra = {}
                if SHAPES[shape] == "Wrap" and len(caps)>=2 and caps[-2] == "wrap":
                    extra["wrap"] = checked_wrap(json.loads(caps[-1]))
                    caps = caps[:-2]
                if len(caps)>=2 and caps[-2]=="topology":
                    extra.update(validate_topology(json.loads(caps[-1]), SHAPES[shape], (u, v, w)))
                    caps = caps[:-2]
                layout = None
                if "layout" in caps:
                    split = caps.index("layout")
                    layout = [None if row is None else tuple(row) for row in caps[split+1:]]
                    caps = caps[:split]
                    if any(row is not None and (len(row) != 3 or row[2] not in (0, 1)) for row in layout):
                        raise ValueError
                    key = (*key[:5+split], "layout", *layout, *(("topology",topology_key(extra)) if extra else ()))
                target = caps.pop(0) if caps and caps[0] in ("ends", "volume") else None
                if not fits_memory(SHAPES[shape], (u,v,w), target == "volume", layout, extra.get("rings")):
                    raise ValueError
                points, _, _ = network(SHAPES[shape], (2, 2, 2), (u, v, w), PATTERNS[pattern],
                                       caps=caps or None, cap_layout=layout,
                                       wall=target != "ends", volume=target == "volume", **extra)
                edits = []
                for ids, bow in log:
                    if (len(ids) < 2 or len(set(ids)) != len(ids)
                            or any(type(i) is not int or not 0 <= i < len(points) for i in ids)
                            or bow is not None and (not isfinite(bow) or abs(bow) > 10000)):
                        raise ValueError
                    edits.append((tuple(ids), bow))
                self.designs[tuple(key)] = edits
        except (TypeError, ValueError, KeyError, AttributeError, OverflowError, IndexError):
            warnings.append("Invalid Weave design. Default network restored.")
            self.restore(None, warnings)
            return
        if data and not ui:
            self.add_features(k for k, field in (("density", "density"), ("surfaces", "caps"),
                                 ("ffd", "ffd"), ("spline", "designs"))
                                 if data.get(field))
            if self.profiles:
                self.add_features(("profile", "axis", "modifiers"))
        self.rebuild()
        if self.workbench:
            key = ui.get("current")
            self.workbench.shaping = ui.get("shaping") is True
            if not data or (ui.get("features") == [] and key is None):
                self.workbench.start_empty()
            else:
                key = key if isinstance(key, str) and feature_for(key) in self.features else "network"
                self.workbench.choose(key, reset=True, preview=ui.get("preview_step") == key)
        self.view.reset()
        if self.workbench and self.workbench.current == "sketch":
            self.view.canvas.face()
