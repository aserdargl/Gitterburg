"""Parametric sleeve tools for the Weave inspector."""
import json

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QLabel, QCheckBox

from core.weave_wrap import FIELDS, checked, scan_sections
from core.weave_shape import default_profile
from core.weave_surfaces import SHAPES
from services.file_dialog_history import get_open_file_name
from .weave_shape_panel import WeaveForm


class WrapPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor, self.builder = editor, builder
        self.captions, self.controls, self.groups = [], {}, {}
        self.busy = False
        self.group("wrap", "Wrap", "Sarma")
        self.buttons([("Forearm", "\u00d6n kol ateli", self.preset),
                      ("STL / OBJ", "STL / OBJ", self.load)])
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.layout.addWidget(self.note)
        self.flag("scan_on", "Use scan", "Taramay\u0131 kullan")
        self.field("start", "Start (\u00b0)", "Ba\u015flang\u0131\u00e7 (\u00b0)")
        self.arc_input = self.combo(["", ""], "Lower arc input", "Alt sarma tan\u0131m\u0131")
        self.field("sweep", "Lower arc (\u00b0)", "Alt sarma (\u00b0)")
        self.finish = self.number("Lower end (\u00b0)", "Alt biti\u015f (\u00b0)", -355, 720)
        self.finish.valueChanged.connect(self.change_end)
        self.arc_input.currentIndexChanged.connect(self.show_arc_input)
        self.show_arc_input()
        self.field("upper", "Upper arc (\u00b0)", "\u00dcst sarma (\u00b0)")
        self.flag("symmetric", "Symmetric opening", "Simetrik a\u00e7\u0131kl\u0131k")
        self.field("twist", "Upper shift (\u00b0)", "\u00dcst kayma (\u00b0)")
        self.field("offset", "Radial offset (mm)", "Radyal ofset (mm)")
        self.end = QLabel()
        self.layout.addWidget(self.end)
        self.group("cut", "Cut", "Kesim")
        self.flag("cut", "Cut out cells", "H\u00fccreleri kes")
        self.flag("oval", "Oval (off = rectangle)", "Oval (kapal\u0131ysa dikd\u00f6rtgen)")
        self.field("across", "Across (%)", "\u00c7evre (%)")
        self.field("along", "Along (%)", "Boy (%)")
        self.field("width", "Width (%)", "Geni\u015flik (%)")
        self.field("height", "Height (%)", "Y\u00fckseklik (%)")
        self.group("frame", "Frame", "\u00c7er\u00e7eve")
        self.flag("rim", "Top and bottom", "Alt ve \u00fcst kenar")
        self.flag("rails", "Side rails", "Yan kenarlar")
        self.group("straps", "Strap loops", "Kay\u0131\u015f halkalar\u0131")
        self.flag("straps", "Paired loops", "Kar\u015f\u0131l\u0131kl\u0131 halkalar")
        self.field("count", "Pairs", "\u00c7ift say\u0131s\u0131")
        self.field("length", "Target span (mm)", "Hedef boy (mm)")
        self.field("rise", "Rise (mm)", "Y\u00fckseklik (mm)")
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.layout.addWidget(self.hint)

    def group(self, key, en, tr):
        group = self.groups[key] = self.builder._make_group(en)
        self.layout = group.layout()
        self.captions.append((group, en, tr))

    def field(self, key, en, tr):
        _, low, high = FIELDS[key]
        control = self.controls[key] = self.number(en, tr, low, high, 0 if key == "count" else 2)
        control.valueChanged.connect(self.changed)

    def flag(self, key, en, tr):
        control = self.controls[key] = QCheckBox()
        self.caption(control, en, tr)
        self.layout.addWidget(control)
        control.toggled.connect(self.changed)

    def show_arc_input(self):
        by_end = self.arc_input.currentIndex() == 1
        self.controls["sweep"].parentWidget().setVisible(not by_end)
        self.finish.parentWidget().setVisible(by_end)

    def bind(self, tr):
        self.busy = True
        self.arc_input.setItemText(0, "A\u00e7\u0131" if tr else "Sweep")
        self.arc_input.setItemText(1, "Biti\u015f" if tr else "End")
        for widget, en, turkish in self.captions:
            label = turkish if tr else en
            if widget in self.groups.values():
                widget.setTitle(label)
            else:
                widget.setText(label)
        for key, control in self.controls.items():
            if isinstance(control, QCheckBox):
                control.setChecked(self.data[key])
            else:
                control.setValue(self.data[key])
                control.setAccessibleName(control.caption.text())
        self.controls["scan_on"].setEnabled(self.data["scan"] is not None)
        self.controls["twist"].setEnabled(not self.data["symmetric"])
        c = self.data
        end = c["start"]+c["sweep"]
        self.finish.setValue(end)
        self.finish.setAccessibleName(self.finish.caption.text())
        top = end + ((c["upper"]-c["sweep"])/2 if c["symmetric"] else c["upper"]-c["sweep"]+c["twist"])
        self.end.setText(("Biti\u015f (alt / \u00fcst)" if tr else "End (lower / upper)") + f"  {end:g}\u00b0 / {top:g}\u00b0")
        self.show_unit()
        self.hint.setText(("A\u00e7\u0131k sarmada halkalar katmanlara oturur. Kesim yan h\u00fccreleri korur." if tr else
                           "Loops snap to layers on open wraps. Cuts preserve side cells."))
        self.busy = False

    def show_unit(self):
        tr = self.editor.app.current_language == "TR"
        self.note.setText(("Z ekseninde, mm. Tarama d\u0131\u015f konturu kullan\u0131l\u0131r." if tr else
                           "Z axis, mm. Scans use the outer contour.").replace("mm", self.editor.unit))

    def change_end(self, value):
        if self.busy:
            return
        arc = (value-self.data["start"]) % 360
        self.data["sweep"] = max(5, arc or 360)
        self.activate()

    def changed(self):
        if self.busy:
            return
        for key, control in self.controls.items():
            self.data[key] = control.isChecked() if isinstance(control, QCheckBox) else control.value()
        self.activate()

    def activate(self):
        e = self.editor
        if e.shape != "Wrap":
            e.wrap_alternate = e.values()
        e.add_features(["wrap"])
        e.suppressed.discard("wrap")
        with QSignalBlocker(e.fields[0]):
            e.fields[0].setCurrentIndex(SHAPES.index("Wrap"))
        e.rebuild()

    def effective(self):
        e = self.editor
        cfg = self.data.copy()
        if "wrap" in e.inactive and "wrap" not in e.suppressed:
            return checked({})
        if "wrap" in e.suppressed:
            return checked(dict(sweep=360, upper=360, start=0))
        for name, fields in (("cut", ("cut",)), ("frame", ("rim","rails")), ("straps", ("straps",))):
            if name in e.inactive or name not in e.features:
                for key in fields:
                    cfg[key] = False
        return cfg

    def key(self):
        # Preserve spline indices across dimension edits but isolate distinct cut and loop layouts.
        c = self.effective()
        layout = {name: 360 if c[name] == 360 else 280 for name in ("sweep", "upper")}
        if c["cut"]:
            layout.update(cut=True, oval=c["oval"])
            layout.update({k:float(c[k]) for k in ("across","along","width","height")})
        if c["straps"]:
            layout.update(straps=True, count=int(c["count"]))
        return json.dumps(layout, sort_keys=True)

    def preset(self):
        e = self.editor
        self.data = checked(dict(scan=self.data["scan"], sweep=265, upper=290, start=47.5, offset=2, rim=True, rails=True, straps=True))
        from .weave_pattern_controls import OVER_UNDER, checked_options, select_pattern
        e.pattern_options["Wrap"] = checked_options({"lift": 6})
        e.add_features(("profile","frame","straps"))
        e.suppressed.difference_update(("profile","frame","straps"))
        e.profiles["Wrap"] = dict(default_profile(), sections=[
            [0,100,100,0], [45,88,90,0], [82,69,73,0], [100,76,76,0]])
        with QSignalBlocker(e.fields[1]):
            select_pattern(e.fields[1], OVER_UNDER)
        self.resize((84, 68, 185, 20, 18))

    def resize(self, values):
        for field, value in zip(self.editor.fields[2:], values):
            with QSignalBlocker(field):
                field.setValue(value)
        self.activate()
        self.editor.view.reset()

    def load(self):
        e = self.editor
        path = get_open_file_name(e.app, "STL / OBJ", "", "Mesh (*.stl *.obj)", launcher=self.groups["wrap"])
        if not path:
            return
        try:
            size, rows = scan_sections(path)
        except Exception as exc:
            self.note.setText(("Z kesitleri okunamad\u0131. " if e.app.current_language == "TR" else
                               "Could not read Z sections. ") + str(exc))
            return
        self.data.update(scan=rows, scan_on=True)
        e.profiles["Wrap"] = default_profile()
        self.resize(size)
