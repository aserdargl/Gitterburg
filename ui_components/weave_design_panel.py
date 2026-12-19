"""Additional Weave parameters grouped with their existing feature editors."""

from copy import deepcopy
import json
from pathlib import Path

import numpy as np
from core.weave_units import MIN_SIZE_MM, SIZE_DECIMALS, measurement
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QCheckBox, QLabel, QWidget

from core.weave_design import PRESETS, SIDES, plate_frames, preset, variable
from core.weave_density import PERIODIC, checked_curve, curve_values
from core.weave_shape import checked_profile, default_profile, deform, evaluate
from services.file_dialog_history import get_open_file_name, get_save_file_name
from services.weave_report import clearance, export_graph
from .weave_shape_panel import WeaveForm
from .weave_density_curve import DensityCurve
from .weave_pattern_controls import EN_PATTERNS, TR_PATTERNS, pattern_menu, size_pattern_menu


class Sections(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(115)
        self.values = []

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#f8fafc"))
        if len(self.values) > 1:
            p.setPen(QPen(QColor("#1764ad"), 2))
            x = np.linspace(5, self.width() - 5, len(self.values))
            peak = max(1, max(self.values))
            p.drawPolyline(QPolygonF([QPointF(u, 90 - 84 * v / peak) for u, v in zip(x, self.values)]))
            p.drawText(6, 108, self.caption)
        p.end()


class DesignPanel(WeaveForm):
    def __init__(self, e, builder):
        self.editor, self.builder = e, builder
        self.captions = []
        self.busy = True
        self.controls = {}
        self.libraries = []
        self.layout = e.panel.profile.layout()
        self.axis = self.combo(["Z", "X", "Y"], "Reference", "Referans")
        self.units = self.combo(["Auto", "mm", "%"], "Units", "Birim")
        for field in (self.units, self.axis):
            self.layout.insertWidget(0, field.parentWidget())
            field.currentIndexChanged.connect(self.changed)
        self.library(e.panel)
        self.layout = e.density_panel.layout
        self.adaptive = self.check("Variable division count", "De\u011fi\u015fken b\xf6lme say\u0131s\u0131")
        self.layout.insertWidget(1, self.adaptive)
        self.adaptive.toggled.connect(self.changed)
        self.counts = QLabel()
        self.layout.insertWidget(2, self.counts)
        self.library(e.density_panel.spline)
        self.layout = e.grid.layout()
        self.polar = [
            self.field("polar", i, label + " pole (\xb0)", tr + " kutup (\xb0)", 0, 85)
            for i, (label, tr) in enumerate((("South", "Alt"), ("North", "\xdcst")))
        ]
        self.overlay = self.check("3D profile handles", "3B profil noktalar\u0131")
        self.overlay.toggled.connect(self.visual_changed)
        self.color = self.combo(["Off", "Density", "Thickness"], "Colour map", "Renk haritas\u0131")
        self.color.currentIndexChanged.connect(self.visual_changed)
        self.layout = e.cap_panel.layout
        self.faces = []
        for name in ("-X", "+X", "-Y", "+Y"):
            c = self.combo(pattern_menu(SIDES, "Auto"), name + " face", name + " y\xfczeyi")
            c.currentIndexChanged.connect(self.changed)
            self.faces.append(c)
        self.layout = e.solid.layout
        self.plates_ui = []
        for i, (en, tr) in enumerate((("Bottom", "Alt"), ("Top", "\xdcst"))):
            self.plates_ui.append(
                [
                    self.field("plate" + str(i), 0, en + " plate (mm)", tr + " kapak (mm)", 0, 10000),
                    self.field("plate" + str(i), 1, en + " bore (mm)", tr + " delik (mm)", 0, 10000),
                ]
            )
        top = e.solid.top.parentWidget()
        self.layout = e.thickness_group.layout()
        self.layout.addWidget(top)
        self.thick = DensityCurve(self, thickness=True)
        self.library(self.thick)
        self.minimum = self.field("limits", 0, "Min. width (mm)", "Min. geni\u015flik (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.maximum = self.field("limits", 1, "Max. width (mm)", "Maks. geni\u015flik (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.field("tips", 0, "Bottom (%)", "Alt y\xfczey (%)", 10, 400)
        self.field("tips", 1, "Top (%)", "\xdcst y\xfczey (%)", 10, 400)
        self.layout = e.solid.layout
        self.material = self.number("Material (g/cm\xb3)", "Malzeme (g/cm\xb3)", 0, 10000, 4)
        self.material.valueChanged.connect(self.report_change)
        self.statistics = self.label()
        self.graph = Sections()
        self.layout.addWidget(self.graph)
        self.results = self.label()
        self.buttons(
            [
                ("STL", "STL", lambda: self.output("stl")),
                ("STEP", "STEP", lambda: self.output("step")),
                ("JSON", "JSON", lambda: self.output("json")),
                ("RustMech", "RustMech", lambda: self.output("rust")),
            ]
        )
        self.layout = e.fem_group.layout()
        self.fem_title = QLabel()
        self.fem_title.setWordWrap(True)
        self.caption(
            self.fem_title,
            "RustFEM / Linear Z compression, clamped ends, voxel mesh",
            "RustFEM / Do\u011frusal Z basma, ankastre u\u00e7lar, voksel a\u011f\u0131",
        )
        self.layout.addWidget(self.fem_title)
        self.fem = [
            self.number(*args)
            for args in (
                ("FEM pitch (mm)", "FEM ad\u0131m\u0131 (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS),
                ("Young (GPa)", "Elastisite (GPa)", 0.0001, 10000, 4),
                ("Poisson ratio", "Poisson oran\u0131", -0.99, 0.499, 3),
                ("Compression (%)", "Basma (%)", 0.001, 1, 3),
            )
        ]
        for control, step in zip(self.fem, (.001, 0.1, 0.01, 0.01)):
            control.setSingleStep(step)
            control.valueChanged.connect(self.fem_change)
        self.fem_buttons = self.buttons(
            [
                ("TET4 VTU", "TET4 VTU", lambda: self.output("vtu")),
                ("Solve + JSON", "\u00c7\u00f6z + JSON", lambda: self.output("fem")),
            ]
        )
        self.fem_status = self.label()
        self.layout = e.links.layout
        self.gap = self.number("Min. gap (mm)", "Min. bo\u015fluk (mm)", 0, 10000, SIZE_DECIMALS)
        self.gap.valueChanged.connect(self.report_change)
        (self.scan,) = self.buttons([("Check", "Denetle", self.check_gap)])
        self.diagnostics = self.label()
        self.busy = False

    def label(self):
        w = QLabel()
        w.setWordWrap(True)
        self.layout.addWidget(w)
        return w

    def check(self, en, tr):
        c = QCheckBox()
        self.caption(c, en, tr)
        self.layout.addWidget(c)
        return c

    def field(self, key, index, en, tr, lo, hi, decimals=2):
        if key.startswith("plate"):
            decimals = SIZE_DECIMALS
        field = self.number(en, tr, lo, hi, decimals)
        field.setSingleStep(.001 if decimals == SIZE_DECIMALS else .1)
        field.valueChanged.connect(self.changed)
        self.controls[key, index] = field
        return field

    def library(self, target):
        box = self.combo(["Custom", *PRESETS], "Preset", "Haz\u0131r profil")
        self.libraries.append(box)
        box.activated.connect(lambda i: self.apply_curve(target, preset(i - 1)) if i else None)
        self.buttons(
            [
                ("Save", "Kaydet", lambda: self.file(target, True)),
                ("Load", "A\xe7", lambda: self.file(target, False)),
            ]
        )

    def file(self, target, save):
        choose = get_save_file_name if save else get_open_file_name
        name = choose(self.editor.app, "Weave", "profile.json" if save else "", "JSON (*.json)")
        if not name:
            return
        try:
            if save:
                if target is self.editor.panel:
                    c = {
                        "rows": [[h, max(0.1, x / 100)] for h, x, y, a in target.data["sections"]],
                        "sections": target.data["sections"],
                        "method": target.data["method"],
                        "enabled": True,
                    }
                else:
                    c = target.curve
                Path(name).write_text(json.dumps(c, allow_nan=False), encoding="utf-8")
            else:
                self.apply_curve(target, json.loads(Path(name).read_text(encoding="utf-8")))
        except (ValueError, TypeError, KeyError, IndexError, OSError) as error:
            self.editor.app.status.setText("Weave JSON - " + str(error))

    def apply_curve(self, target, c):
        c = deepcopy(c)
        if not isinstance(c, dict):
            raise ValueError("Expected a curve object")
        sections = c.pop("sections", None)
        checked_curve("Z", c)
        if sections is not None:
            checked_profile(dict(default_profile(), sections=sections, method=c["method"]))
        if target is self.editor.panel:
            target.remember()
            opts = target.data.setdefault("editing", {})
            old = target.data["sections"]
            rows = sections or [
                [h, min(400, x * 100), min(400, x * 100), float(evaluate(target.data, h)[2])]
                for h, x in c["rows"]
            ]
            if opts.get("start"):
                rows[0] = old[0]
            if opts.get("end"):
                rows[-1] = old[-1]
            if any(x != y for _, x, y, _ in rows):
                opts["link"] = False
            opts["symmetric"] = False
            target.data.update(sections=rows, method=c["method"])
            target.index = 0
        else:
            target.remember()
            if target.key in PERIODIC:
                c["rows"][-1][1] = c["rows"][0][1]
            target.curve = c
            target.index = len(c["rows"]) // 2
        target.plot.fit()
        target.apply()
        for combo in self.libraries:
            combo.setCurrentIndex(0)

    def bind(self, tr):
        self.busy = True
        e = self.editor
        d = e.design
        self.tr = tr
        e.thickness_group.setTitle("De\u011fi\u015fken tel kal\u0131nl\u0131\u011f\u0131" if tr else "Variable wire thickness")
        e.fem_group.setTitle("RustFEM")
        for w, en, t in self.captions:
            w.setText(t if tr else en)
        for box in self.libraries:
            names = (
                "\xd6zel",
                "Sabit",
                "Artan",
                "Azalan",
                "Merkez",
                "U\xe7lar",
                "Kum saati",
                "Sin\xfcs",
                "Gauss",
                "\xdcstel",
                "Logaritmik",
                "Asimetrik",
            )
            for i, text in enumerate(names if tr else ("Custom", *PRESETS)):
                box.setItemText(i, text)
        self.axis.setCurrentText(d["axis"])
        self.units.setCurrentIndex(2 if d["percent"] else int(d["mm"]))
        self.units.setItemText(0, "Otomatik" if tr else "Auto")
        for i, t in enumerate(
            ("Kapal\u0131", "Yo\u011funluk", "Kal\u0131nl\u0131k") if tr else ("Off", "Density", "Thickness")
        ):
            self.color.setItemText(i, t)
        self.color.setCurrentIndex(d["color"])
        self.overlay.setChecked(d["overlay"])
        self.overlay.setToolTip(
            "Profil, Yo\u011funluk veya \u00d6rg\u00fc panelini a\xe7\u0131n."
            if tr
            else "Open Profile, Density or Weave."
        )
        self.adaptive.setChecked(d["adaptive"])
        self.counts.setText(
            ("B\xf6lmeler " if tr else "Divisions ") + " \xd7 ".join(map(str, e.network_args[2]))
        )
        self.counts.setVisible(d["adaptive"])
        self.minimum.setMaximum(10000)
        self.maximum.setMinimum(MIN_SIZE_MM)
        for (key, i), field in self.controls.items():
            values = d["plates"][int(key[-1])] if key.startswith("plate") else d[key]
            field.setValue(values[i])
        self.minimum.setMaximum(d["limits"][1])
        self.maximum.setMinimum(d["limits"][0])
        for f in self.polar:
            f.parentWidget().setVisible(e.shape == "Sphere")
        for i, box in enumerate(self.faces):
            box.parentWidget().setVisible(e.shape in ("Cube", "Box"))
            labels = ("Otomatik", "A\xe7\u0131k", *TR_PATTERNS) if tr else ("Auto", "Open", *EN_PATTERNS)
            for k, mode in enumerate(pattern_menu(SIDES, d["sides"][i])):
                box.setItemText(k, labels[SIDES.index(mode)])
                box.setItemData(k, mode)
            size_pattern_menu(box)
            box.setCurrentIndex(box.findData(d["sides"][i]))
        for i, widgets in enumerate(self.plates_ui):
            for f in widgets:
                f.parentWidget().setVisible(i < len(e.caps))
        for field, value in zip(self.fem, d["fem"]):
            field.setValue(value)
        self.material.setValue(d["material"])
        self.gap.setValue(d["clearance"])
        self.thick.bind(d["thickness"], tr)
        self.busy = False

    def changed(self):
        if self.busy:
            return
        e = self.editor
        d = e.design
        d.update(
            axis=self.axis.currentText(),
            percent=self.units.currentIndex() == 2,
            mm=self.units.currentIndex() == 1,
            color=self.color.currentIndex(),
            overlay=self.overlay.isChecked(),
            adaptive=self.adaptive.isChecked(),
        )
        d["sides"] = [c.currentData() for c in self.faces]
        for (key, i), field in self.controls.items():
            values = d["plates"][int(key[-1])] if key.startswith("plate") else d[key]
            values[i] = field.value()
        e.rebuild()

    def visual_changed(self):
        if not self.busy:
            self.editor.design.update(color=self.color.currentIndex(), overlay=self.overlay.isChecked())
            self.editor.view.update()

    def solid_options(self):
        return {k: self.editor.design[k] for k in ("thickness", "limits", "tips", "plates")}

    def plates(self):
        e = self.editor

        def transform(p):
            local = deform(p[:, e.order], e.local_size[2], e.effective_profile)
            from core.weave_sketch import transform as sketch_transform
            return e.ffd.transform(sketch_transform(local[:, e.inverse], e.sketch.spec))

        return plate_frames(e.shape, e.size, e.design, transform)

    def report_change(self):
        if not self.busy:
            self.editor.design.update(material=self.material.value(), clearance=self.gap.value())
            self.summary()

    def clear_results(self):
        self.graph.hide()
        self.results.clear()
        self.fem_status.clear()

    def summary(self, *, units_only=False):
        e = self.editor
        if not units_only:
            self.scan_revision = getattr(self, "scan_revision", 0) + 1
            self.diagnostics.clear()
        paths = list(e.solid.paths())
        if paths:
            points = np.concatenate(paths)
            length = np.linalg.norm(np.diff(points, axis=0), axis=1)
            length[np.cumsum([len(p) for p in paths])[:-1] - 1] = 0
            total = length.sum()
        else:
            total = 0
        self.statistics.setText(
            (
                f"{len(e.nodes) - e.links.merged} d\xfc\u011f\xfcm \xb7 {len(paths)} tel"
                if self.tr
                else f"{len(e.nodes) - e.links.merged} nodes \xb7 {len(paths)} strands"
            )
            + f" \xb7 {measurement(total*e.unit_factor)} {e.unit}"
        )
        if not e.solid.current():
            self.clear_results()
            return
        model = e.app.current_model
        stats = model.stats
        mass = stats.solid_volume * e.design["material"] / 1000
        self.results.setText(
            (
                ("Geometri hacmi" if self.tr else "Geometry volume")
                + f" {measurement(model.profile['reference_volume']*e.unit_factor**3)} {e.unit}\xb3\n"
                + ("Kat\u0131" if self.tr else "Solid")
                + " "
                + f"{measurement(stats.solid_volume*e.unit_factor**3)} {e.unit}\xb3 \xb7 {measurement(mass, 3)} g\n"
                + ("Ba\u011f\u0131l yo\u011funluk" if self.tr else "Relative density")
                + f" {stats.relative_density:.2%}\n"
                + ("G\xf6zeneklilik" if self.tr else "Porosity")
                + (
                    f" {stats.porosity:.2%}"
                    if stats.relative_density <= 1
                    else (
                        " hesaplanamaz. Kat\u0131 hacmi referans\u0131 a\u015f\u0131yor."
                        if self.tr
                        else " unavailable. Solid volume exceeds the reference."
                    )
                )
            )
        )
        z = model.profile["section_z"]
        self.graph.values = model.profile["section_density"]
        if not z:
            self.graph.hide()
            return
        self.graph.caption = f"Z ({e.unit})   {z[0]*e.unit_factor:.5g} \u2026 {z[-1]*e.unit_factor:.5g}    max {max(self.graph.values):.1%}"
        self.graph.show()
        self.graph.update()

    def check_gap(self):
        e = self.editor
        revision = self.scan_revision
        paths = [p.copy() for p in e.solid.paths()]
        spec = e.solid.settings()
        # Bound the entire profile, including peaks between the sampled path endpoints.
        scale = max(1, spec.top / 100)
        if variable(e.design):
            scale *= max(1, max(e.design["tips"]) / 100)
            for key, curve in e.design["thickness"]["curves"].items():
                if curve["enabled"]:
                    scale *= curve_values(curve, key, np.linspace(0, 100, 2001)).max()
            scale = np.clip(scale * spec.width, *e.design["limits"]) / spec.width
        radius = np.linalg.norm(spec.axes) if spec.section in ("Square", "Rectangle") else max(spec.axes)
        width = max(spec.joint, 2 * radius * scale)
        gap = e.design["clearance"]
        self.diagnostics.setText("\u2026")

        def done(result):
            if revision != self.scan_revision:
                return
            a, b = result
            self.diagnostics.setText(
                (
                    f"Olas\u0131 \xe7ak\u0131\u015fma {a} \xb7 Aral\u0131k ihlali {b}"
                    if self.tr
                    else f"Possible overlaps {a} \xb7 Gap violations {b}"
                )
            )

        e.app.submit_background(
            "weave-spacing", lambda: clearance(paths, width, gap), done, self.diagnostics.setText
        )

    def fem_change(self):
        if not self.busy:
            self.editor.design["fem"] = [f.value() for f in self.fem]
            self.fem_status.clear()

    def fem_output(self, kind):
        from services.weave_fem import export_tets, solve, solver_path, voxel_mesh

        e = self.editor
        solving = kind == "fem"
        exe = solver_path() if solving else None
        if solving and not exe:
            exe = get_open_file_name(e.app, "RustFEM", "rustfem.exe", "RustFEM (rustfem.exe rustfem)")
            if not exe:
                return
        suffix = "json" if solving else "vtu"
        dest = get_save_file_name(e.app, "RustFEM", "weave_fem." + suffix, f"RustFEM (*.{suffix})")
        if not dest:
            return
        model = e.app.current_model
        vertices, faces = model.vertices.copy(), model.faces.copy()
        settings = tuple(e.design["fem"])
        pitch, young, nu, strain = settings
        tr = self.tr

        def build():
            pts, cells = voxel_mesh(vertices, faces, pitch)
            info = (
                f"{len(pts)} "
                + ("d\u00fc\u011f\xfcm" if tr else "nodes")
                + f" \xb7 {measurement(len(cells) * pitch**3, 3)} mm\xb3"
            )
            if solving:
                report = solve(exe, dest, pts, cells, young, nu, strain)
                return (
                    info
                    + f"\n{len(cells)} HEX8 \xb7 {report['reaction_n']:.4g} N \xb7 \u03c3VM max {report['max_von_mises_mpa']:.4g} MPa"
                )
            export_tets(dest, pts, cells)
            return info + f" \xb7 {len(cells) * 6} TET4"

        def finish(message):
            for b in self.fem_buttons:
                b.setEnabled(True)
            if model is e.app.current_model and tuple(e.design["fem"]) == settings and e.solid.current():
                self.fem_status.setText(str(message))
                if self.fem_status.isVisible() and e.workbench:
                    from PySide6.QtCore import QTimer

                    QTimer.singleShot(
                        0, self.fem_status, lambda: e.workbench.scroll.ensureWidgetVisible(self.fem_status)
                    )
            e.app.status.setText(str(message).replace("\n", "   "))

        for b in self.fem_buttons:
            b.setEnabled(False)
        self.fem_status.setText("RustFEM ...")
        e.app.submit_background("weave-fem", build, finish, finish)

    def output(self, kind):
        e = self.editor
        if kind == "json":
            name = get_save_file_name(e.app, "Weave", "weave.json", "JSON (*.json)")
            if name:
                pairs = [
                    *sorted(e.edges),
                    *(tuple(dict.fromkeys(e.links.ids[list(key)])) for key in e.curves),
                ]
                try:
                    export_graph(name, e.nodes, pairs, list(e.solid.paths()), e.solid.settings(), e.design)
                except (OSError, ValueError) as ex:
                    e.app.status.setText(str(ex))
            return
        if not e.solid.current():
            e.solid.info.setText(
                "\xd6nce kat\u0131 olu\u015fturun." if self.tr else "Generate the solid first."
            )
            return
        if kind in ("vtu", "fem"):
            self.fem_output(kind)
        elif kind == "rust":
            e.app.send_to_rustmech()
        elif kind == "step":
            e.app.save_current_step_solid()
        else:
            from services.mesh_exporter import export_model_mesh

            name = get_save_file_name(e.app, "Weave", "weave.stl", "STL (*.stl)")
            if name:
                try:
                    export_model_mesh(name, e.app.current_model, "STL")
                except (OSError, ValueError) as ex:
                    e.app.status.setText(str(ex))
