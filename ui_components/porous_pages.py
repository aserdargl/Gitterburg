from PySide6.QtWidgets import QCheckBox, QGridLayout, QLabel

from localization import PAGE_TITLES
from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from .collapsible_group_box import create_collapsible_group_box


class PorousPageMixin:
    def _create_boundary_layers_group(self, mode: str):
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QCheckBox, QComboBox, QLineEdit
        from PySide6.QtGui import QDoubleValidator, QLocale

        group = create_collapsible_group_box("Boundary Layers")
        layout = group.layout()

        enable_layout = QHBoxLayout()
        enable_cb = QCheckBox("Enable Boundary Layers")
        self.app.inputs[f"{mode}_boundary_layers_en"] = enable_cb
        enable_layout.addWidget(enable_cb)
        layout.addLayout(enable_layout)

        dir_layout = QHBoxLayout()
        dir_lbl = QLabel("Direction")
        dir_combo = QComboBox()
        dir_combo.addItems(["Outward", "Inward"])
        self.app.inputs[f"{mode}_boundary_layer_direction"] = dir_combo
        dir_layout.addWidget(dir_lbl)
        dir_layout.addWidget(dir_combo)
        layout.addLayout(dir_layout)

        thick_layout = QHBoxLayout()
        thick_lbl = QLabel("Thickness")
        thick_field = QLineEdit("1.0")
        validator = QDoubleValidator(0.01, 100.0, 2)
        validator.setLocale(QLocale(QLocale.C))
        thick_field.setValidator(validator)
        self.app.inputs[f"{mode}_boundary_layer_thickness"] = thick_field
        thick_layout.addWidget(thick_lbl)
        thick_layout.addWidget(thick_field)
        layout.addLayout(thick_layout)

        sides_layout = QGridLayout()
        xmin_cb = QCheckBox("X Min")
        xmax_cb = QCheckBox("X Max")
        ymin_cb = QCheckBox("Y Min")
        ymax_cb = QCheckBox("Y Max")
        zmin_cb = QCheckBox("Z Min")
        zmax_cb = QCheckBox("Z Max")
        radial_cb = QCheckBox("Radial")
        sphere_cb = QCheckBox("Sphere")

        self.app.inputs[f"{mode}_boundary_layer_xmin"] = xmin_cb
        self.app.inputs[f"{mode}_boundary_layer_xmax"] = xmax_cb
        self.app.inputs[f"{mode}_boundary_layer_ymin"] = ymin_cb
        self.app.inputs[f"{mode}_boundary_layer_ymax"] = ymax_cb
        self.app.inputs[f"{mode}_boundary_layer_zmin"] = zmin_cb
        self.app.inputs[f"{mode}_boundary_layer_zmax"] = zmax_cb
        self.app.inputs[f"{mode}_boundary_layer_radial"] = radial_cb
        self.app.inputs[f"{mode}_boundary_layer_sphere"] = sphere_cb

        sides_layout.addWidget(xmin_cb, 0, 0)
        sides_layout.addWidget(xmax_cb, 0, 1)
        sides_layout.addWidget(ymin_cb, 1, 0)
        sides_layout.addWidget(ymax_cb, 1, 1)
        sides_layout.addWidget(zmin_cb, 2, 0)
        sides_layout.addWidget(zmax_cb, 2, 1)
        sides_layout.addWidget(radial_cb, 3, 0)
        sides_layout.addWidget(sphere_cb, 3, 1)

        layout.addLayout(sides_layout)

        def _sync(state):
            enabled = bool(state)
            dir_combo.setEnabled(enabled)
            thick_field.setEnabled(enabled)
            for cb in (xmin_cb, xmax_cb, ymin_cb, ymax_cb, zmin_cb, zmax_cb, radial_cb, sphere_cb):
                cb.setEnabled(enabled)

        enable_cb.toggled.connect(_sync)
        _sync(False)

        return group

    def _porous_live_modes(self) -> set[str]:
        return {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam", *ADVANCED_POROUS_MODES}

    def _create_advanced_porous_page(self, mode):
        generator = get_advanced_porous_generator(mode)
        scroll, _, layout = self._make_scroll_page()
        title, subtitle = self._add_mode_page_header(layout, mode, self._subtitle_for_mode(mode))

        parameters = self._make_group(PAGE_TITLES["EN"]["parameters"])
        params_layout = parameters.layout()
        self.add_input(params_layout, f"{mode}_dens", "Relative Density", 30, "%")
        for parameter in generator.parameter_definitions():
            self._add_advanced_porous_parameter(params_layout, mode, parameter)
        layout.addWidget(parameters)

        sample = self._make_group(PAGE_TITLES["EN"]["dimensions"])
        sample_layout = sample.layout()
        self.add_input(sample_layout, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(sample_layout, f"{mode}_radius", "Radius", 1, "mm")
        self.add_input(sample_layout, f"{mode}_lx", SAMPLE_LENGTH_X_LABEL, 10, "mm")
        self.add_input(sample_layout, f"{mode}_ly", SAMPLE_WIDTH_Y_LABEL, 10, "mm")
        self.add_input(sample_layout, f"{mode}_lz", SAMPLE_HEIGHT_Z_LABEL, 10, "mm")
        self.add_input(sample_layout, f"{mode}_mesh", "Mesh Spacing", 0.05, "mm")
        sample_layout.addWidget(self._create_sandwich_row(mode, default_thickness=1.0))
        self.app.inputs[f"{mode}_bound"].currentTextChanged.connect(lambda _, m=mode: self.app.update_radius_state(m))
        layout.addWidget(sample)

        preview_group = self._make_group("Preview")
        preview_label = QLabel(
            f"{generator.preview_hint}\n\n3D Live uses preview-quality mesh generation so parameter changes update directly in the viewport."
        )
        preview_label.setWordWrap(True)
        preview_label.setStyleSheet("color: #43566A;")
        preview_group.layout().addWidget(preview_label)
        live_keys = [
            f"{mode}_dens",
            *(f"{mode}_{parameter.key}" for parameter in generator.parameter_definitions()),
            f"{mode}_radius",
            f"{mode}_lx",
            f"{mode}_ly",
            f"{mode}_lz",
            f"{mode}_mesh",
        ]
        live_widgets = [
            self.app.inputs[f"{mode}_dens"],
            *(self.app.inputs[f"{mode}_{parameter.key}"] for parameter in generator.parameter_definitions()),
            self.app.inputs[f"{mode}_bound"],
            self.app.inputs[f"{mode}_radius"],
            self.app.inputs[f"{mode}_lx"],
            self.app.inputs[f"{mode}_ly"],
            self.app.inputs[f"{mode}_lz"],
            self.app.inputs[f"{mode}_mesh"],
            self.app.inputs[f"{mode}_sandwich_en"],
            self.app.inputs[f"{mode}_sandwich_thk"],
        ]
        live_panel, live_toggle, _live_controls_layout = self._add_live_slider_panel(layout, mode, live_keys, live_widgets)
        layout.addWidget(preview_group)
        layout.addWidget(live_panel)

        equation_group, equation_box = self._create_equation_group()
        equation_box.setPlainText(self._advanced_porous_equation_text(mode))
        layout.addWidget(equation_group)
        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": {
                "parameters": parameters,
                "sample": sample,
                "preview": preview_group,
                "live": live_panel,
                "equation": equation_group,
            },
            "groups": [parameters, sample, preview_group, live_panel, equation_group],
            "equation_group": equation_group,
            "equation_box": equation_box,
            "preview_label": preview_label,
            "live_group": live_panel,
            "live_toggle": live_toggle,
        }
        self.app.update_radius_state(mode)
        layout.addStretch()
        return scroll

    def _add_advanced_porous_parameter(self, layout, mode: str, parameter) -> None:
        self.add_input(
            layout,
            f"{mode}_{parameter.key}",
            parameter.label,
            parameter.default,
            parameter.unit,
            is_dropdown=bool(parameter.choices),
            combo_items=list(parameter.choices),
        )

    def _create_porous_page(self, mode):
        scroll, _, layout = self._make_scroll_page()
        title, subtitle = self._add_mode_page_header(layout, mode, self._subtitle_for_mode(mode))

        parameters = self._make_group(PAGE_TITLES["EN"]["parameters"])
        pl = parameters.layout()
        self.add_input(pl, f"{mode}_dens", "Relative Density", 30, "%")
        self.add_input(pl, f"{mode}_cell", "Feature Size", 1.2, "mm")
        if mode == "Voronoi Cell":
            self.add_input(pl, "Voronoi_seed_count", "Seed Count", 24, "")
            self.add_input(pl, "Voronoi_random_seed", "Random Seed", 42, "")
        elif mode == "Advanced Voronoi":
            self.add_input(pl, "Advanced Voronoi_seed_count", "Seed Count", 32, "")
            self.add_input(pl, "Advanced Voronoi_random_seed", "Random Seed", 42, "")
            self.add_input(pl, "Advanced Voronoi_weight_scale", "Weight Scale", 0.35, "")
            self.add_input(pl, "Advanced Voronoi_centroidal_iterations", "Centroidal Iterations", 2, "")
            weighted_check = QCheckBox("Weighted Voronoi")
            weighted_check.setChecked(True)
            self.app.inputs["Advanced Voronoi_weighted"] = weighted_check
            pl.addWidget(weighted_check)
            centroidal_check = QCheckBox("Centroidal Voronoi")
            centroidal_check.setChecked(True)
            self.app.inputs["Advanced Voronoi_centroidal"] = centroidal_check
            pl.addWidget(centroidal_check)
        else:
            self.add_input(pl, "Stochastic_sigma", "Smoothing Sigma", 1.6, "")
            self.add_input(pl, "Stochastic_random_seed", "Random Seed", 42, "")

        layout.addWidget(parameters)
        sample = self._make_group(PAGE_TITLES["EN"]["dimensions"])
        sl = sample.layout()
        self.add_input(sl, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(sl, f"{mode}_radius", "Radius", 1, "mm")
        self.add_input(sl, f"{mode}_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
        self.add_input(sl, f"{mode}_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
        self.add_input(sl, f"{mode}_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
        self.add_input(sl, f"{mode}_mesh", "Mesh Spacing", 0.05, "mm")
        sl.addWidget(self._create_sandwich_row(mode, default_thickness=1.0))
        self.app.inputs[f"{mode}_bound"].currentTextChanged.connect(lambda _, m=mode: self.app.update_radius_state(m))
        layout.addWidget(sample)
        twist_group = None
        if mode != "Stochastic Foam":
            twist_group = self._add_twist_fields(mode)
            layout.addWidget(twist_group)

        live_keys = [
            f"{mode}_dens",
            f"{mode}_cell",
            f"{mode}_radius",
            f"{mode}_lx",
            f"{mode}_ly",
            f"{mode}_lz",
            f"{mode}_mesh",
        ]
        live_widgets = [
            self.app.inputs[f"{mode}_dens"],
            self.app.inputs[f"{mode}_cell"],
            self.app.inputs[f"{mode}_bound"],
            self.app.inputs[f"{mode}_radius"],
            self.app.inputs[f"{mode}_lx"],
            self.app.inputs[f"{mode}_ly"],
            self.app.inputs[f"{mode}_lz"],
            self.app.inputs[f"{mode}_mesh"],
            self.app.inputs[f"{mode}_sandwich_en"],
            self.app.inputs[f"{mode}_sandwich_thk"],
        ]
        if mode == "Voronoi Cell":
            live_keys.extend(["Voronoi_seed_count", "Voronoi_random_seed"])
            live_widgets.extend([self.app.inputs["Voronoi_seed_count"], self.app.inputs["Voronoi_random_seed"]])
        elif mode == "Advanced Voronoi":
            live_keys.extend([
                "Advanced Voronoi_seed_count",
                "Advanced Voronoi_random_seed",
                "Advanced Voronoi_weight_scale",
                "Advanced Voronoi_centroidal_iterations",
            ])
            live_widgets.extend([
                self.app.inputs["Advanced Voronoi_seed_count"],
                self.app.inputs["Advanced Voronoi_random_seed"],
                self.app.inputs["Advanced Voronoi_weight_scale"],
                self.app.inputs["Advanced Voronoi_centroidal_iterations"],
                self.app.inputs["Advanced Voronoi_weighted"],
                self.app.inputs["Advanced Voronoi_centroidal"],
            ])
        else:
            live_keys.extend(["Stochastic_sigma", "Stochastic_random_seed"])
            live_widgets.extend([self.app.inputs["Stochastic_sigma"], self.app.inputs["Stochastic_random_seed"]])

        equation_group, equation_box = self._create_equation_group()
        if mode == "Voronoi Cell":
            equation_box.setPlainText("phi(X,Y,Z) = d2(X,Y,Z) - d1(X,Y,Z)\n\nHere d1 and d2 are the nearest and second-nearest seed distances.")
        elif mode == "Advanced Voronoi":
            equation_box.setPlainText("phi(X,Y,Z) = p2(X,Y,Z) - p1(X,Y,Z)\n\nWeighted power-distance Voronoi with optional centroidal relaxation.")
        else:
            equation_box.setPlainText("phi(X,Y,Z) = GaussianFilter(white_noise, sigma)\n\nA smoothed stochastic field is thresholded to reach the target porosity.")
        layout.addWidget(equation_group)

        live_group, live_toggle, _live_controls_layout = self._add_live_slider_panel(layout, mode, live_keys, live_widgets)
        layout.addWidget(live_group)
        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": {
                "parameters": parameters,
                "sample": sample,
                "live": live_group,
                "equation": equation_group,
            },
            "groups": [parameters, sample, equation_group, live_group],
            "equation_group": equation_group,
            "equation_box": equation_box,
            "live_toggle": live_toggle,
        }
        if twist_group is not None:
            self.app.page_meta[mode]["section_titles"]["twist"] = twist_group
            self.app.page_meta[mode]["groups"].insert(2, twist_group)
        self.app.update_radius_state(mode)
        layout.addStretch()
        return scroll

    def _porous_equation_text(self, mode):
        if self.app.inputs[f"{mode}_custom_enabled"].isChecked():
            custom_text = self.app.inputs[f"{mode}_custom_eq"].toPlainText().strip()
            return self._append_twist_note(custom_text or "Custom equation not provided.", mode)
        text = (
            "phi(X,Y,Z) = d2(X,Y,Z) - d1(X,Y,Z)\n\nHere d1 and d2 are the nearest and second-nearest seed distances."
            if mode == "Voronoi Cell"
            else "phi(X,Y,Z) = GaussianFilter(white_noise, sigma)\n\nA smoothed stochastic field is thresholded to reach the target porosity."
        )
        return self._append_twist_note(text, mode)

    def _advanced_porous_equation_text(self, mode):
        generator = get_advanced_porous_generator(mode)
        parameter_lines = [
            f"- {parameter.label}: {parameter.default} {parameter.unit}".rstrip()
            for parameter in generator.parameter_definitions()
        ]
        details = "\n".join(parameter_lines) if parameter_lines else "- Placeholder parameters will be added here."
        return (
            f"{generator.display_name}\n\n"
            f"{generator.summary}\n\n"
            "Current generator status:\n"
            "- Numerical field generator is active.\n"
            "- GUI parameters are connected.\n"
            "- Generate / Preview computes a field-derived mesh.\n"
            "- Export uses the normal STL pipeline.\n\n"
            f"Registered parameters:\n{details}"
        )

    def _bind_porous_equation(self, mode, box):
        def _update():
            self._set_equation_text(box, self._porous_equation_text(mode))

        self.app.inputs[f"{mode}_custom_enabled"].toggled.connect(lambda _checked: _update())
        self.app.inputs[f"{mode}_custom_eq"].textChanged.connect(_update)
        twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
        generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
        if twist_toggle is not None:
            twist_toggle.toggled.connect(lambda _checked: _update())
        if generated_toggle is not None:
            generated_toggle.toggled.connect(lambda _checked: _update())
        _update()
