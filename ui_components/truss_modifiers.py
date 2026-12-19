"""Branch-local property groups for truss field operations."""

from PySide6.QtWidgets import QCheckBox
from constants import SCHWARZ_DIAMOND_NAME, SCHWARZ_PRIMITIVE_NAME
from services.truss_chain import accepts
from .assembly_gradient_controls import AssemblyGradientControls
from .collapsible_group_box import CollapsibleGroupBox
from .gui_slices import drain_slices


class ModifierEditor:
    def __init__(self, tree, mode, key):
        self.app = app = tree.app
        self.key = key
        self.group = CollapsibleGroupBox(tree.label(key))
        self.group.use_compact_header()
        self.fields = {}
        if key == "Gradient":
            self.gradient = AssemblyGradientControls()
            drain_slices(self.gradient.build_steps(app, owner_mode=mode, family=tree.main_tab[0]))
            self.gradient.connect_dimensions()
            self.gradient.mode.currentTextChanged.connect(lambda text: tree.sync())
            self.group.layout().addWidget(self.gradient)
            self.fields = self.gradient.storage
            self.enabled = self.gradient.enabled
            if mode in ("Anisotropic", "Graded", "Hierarchic", "Hybrid"):
                self.gradient.mode.model().item(1).setEnabled(False)
        else:
            self.enabled = QCheckBox(tree.label(key))
            self.group.layout().addWidget(self.enabled)
            self.fields["enabled"] = self.enabled
            self._build()
        page = app.stacked_widget.widget(app.page_index_by_mode[mode])
        page.widget().layout().insertWidget(1, self.group)
        self.group.hide()
        for widget in self.fields.values():
            app.live_preview_signal_binder.connect(widget, lambda: app.schedule_live_preview(mode))
        self.enabled.toggled.connect(lambda checked: tree.sync())

    def field(self, name, label, default, unit="mm", options=None):
        # Use the same row builder as the standalone pages, with branch-owned storage.
        key = "truss_modifier_" + name
        self.app.page_builder.add_input(self.group.layout(), key, label, default, unit,
                                        is_dropdown=bool(options), combo_items=options)
        self.fields[name] = self.app.inputs.pop(key)
        self.app.input_meta.pop(key)

    def _build(self):
        if self.key == "Shift":
            self.field("shift_axis", "Shift Axis", "Z", "", ["X", "Y", "Z"])
            self.field("shift_angle", "Shift Angle", 30, "deg")
        elif self.key == "Anisotropic":
            for axis, value in zip("xyz", (1.5, 1.0, 0.5)):
                self.field("cell_" + axis, "Unit Cell Size " + axis.upper(), value)
        elif self.key == "Graded":
            for axis in "xyz":
                self.field(f"gr_{axis}s", axis.upper() + " Start", 0.5)
                self.field(f"gr_{axis}e", axis.upper() + " End", 2.0)
        elif self.key == "Hierarchic":
            self.field("secondary_cell", "Secondary Cell Size", 0.5)
            self.field("tpms_secondary", "Secondary TPMS", "Gyroid", "",
                       ["Gyroid", SCHWARZ_PRIMITIVE_NAME, SCHWARZ_DIAMOND_NAME])
            self.field("blend_ratio", "Blend Strength", 0.35, "0-1")
        elif self.key == "Wall Layers":
            self.field("center_gap_mm", "Gap", 0.1)

    def values(self):
        if self.key == "Gradient":
            return self.gradient.values()
        params = {k: w.currentText() if hasattr(w, "currentText") else float(w.text())
                  for k, w in self.fields.items() if k != "enabled"}
        if self.key == "Hierarchic":
            params["secondary_family"] = "tpms"
        if self.key == "Graded":
            params["grade_mode"] = "mm"
        return params

    def snapshot(self):
        return {k: self.app._serialize_widget_value(w) for k, w in self.fields.items()}

    def restore(self, saved):
        for key, widget in self.fields.items():
            self.app._apply_widget_value(widget, saved.get(key))


def restore_editors(tree, mode, keys, state):
    for key in keys:
        if key in tree.commands and accepts(mode, key) and (mode, key) != ("Normal", "Gradient"):
            editor = tree.ensure_editor(mode, key)
            editor.restore(state.get(key, {"enabled": True}))
