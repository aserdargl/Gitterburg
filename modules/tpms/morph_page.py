"""Compact inspector for the TPMS morph workspace; shared commands generate/export."""

from typing import Any, Callable

from PySide6.QtWidgets import QCheckBox, QLabel

from core.libraries import LATTICE_FUNCTIONS, TPMS_FUNCTIONS
from constants import SCHWARZ_DIAMOND_NAME
from modules.tpms.morph_density_controls import connect_morph_density_controls
from services.morph_porous import POROUS_MORPH
from services.tpms_morph_field import MORPH_MODE, VARIANTS
from ui_components.compact_inspector import PREVIOUS_SECTION_TITLES
from ui_components.gui_slices import drain_slices

PREFIX = "morph_"


def _extra_geometry(app):
    values = {}
    third = app.inputs["morph_material_3"]
    if third.currentIndex() > 0:
        values["morph_material_3"] = third.currentText()
        values["morph_third_ratio"] = app.get_val("morph_third_ratio")
    if any(app.inputs[f"morph_material_{i}"].currentText() in POROUS_MORPH for i in (1, 2, 3)):
        values["morph_porous_seed"] = app.get_val("morph_porous_seed")
    if any(app.inputs[f"morph_material_{i}"].currentText() in LATTICE_FUNCTIONS for i in (1, 2, 3)):
        values["morph_diameter"] = app.get_val("morph_diameter")
    if app.inputs["morph_material_1"].currentText() == "Re-Entrant":
        for name in ("angle", "inclined", "vertical", "diameter"):
            values[PREFIX + name] = app.get_val(PREFIX + name)
    if app.inputs["morph_independent_periods"].isChecked():
        values["morph_independent_periods"] = True
        for axis in "xyz":
            key = "morph_period_" + axis
            values[key] = app.get_val(key)
    return values


def field_key(key):
    suffix = {"length": "lx", "width": "ly", "height": "lz", "mesh": "mesh", "cell": "cell"}.get(key)
    return f"{MORPH_MODE}_{suffix}" if suffix else PREFIX + key


def _collect_morph_geometry(app):
    fixed_blend = app.inputs["morph_blend_mode"].currentIndex() == 1
    dimensions = {key: app.get_val(field_key(key)) for key in ("length", "width", "height", "cell")}
    return {
        **dimensions,
        "morph_start": 0. if fixed_blend else app.get_val("morph_start"),
        "morph_end": 1. if fixed_blend else app.get_val("morph_end"),
        "morph_amplitude": app.get_val("morph_amplitude"),
        **{f"morph_phase_{axis}": app.get_val(f"morph_phase_{axis}") for axis in "xyz"},
        "morph_phase_target": app.inputs["morph_phase_target"].currentIndex() + 1,
        "morph_fixed_blend": fixed_blend,
        "morph_blend_ratio": app.get_val("morph_blend_ratio") if fixed_blend else 50.,
        "morph_axis": app.inputs["morph_axis"].currentText(),
        "morph_variant": VARIANTS[app.inputs["morph_variant"].currentIndex()],
        "morph_phase_enabled": app.inputs["morph_phase_enabled"].isChecked(),
        "morph_full_transition": app.inputs["morph_extent"].currentIndex() == 1,
        **_extra_geometry(app),
        "morph_material_1": app.inputs["morph_material_1"].currentText(),
        "morph_material_2": app.inputs["morph_material_2"].currentText(),
        "morph_cell_2": dimensions["cell"],
        "tpms": (app.inputs["morph_material_2"].currentText()
                 if app.inputs["morph_material_1"].currentText() == "Re-Entrant"
                 else app.inputs["morph_material_1"].currentText()), "lattice_family": "tpms", "boundary": "Cuboid", "radius": 0.,
    }


def collect_morph_values(app):
    values = {
        **_collect_morph_geometry(app),
        "density": app.get_val("morph_density"),
        "mesh": app.get_val(field_key("mesh")),
        "morph_thickness": app.get_val("morph_thickness"),
        "morph_match_density": app.inputs["morph_match_density"].isChecked(),
    }
    return app._with_sandwich(MORPH_MODE, values)


class MorphPageMixin:
    app: Any
    _make_scroll_page: Callable[..., Any]
    _add_mode_page_header: Callable[..., Any]
    _make_group: Callable[..., Any]
    add_input: Callable[..., Any]

    def _create_morph_page(self):
        return drain_slices(self._create_morph_page_steps())

    def _create_morph_page_steps(self):
        def set_field_tooltip(key, text):
            self.app.inputs[key].setToolTip(text)
            # Keep help reachable on the label/row when the input is disabled.
            meta = self.app.input_meta.get(key, {})
            for part in ("label", "unit", "row"):
                widget = meta.get(part)
                if widget is not None:
                    widget.setToolTip(text)

        scroll, _, layout = self._make_scroll_page()
        title, subtitle = self._add_mode_page_header(
            layout, MORPH_MODE, "Blend TPMS, truss and porous structures with a graded transition or fixed weights.")
        title.setText("Morph")
        materials = self._make_group("Structure")
        sample = self._make_group("Sample and Boundary")
        for group in (materials, sample):
            group.setProperty(PREVIOUS_SECTION_TITLES, ["Dimensions", "Sample and Boundary"])
        geometry = self._make_group("Morphing")
        layout.addWidget(materials)
        layout.addWidget(sample)
        layout.addWidget(geometry)
        self.app.page_meta[MORPH_MODE] = {
            "title": title, "subtitle": subtitle,
            "section_titles": {"parameters": materials, "morph": geometry, "sample": sample},
            "groups": [materials, sample, geometry],
        }
        layout.addStretch()
        yield
        if getattr(self, "_incremental_page_build", False):
            yield from self.group_empty_inspector_steps(MORPH_MODE, scroll)
        choices = [*TPMS_FUNCTIONS, *LATTICE_FUNCTIONS, *POROUS_MORPH]
        for index, default in ((1, "Gyroid"), (2, SCHWARZ_DIAMOND_NAME), (3, "None")):
            items = ["None", *choices] if index == 3 else choices
            self.add_input(materials.layout(), f"morph_material_{index}", f"Material {index}",
                           is_dropdown=True, combo_items=items + (["Re-Entrant"] if index == 1 else []), wide=172)
            selector = self.app.inputs[f"morph_material_{index}"]
            selector.setCurrentText(default)
            selector.view().setMinimumWidth(190)
            set_field_tooltip(f"morph_material_{index}", "Choose a TPMS sheet, truss lattice or porous structure.")
            yield
        self.add_input(materials.layout(), "morph_porous_seed", "Porous seed", 42)
        set_field_tooltip("morph_porous_seed", "Use the same integer seed to repeat a porous pattern.")
        self.add_input(materials.layout(), "morph_third_ratio", "Material 3 weight", 25, "%")
        set_field_tooltip("morph_third_ratio", "Uniform field weight. Materials 1 and 2 share the remaining weight.")
        form = sample.layout()
        for key, label, value in (("length", "Length X", 30), ("width", "Width Y", 30),
                                  ("height", "Core height Z", 30), ("mesh", "Mesh spacing", .2)):
            self.add_input(form, field_key(key), label, value, "mm")
            yield
        self.app.inputs["morph_mesh_auto"] = self.app.input_meta[field_key("mesh")]["auto"]
        self.app.inputs["morph_mesh_auto"].setChecked(False)
        self.app.inputs[field_key("mesh")].setText("0.20")
        form = geometry.layout()
        self.add_input(materials.layout(), field_key("cell"), "Unit-cell size", 10, "mm")
        for key, label, value, unit in (
            ("angle", "Inward angle", 25, "deg"), ("inclined", "Inclined length", 5, "mm"),
            ("vertical", "Vertical length", 8, "mm"), ("diameter", "Strut diameter", 1, "mm"),
        ):
            self.add_input(materials.layout(), PREFIX + key, label, value, unit)
        set_field_tooltip("morph_angle", "Measured down from horizontal. Vertical length must exceed 2 L sin(angle).")
        set_field_tooltip("morph_diameter", "Fixed wall: actual diameter. Density matching: diameter at 1 mm wall thickness.")
        independent = QCheckBox("Material 2: independent XYZ periods")
        self.app.inputs["morph_independent_periods"] = independent
        materials.layout().addWidget(independent)
        for axis in "xyz":
            self.add_input(materials.layout(), "morph_period_" + axis, "Period " + axis.upper(), 10, "mm")
        self.add_input(form, "morph_blend_mode", "Blend mode", is_dropdown=True,
                       combo_items=["Graded transition", "Fixed blend"], wide=172)
        self.add_input(form, "morph_blend_ratio", "Blend ratio", 50, "%")
        set_field_tooltip("morph_blend_ratio",
                          "Contribution of the second structure within the first pair, uniform throughout the specimen. "
                          "50% means equal field weights; this is not a material volume fraction.")
        blend_summary = QLabel()
        blend_summary.setObjectName("morph_blend_summary")
        blend_summary.setWordWrap(True)
        form.addWidget(blend_summary)
        yield

        def update_blend_summary():
            try:
                ratio = float(self.app.inputs["morph_blend_ratio"].text())
                if not 0 <= ratio <= 100:
                    raise ValueError()
                first = self.app.inputs["morph_material_1"].currentText()
                second = self.app.inputs["morph_material_2"].currentText()
                third = self.app.inputs["morph_material_3"]
                share = float(self.app.inputs["morph_third_ratio"].text()) if third.currentIndex() > 0 else 0.
                if not 0 <= share <= 100:
                    raise ValueError()
                second_share = ratio * (100 - share) / 100
                summary = f"{first}: {100 - share - second_share:g}% / {second}: {second_share:g}%"
                blend_summary.setText(summary + (f" / {third.currentText()}: {share:g}%" if share else ""))
            except ValueError:
                blend_summary.setText("Enter a blend ratio from 0 to 100%.")

        self.app.inputs["morph_blend_ratio"].textChanged.connect(update_blend_summary)
        self.app.inputs["morph_third_ratio"].textChanged.connect(update_blend_summary)
        for index in (1, 2, 3):
            self.app.inputs[f"morph_material_{index}"].currentTextChanged.connect(update_blend_summary)
        update_blend_summary()
        yield
        self.add_input(form, "morph_variant", "Geometry mode", is_dropdown=True,
                       combo_items=["Normal", "Persistent phase", "Local phase"], wide=172)
        mode_hints = (
            "Normal: only fixed X/Y/Z phase shifts; Phase amplitude is inactive.",
            "Persistent phase: extra phase modulation grows toward the selected structure and persists beyond the transition.",
            "Local phase: extra phase modulation peaks within the transition and vanishes outside it. "
            "In Fixed blend, modulation is applied throughout the specimen.",
        )
        set_field_tooltip("morph_variant", "\n".join(mode_hints))
        for index, hint in enumerate(mode_hints):
            self.app.inputs["morph_variant"].setItemData(index, hint, 3)
        self.add_input(form, "morph_phase_target", "Apply phase to", is_dropdown=True,
                       combo_items=["Gyroid", SCHWARZ_DIAMOND_NAME], wide=172)
        self.app.inputs["morph_phase_target"].setCurrentIndex(1)
        set_field_tooltip("morph_phase_target",
                          "Choose which structure receives the fixed X/Y/Z shifts and extra phase modulation.")

        def update_phase_targets():
            target = self.app.inputs["morph_phase_target"]
            for index in range(2):
                name = self.app.inputs[f"morph_material_{index + 1}"].currentText()
                target.setItemText(index, name)
                target.setItemData(index, f"{name} - {'start' if index == 0 else 'end'} structure", 3)

        for index in (1, 2):
            self.app.inputs[f"morph_material_{index}"].currentTextChanged.connect(update_phase_targets)
        yield
        for axis in "xyz":
            self.add_input(form, f"morph_phase_{axis}", f"Phase shift {axis.upper()}", 0, "%")
            set_field_tooltip(f"morph_phase_{axis}",
                f"Fixed phase shift along {axis.upper()} for the selected structure, independent of the other axes.\n"
                "25% = quarter unit cell; 100% = one full period; 0% = no shift. Negative values reverse the shift.\n"
                "Works in all modes, even when phase modulation is off; separate from Phase amplitude.")
            yield
        self.add_input(form, "morph_axis", "Transition direction", is_dropdown=True, combo_items=["Z", "X", "Y"])
        set_field_tooltip("morph_axis",
                          "Direction of the transition from material 1 to material 2; independent of the phase shift axes.")
        self.add_input(form, "morph_extent", "Transition extent", is_dropdown=True,
                       combo_items=["Custom", "Full specimen"])
        self.app.inputs["morph_extent"].setToolTip(
            "Full specimen: the complete sample is a smooth material 1 to material 2 transition. "
            "Start and End track the selected axis length. Edit either endpoint to return to Custom.")
        for key, label, value, unit in (
            ("start", "Transition start", 10, "mm"), ("end", "Transition end", 20, "mm"),
            ("amplitude", "Phase amplitude", .6, "rad"),
        ):
            self.add_input(form, PREFIX + key, label, value, unit)
            yield
        for key, text in (("phase_enabled", "Enable phase modulation"),
                          ("match_density", "Match relative density")):
            check = QCheckBox(text)
            check.setChecked(True)
            self.app.inputs[PREFIX + key] = check
            (form if key == "phase_enabled" else materials.layout()).addWidget(check)
        self.app.inputs["morph_phase_enabled"].setToolTip(
            "Enable extra spatial phase modulation in Persistent phase or Local phase mode.\n"
            "Fixed X/Y/Z phase shifts remain active when unchecked. Normal mode has no extra modulation.")
        density, thickness = self._add_density_thickness_row(
            materials.layout(), "morph_density", "morph_thickness", "Target density", 30, 1, input_width=64,
        )
        density.setValidator(self._numeric_input_validator("morph_density", "%"))
        thickness.setValidator(self._numeric_input_validator("morph_thickness", "mm"))
        density_hint = QLabel()
        density_hint.setWordWrap(True)
        density_hint.setObjectName("morph_density_hint")
        materials.layout().addWidget(density_hint)
        yield

        sample.layout().addWidget((yield from self._create_sandwich_row_steps(MORPH_MODE)))
        yield

        def update_phase_controls():
            enabled = (self.app.inputs["morph_variant"].currentIndex() > 0
                       and self.app.inputs["morph_phase_enabled"].isChecked())
            self.app.inputs["morph_amplitude"].setEnabled(enabled)
            if self.app.inputs["morph_variant"].currentIndex() == 0:
                reason = "Inactive in Normal mode. Choose Persistent phase or Local phase to use it."
            elif not enabled:
                reason = "Inactive: check Enable phase modulation to use it."
            else:
                reason = "0 rad = no extra modulation; larger values produce stronger modulation."
            set_field_tooltip("morph_amplitude",
                "Strength of the extra spatial phase modulation, in radians; separate from fixed X/Y/Z shifts.\n"
                + reason)

        def update_structure(*_):
            hybrid = self.app.inputs["morph_material_1"].currentText() == "Re-Entrant"
            names = [self.app.inputs[f"morph_material_{i}"].currentText() for i in (1, 2, 3)]
            for index, name in enumerate(names, 1):
                family = "TPMS" if name in TPMS_FUNCTIONS else "Truss Lattice"
                if name in POROUS_MORPH:
                    family = "Porous"
                self.app.input_meta[f"morph_material_{index}"]["unit"].setText(
                    family if name != "None" else "Optional")
            self.app.input_meta["morph_porous_seed"]["row"].setVisible(any(n in POROUS_MORPH for n in names))
            self.app.input_meta["morph_third_ratio"]["row"].setVisible(names[2] != "None")
            self.app.input_meta["morph_diameter"]["row"].setVisible(
                hybrid or any(name in LATTICE_FUNCTIONS for name in names))
            for key in ("angle", "inclined", "vertical"):
                self.app.input_meta[PREFIX + key]["row"].setVisible(hybrid)
            for axis in "xyz":
                self.app.input_meta["morph_period_" + axis]["row"].setVisible(independent.isChecked())
            target = self.app.inputs["morph_phase_target"]
            if hybrid:
                target.setCurrentIndex(1)
            target.setEnabled(not hybrid)

        independent.toggled.connect(update_structure)
        for index in (1, 2, 3):
            self.app.inputs[f"morph_material_{index}"].currentTextChanged.connect(update_structure)
        update_structure()
        self.app.inputs["morph_variant"].currentIndexChanged.connect(update_phase_controls)
        self.app.inputs["morph_phase_enabled"].toggled.connect(update_phase_controls)
        update_phase_controls()

        from modules.tpms.morph_transition_controls import connect_transition_controls
        connect_transition_controls(self.app, geometry.layout(), field_key)
        connect_morph_density_controls(
            self.app, density_hint, field_key, lambda: _collect_morph_geometry(self.app))
        return scroll

