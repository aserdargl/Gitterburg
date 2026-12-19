"""Porous inspector pages using shared workbench form helpers."""

from PySide6.QtWidgets import QCheckBox, QLabel

from localization import PAGE_TITLES
from services.advanced_porous_registry import get_advanced_porous_generator
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL


class PorousPageMixin:
    def _generated_twist_group(self, mode):
        group = self._add_twist_fields(mode)
        # Binary volumes and sampled noise have no coordinate evaluator to twist.
        toggle = self.app.twist_controls[mode]["toggle"]
        toggle.setEnabled(False)
        toggle.hide()
        return group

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

        twist_group = self._generated_twist_group(mode)
        layout.addWidget(twist_group)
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
        _live_panel, live_toggle, _live_controls_layout = self._add_live_slider_panel(layout, mode, live_keys, live_widgets)
        layout.addWidget(preview_group)

        equation_group, equation_box = self._create_equation_group()
        equation_box.setPlainText(self._advanced_porous_equation_text(mode))
        layout.addWidget(equation_group)
        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": {
                "parameters": parameters,
                "sample": sample,
                "twist": twist_group,
                "preview": preview_group,
                "equation": equation_group,
            },
            "groups": [parameters, sample, twist_group, preview_group, equation_group],
            "equation_group": equation_group,
            "equation_box": equation_box,
            "preview_label": preview_label,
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
        twist_group = (self._generated_twist_group(mode) if mode == "Stochastic Foam"
                       else self._add_twist_fields(mode))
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

        _live_group, live_toggle, _live_controls_layout = self._add_live_slider_panel(layout, mode, live_keys, live_widgets)
        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": {
                "parameters": parameters,
                "sample": sample,
                "equation": equation_group,
            },
            "groups": [parameters, sample, equation_group],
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
