"""TPMS page entry point and its Custom Field inspector."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QWidget,
)

from core.libraries import extract_equation_parameters, parse_custom_parameters
from localization import PAGE_TITLES
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.collapsible_group_box import create_collapsible_group_box
from ui_components.equation_editor_factory import create_custom_equation_editor
from ui_components.gui_slices import drain_slices

_SLIDER_MIN = -500
_SLIDER_MAX = 500
_SLIDER_SCALE = 100


from modules.tpms.morph_page import MorphPageMixin


class TPMSPageMixin(MorphPageMixin):
    def _create_custom_field_page(self):
        return drain_slices(self._create_custom_field_page_steps())

    def _create_custom_field_page_steps(self):
        scroll, _, layout = self._make_scroll_page()
        mode = "Custom Field"
        title, subtitle = self._add_mode_page_header(
            layout,
            mode,
            "Build scalar-field geometry from your own implicit equation and parameters.",
            coordinate_selector=True,
        )

        live_toggle = self._add_header_live_toggle(mode)
        yield

        equation_group = self._make_group("Equation Studio")
        eq_layout = equation_group.layout()

        name_row = QHBoxLayout()
        name_label = QLabel("Model Name")
        name_label.setMinimumWidth(108)
        name_input = QLineEdit("Custom Field")
        self.app.inputs["cf_name"] = name_input
        self.app.input_meta["cf_name"] = {"label": name_label, "unit": None, "base_text": "Model Name"}
        name_row.addWidget(name_label)
        name_row.addStretch()
        name_row.addWidget(name_input)
        eq_layout.addLayout(name_row)

        equation_label = QLabel("Equation")
        equation_label.setStyleSheet("font-weight: 600;")
        eq_layout.addWidget(equation_label)
        equation_editor = create_custom_equation_editor("A*sin(X) + B*cos(Y) + sin(Z) - T")
        self.app.inputs["Custom Field_custom_eq"] = equation_editor
        eq_layout.addWidget(equation_editor)

        params_label = QLabel("Parameters")
        params_label.setStyleSheet("font-weight: 600;")
        eq_layout.addWidget(params_label)
        params_editor = QPlainTextEdit()
        params_editor.setPlaceholderText("A = 1.0\nB = 1.0\nT = 0.2")
        params_editor.setMaximumHeight(78)
        self.app.inputs["cf_params"] = params_editor
        eq_layout.addWidget(params_editor)
        yield
        self._add_custom_equation_save_row(eq_layout, name_input, equation_editor, params_editor)

        sliders_group = create_collapsible_group_box("Parameter Sliders")
        sliders_inner = sliders_group.layout()
        sliders_inner.setSpacing(3)
        sliders_group.setVisible(False)
        eq_layout.addWidget(sliders_group)

        self.app.cf_sliders_group = sliders_group
        self.app.cf_sliders_inner = sliders_inner
        self.app.cf_slider_widgets = {}

        def _update_params_editor():
            lines = [
                f"{name} = {slider.value() / _SLIDER_SCALE:.2f}"
                for name, (slider, _lbl) in self.app.cf_slider_widgets.items()
            ]
            params_editor.blockSignals(True)
            params_editor.setPlainText("\n".join(lines))
            params_editor.blockSignals(False)

        def _on_slider_changed():
            _update_params_editor()
            self.app.schedule_slider_preview("Custom Field")

        def _rebuild_sliders():
            expr = equation_editor.toPlainText().strip()
            param_names = extract_equation_parameters(expr)
            existing = set(self.app.cf_slider_widgets.keys())
            if existing == set(param_names):
                return
            preserved = {
                name: slider.value() / _SLIDER_SCALE
                for name, (slider, _lbl) in self.app.cf_slider_widgets.items()
                if name in param_names
            }
            try:
                editor_params = parse_custom_parameters(params_editor.toPlainText())
            except Exception:
                editor_params = {}
            while self.app.cf_sliders_inner.count():
                item = self.app.cf_sliders_inner.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            self.app.cf_slider_widgets.clear()
            if not param_names:
                self.app.cf_sliders_group.setVisible(False)
                return
            self.app.cf_sliders_group.setVisible(True)
            for name in param_names:
                raw = preserved.get(name, editor_params.get(name, 1.0))
                init_int = int(max(_SLIDER_MIN, min(_SLIDER_MAX, raw * _SLIDER_SCALE)))
                row_w = QWidget()
                row = QHBoxLayout(row_w)
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(6)
                name_lbl = QLabel(name)
                name_lbl.setFixedWidth(44)
                name_lbl.setStyleSheet("font-weight: 600;")
                slider = _NoScrollSlider(Qt.Horizontal)
                slider.setRange(_SLIDER_MIN, _SLIDER_MAX)
                slider.setValue(init_int)
                val_lbl = QLabel(f"{init_int / _SLIDER_SCALE:.2f}")
                val_lbl.setFixedWidth(42)
                val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

                def _make_conn(s, lbl):
                    def _on_val(v):
                        lbl.setText(f"{v / _SLIDER_SCALE:.2f}")
                        _on_slider_changed()
                    s.valueChanged.connect(_on_val)

                _make_conn(slider, val_lbl)
                row.addWidget(name_lbl)
                row.addWidget(slider)
                row.addWidget(val_lbl)
                self.app.cf_sliders_inner.addWidget(row_w)
                self.app.cf_slider_widgets[name] = (slider, val_lbl)
            _update_params_editor()

        rebuild_timer = QTimer()
        rebuild_timer.setSingleShot(True)
        rebuild_timer.setInterval(400)
        rebuild_timer.timeout.connect(_rebuild_sliders)
        self.app._cf_slider_rebuild_timer = rebuild_timer
        equation_editor.textChanged.connect(rebuild_timer.start)

        self.app.inputs[self.app.live_preview_policy.toggle_key(mode)] = live_toggle
        layout.addWidget(equation_group)
        yield

        parameters = self._make_group(PAGE_TITLES["EN"]["parameters"])
        parameters_layout = parameters.layout()
        self._add_density_mode_input(
            parameters_layout,
            "Custom Field",
            "cf_density",
            "Relative Density",
            density_default=30,
            thickness_default=1.0,
        )
        self.add_input(parameters_layout, "cf_cell", "Unit Cell Size", 1, "mm")
        unit_cell_group = self._build_unit_cell_group(mode, ["cf_cell"])
        if unit_cell_group is not None:
            layout.addWidget(unit_cell_group)
        layout.addWidget(parameters)
        yield

        sample = self._make_group(PAGE_TITLES["EN"]["sample"])
        sample_layout = sample.layout()
        self.add_input(sample_layout, "Custom Field_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(sample_layout, "Custom Field_radius", "Radius", 1, "mm")
        yield
        self.add_input(sample_layout, "Custom Field_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
        self.add_input(sample_layout, "Custom Field_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
        self.add_input(sample_layout, "Custom Field_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
        self.add_input(sample_layout, "Custom Field_mesh", "Mesh Spacing", 0.05, "mm")
        sample_layout.addWidget(self._create_sandwich_row(mode, default_thickness=1.0))
        yield
        self.app.inputs["Custom Field_bound"].currentTextChanged.connect(
            lambda _, m=mode: self.app.update_radius_state(m)
        )
        layout.addWidget(sample)
        twist_group = self._add_twist_fields(mode)
        layout.addWidget(twist_group)
        yield

        for widget in [
            name_input,
            equation_editor,
            params_editor,
            live_toggle,
            self.app.inputs["cf_density"],
            self.app.inputs["cf_cell"],
            self.app.inputs["Custom Field_lx"],
            self.app.inputs["Custom Field_ly"],
            self.app.inputs["Custom Field_lz"],
            self.app.inputs["Custom Field_mesh"],
            self.app.inputs["Custom Field_sandwich_en"],
            self.app.inputs["Custom Field_sandwich_thk"],
            self.app.inputs["Custom Field_bound"],
            self.app.inputs["Custom Field_radius"],
        ]:
            self.app.register_live_preview_widget(widget, mode)

        for axis in ("x", "y", "z"):
            self.app.register_live_preview_widget(self.app.inputs[f"{mode}_sandwich_size_{axis}"], mode)

        self._activate_inline_live_sliders(
            mode,
            [
                "cf_density", "cf_cell", "Custom Field_radius",
                "Custom Field_lx", "Custom Field_ly", "Custom Field_lz",
                "Custom Field_mesh",
            ],
            live_toggle,
        )

        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": {
                "equation": equation_group,
                "unit_cell": unit_cell_group,
                "parameters": parameters,
                "twist": twist_group,
                "sample": sample,
            },
            "groups": [g for g in [equation_group, unit_cell_group, parameters, twist_group, sample] if g is not None],
        }
        self.app.update_radius_state(mode)
        layout.addStretch()
        return scroll



def page_steps(owner, mode, prepared=None):
    """Build TPMS through the shared structure form and sequential pipeline."""
    from modules.structures.pages import family_page_steps

    return (yield from family_page_steps(owner, mode, prepared))
