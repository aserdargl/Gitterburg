from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QCheckBox, QGroupBox, QHBoxLayout, QLabel,
    QButtonGroup, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from constants import (
    LIVE_SLIDER_COLLAPSED_HEIGHT,
)
from localization import PAGE_TITLES, UI_LABELS
from mode_catalog import FUSION_GROUPS, FUSION_METHOD_DEFAULTS
from services.model_service_constants import CORE_LAYERS_MODE, DEFAULT_FIELD_THICKNESS_MM
from services.sandwich_axis import DEFAULT_SANDWICH_AXIS, SANDWICH_AXES
from services.structure_item_catalog import lattice_variant_items, structure_items_for_family
from .custom_widgets import (
    _DragScrollArea,
)
from .button_styles import (
    density_thickness_mode_button_style,
    equation_toggle_button_style,
    merge_group_button_style,
    merge_method_button_style,
    lattice_variant_button_style,
    unavailable_merge_button_style,
)
from .button_factory import make_equation_toggle_button, make_lattice_variant_button
from .density_thickness_memory import (
    density_thickness_memory_text,
    initialize_density_thickness_memory,
    remember_density_thickness_text,
)

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value

class ModePageCoreMixin:
        def _input_button_font_px(self) -> int:
            return int(getattr(self.app, "input_button_font_size", 12))

        def _action_button_font_px(self) -> int:
            return int(getattr(self.app, "action_button_font_size", 12))

        def _input_text_font_px(self) -> int:
            return int(getattr(self.app, "input_text_font_size", 12))

        def _combo_width_px(self) -> int:
            return 108

        def _numeric_input_width_px(self) -> int:
            return 46

        def _combo_style(self) -> str:
            return self.app._global_dropdown_style()

        def _is_fusion_mode(self, mode: str) -> bool:
            return mode in FUSION_METHOD_DEFAULTS

        def _sequential_mode_prefix(self, mode: str) -> str:
            if mode == "Hybrid":
                return "hybrid"
            if mode == CORE_LAYERS_MODE:
                return "core_layers"
            if self._is_fusion_mode(mode):
                slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in mode).strip("_")
                return f"fusion_{slug}"
            return mode.lower()

        def _default_merge_display_for_mode(self, mode: str) -> str:
            return FUSION_METHOD_DEFAULTS.get(mode, "Hermite Interpolation / Smoothstep")

        def _merge_method_short_label(self, display_name: str) -> str:
            short_labels = {
                "Linear Interpolation (Lerp)": "Linear",
                "Hermite Interpolation / Smoothstep": "Sigmoid",
                "Gaussian Local Transition": "Radial",
                "Periodic Oscillatory Blend": "Periodic",
                "Polynomial Smooth Boolean / IQ Smooth Min": "IQ Min",
                "Thickness Grading / Threshold Grading": "Treshold",
                "R-Function Based Merge": "R Func",
                "Voxel Boolean Union": "Union",
                "Voxel Boolean Intersection": "Intersection",
                "Voxel Boolean Difference": "Difference",
                "Masking / Spatial Partitioning": "Masking",
            }
            return short_labels.get(display_name, display_name)

        def _selected_merge_display_name(self, combo) -> str:
            data = combo.currentData()
            if isinstance(data, str) and data:
                return data
            return combo.currentText()

        def _merge_method_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", 11))
            return merge_method_button_style(active, font_px)

        def _density_thickness_mode_button_style(self, is_density: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", 11))
            return density_thickness_mode_button_style(is_density, font_px)

        def _equation_toggle_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", 11))
            return equation_toggle_button_style(active, font_px)

        def _merge_group_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", 11))
            return merge_group_button_style(active, font_px)

        def _merge_method_unavailable_style(self) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", 11))
            return unavailable_merge_button_style(font_px)

        def _create_sandwich_row(self, mode: str, default_thickness: float = 1.0) -> QWidget:
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(4)

            toggle = QPushButton("Sandwich")
            toggle.setCheckable(True)
            toggle.setFixedSize(82, 24)
            toggle.setStyleSheet(self._merge_method_button_style(False))

            axis_group = QButtonGroup(row_widget)
            axis_group.setExclusive(True)
            axis_buttons = []
            for axis in SANDWICH_AXES:
                button = QPushButton(axis.upper())
                button.setCheckable(True)
                button.setFixedSize(24, 24)
                button.setChecked(axis == DEFAULT_SANDWICH_AXIS)
                button.setStyleSheet(self._merge_method_button_style(button.isChecked()))
                button.toggled.connect(lambda checked, item=button: item.setStyleSheet(self._merge_method_button_style(checked)))
                axis_group.addButton(button)
                axis_buttons.append((axis, button))

            field = QLineEdit(str(default_thickness))
            field.setAlignment(Qt.AlignLeft)
            validator = QDoubleValidator(0.01, 99999.9, 3)
            validator.setLocale(QLocale(QLocale.C))
            field.setValidator(validator)
            field.setMinimumWidth(self._numeric_input_width_px())
            field.setMaximumWidth(self._numeric_input_width_px())
            field.setEnabled(False)

            unit = QLabel("mm")
            unit.setEnabled(False)

            def _sync_sandwich_state(checked: bool) -> None:
                active = bool(checked)
                toggle.setStyleSheet(self._merge_method_button_style(active))
                field.setEnabled(active)
                unit.setEnabled(active)
                for _axis, button in axis_buttons:
                    button.setEnabled(active)

            toggle.toggled.connect(_sync_sandwich_state)
            _sync_sandwich_state(False)

            row.addWidget(toggle)
            for _axis, button in axis_buttons:
                row.addWidget(button)
            row.addSpacing(4)
            row.addWidget(field)
            row.addWidget(unit)
            row.addStretch()

            toggle_key = f"{mode}_sandwich_en"
            thickness_key = f"{mode}_sandwich_thk"
            self.app.inputs[toggle_key] = toggle
            self.app.inputs[thickness_key] = field
            for axis, button in axis_buttons:
                axis_key = f"{mode}_sandwich_axis_{axis}"
                self.app.inputs[axis_key] = button
                self.app.input_meta[axis_key] = {"label": None, "unit": None, "base_text": axis.upper(), "row": row_widget}
            self.app.input_meta[toggle_key] = {
                "label": None,
                "unit": None,
                "base_text": "Sandwich",
                "row": row_widget,
            }
            self.app.input_meta[thickness_key] = {
                "label": None,
                "unit": unit,
                "base_text": "Panel Thickness",
                "row": row_widget,
            }
            return row_widget

        def _add_density_mode_input(
            self,
            layout,
            mode: str,
            key: str,
            label_text: str,
            density_default: float = 30.0,
            thickness_default: float = DEFAULT_FIELD_THICKNESS_MM,
        ) -> None:
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(1)

            mode_button = QPushButton("Density")
            mode_button.setCheckable(True)
            mode_button.setFixedSize(82, 24)
            mode_button.setToolTip("Toggle density/thickness generation mode.")
            mode_button.setStyleSheet(self._density_thickness_mode_button_style(True))

            field_label = QLabel(label_text)
            field_label.setMinimumWidth(108)

            density_input = QLineEdit(f"{density_default}")
            density_input.setAlignment(Qt.AlignLeft)
            density_validator = QDoubleValidator(0.1, 99.9, 2)
            density_validator.setLocale(QLocale(QLocale.C))
            thickness_validator = QDoubleValidator(0.01, 99999.9, 3)
            thickness_validator.setLocale(QLocale(QLocale.C))
            density_input.setValidator(density_validator)
            density_input.setMinimumWidth(58)
            density_input.setMaximumWidth(58)
            density_input.setMinimumHeight(20)
            density_input.setMaximumHeight(20)
            density_input.setStyleSheet(self.app._global_line_edit_style())

            unit = QLabel("%")
            unit.setMinimumWidth(24)
            unit.setStyleSheet("font-size: 10px; color: #1E3018;")

            toggle_key = f"{mode}_thickness_control_mode"
            self.app.inputs[key] = density_input
            self.app.inputs[toggle_key] = mode_button
            self.app.input_meta[key] = {
                "label": field_label,
                "unit": unit,
                "base_text": label_text,
                "row": row_widget,
            }
            self.app.input_meta[toggle_key] = {
                "label": None,
                "unit": None,
                "base_text": "Density / Thickness",
                "row": row_widget,
            }

            initialize_density_thickness_memory(density_input, density_default, thickness_default)

            def _sync_mode(is_density: bool, remember_previous: bool = True) -> None:
                if remember_previous:
                    remember_density_thickness_text(density_input, not is_density, density_input.text())
                density_input.setValidator(density_validator if is_density else thickness_validator)
                density_input.setText(density_thickness_memory_text(density_input, is_density))
                density_input.setToolTip("Relative density percentage." if is_density else "Thickness in millimeters.")
                field_label.setText(label_text if is_density else "Thickness")
                unit.setText("%" if is_density else "mm")
                mode_button.setText("Density" if is_density else "Thickness")
                mode_button.setStyleSheet(self._density_thickness_mode_button_style(is_density))

            density_input.textChanged.connect(
                lambda text: remember_density_thickness_text(density_input, mode_button.isChecked(), text)
            )
            mode_button.setChecked(True)
            mode_button.toggled.connect(lambda checked: _sync_mode(checked))
            _sync_mode(True, remember_previous=False)

            row.addWidget(mode_button)
            row.addWidget(field_label)
            row.addWidget(density_input)
            row.addWidget(unit)
            row.addStretch()
            layout.addWidget(row_widget)

        def _fusion_method_specs(self) -> dict[str, list[dict[str, object]]]:
            specs: dict[str, list[dict[str, object]]] = {}
            compact_mode_labels = {
                "Linear": "Linear",
                "Sigmoid": "Sigmoid",
                "Radial": "Radial",
                "Periodic": "Periodic",
                "IQ Smooth Min": "IQ Min",
                "Threshold Grading": "Treshold",
                "R-Function": "R Func",
                "Union": "Union",
                "Intersection": "Intersection",
                "Difference": "Difference",
                "Masking / Spatial Partitioning": "Masking",
            }
            for group_name, modes in FUSION_GROUPS.items():
                group_specs: list[dict[str, object]] = []
                for mode_name in modes:
                    display_name = FUSION_METHOD_DEFAULTS.get(mode_name)
                    group_specs.append({
                        "mode_name": mode_name,
                        "label": compact_mode_labels.get(mode_name, mode_name),
                        "display_name": display_name,
                        "enabled": display_name is not None,
                    })
                specs[group_name] = group_specs
            return specs

        def _fusion_group_for_display_name(self, display_name: str) -> str:
            for group_name, specs in self._fusion_method_specs().items():
                for spec in specs:
                    if spec.get("display_name") == display_name:
                        return group_name
            return "Mathematical Blending"

        def _format_slider_value(self, value: float, integer: bool) -> str:
            if integer:
                return str(int(round(value)))
            text = f"{value:.2f}"
            return text.rstrip("0").rstrip(".")

        def _slider_spec_for_input(self, key: str):
            meta = self.app.input_meta.get(key, {})
            base_text = str(meta.get("base_text", key)).lower()
            unit = ""
            unit_widget = meta.get("unit")
            if unit_widget is not None and hasattr(unit_widget, "text"):
                unit = unit_widget.text().strip().lower()

            integer = any(token in key.lower() for token in ["seed", "count", "grid_size", "tile_size", "mesh", "iterations", "num_pores"])
            if "random_seed" in key.lower():
                return 0, 9999, 1, True
            if "mesh" in key.lower():
                return 8, 80, 1, True
            if "iteration" in key.lower():
                return 1, 240, 1, True
            if "seed_count" in key.lower():
                return 4, 128, 1, True
            if "grid_tile_count" in key.lower():
                return 2, 12, 1, True
            if "tile_size" in key.lower():
                return 2, 18, 1, True
            if "grid_size" in key.lower():
                return 8, 80, 1, True
            if "num_pores" in key.lower():
                return 1, 160, 1, True
            if "target_porosity" in key.lower():
                return 5, 95, 1, True
            if "density" in key.lower() or "porosity" in key.lower():
                return 5.0, 95.0, 100, False
            if "threshold" in key.lower() or "bias" in key.lower():
                return -1.0, 1.0, 100, False
            if "feed" in key.lower() or "kill" in key.lower():
                return 0.001, 0.12, 1000, False
            if key.lower() in {"du", "dv", "mobility", "epsilon"}:
                return 0.01, 3.0, 100, False
            if "time_step" in key.lower():
                return 0.01, 2.0, 100, False
            if "noise" in key.lower():
                return 0.0, 0.35, 1000, False
            if "sigma" in key.lower() or "correlation_length" in key.lower() or "target_pore_size" in key.lower():
                return 0.1, 10.0, 100, False
            if "radius" in key.lower():
                return 0.2, 20.0, 100, False
            if "length" in base_text or "width" in base_text or "height" in base_text:
                return 1.0, 40.0, 100, False
            if unit == "mm":
                return 0.1, 20.0, 100, False
            if unit == "%":
                return 5.0, 95.0, 100, False
            return (1, 120, 1, True) if integer else (0.0, 10.0, 100, False)

        def _add_live_slider_panel(self, layout, mode: str, slider_keys: list[str], live_widgets: list[QWidget]):
            live_group = self._make_group("3D Live")
            live_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            live_layout = live_group.layout()
            live_toggle = QCheckBox("3D Live")
            self.app.inputs[f"{mode}_live_preview"] = live_toggle
            live_layout.addWidget(live_toggle)

            controls_container = QWidget()
            controls_container.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            controls_layout = QVBoxLayout(controls_container)
            controls_layout.setContentsMargins(0, 4, 0, 0)
            controls_layout.setSpacing(6)
            live_layout.addWidget(controls_container)

            sliders_group = QGroupBox("Parameter Sliders")
            sliders_layout = QVBoxLayout()
            sliders_layout.setSpacing(4)
            sliders_group.setLayout(sliders_layout)
            controls_layout.addWidget(sliders_group)

            dimensions_group = QGroupBox(PAGE_TITLES["EN"]["dimensions"])
            dimensions_layout = QVBoxLayout()
            dimensions_layout.setSpacing(4)
            dimensions_group.setLayout(dimensions_layout)
            controls_layout.addWidget(dimensions_group)

            dimension_suffixes = ("_lx", "_ly", "_lz")
            trailing_parameter_suffixes = ("_radius", "_mesh")

            ordered_keys = [
                key for key in slider_keys
                if not key.endswith(dimension_suffixes) and not key.endswith(trailing_parameter_suffixes)
            ]
            ordered_keys.extend([key for key in slider_keys if key.endswith(trailing_parameter_suffixes)])
            ordered_keys.extend([key for key in slider_keys if key.endswith(dimension_suffixes)])

            parameter_slider_count = 0
            dimension_slider_count = 0
            for key in ordered_keys:
                if key not in self.app.inputs or not isinstance(self.app.inputs[key], QLineEdit):
                    continue
                minimum, maximum, scale, integer = self._slider_spec_for_input(key)
                label_text = self.app.input_meta.get(key, {}).get("base_text", key)
                target_layout = dimensions_layout if key.endswith(dimension_suffixes) else sliders_layout
                self._add_bound_slider(target_layout, key, label_text, minimum, maximum, scale, mode, integer=integer)
                if key.endswith(dimension_suffixes):
                    dimension_slider_count += 1
                else:
                    parameter_slider_count += 1

            sliders_group.setVisible(parameter_slider_count > 0)
            dimensions_group.setVisible(dimension_slider_count > 0)
            controls_container.setVisible(False)

            def _sync_live_group_height() -> None:
                if controls_container.isVisible():
                    live_group.setMinimumHeight(0)
                    live_group.setMaximumHeight(live_group.sizeHint().height())
                else:
                    live_group.setFixedHeight(LIVE_SLIDER_COLLAPSED_HEIGHT)
                live_group.updateGeometry()

            def _toggle_live_controls(checked: bool):
                controls_container.setVisible(
                    checked and (parameter_slider_count > 0 or dimension_slider_count > 0)
                )
                _sync_live_group_height()

            live_toggle.toggled.connect(_toggle_live_controls)
            _sync_live_group_height()

            for widget in [live_toggle, *live_widgets]:
                if widget is not None:
                    self.app.register_live_preview_widget(widget, mode)

            return live_group, live_toggle, controls_layout

        def _family_for_mode(self, mode):
            if mode == "Auxetic":
                return "auxetic"
            if self.app.current_main_tab == "lattice" and mode in {"Normal", "Gradient", "Hybrid", "Anisotropic", "Graded", "Shift", "Hierarchic"}:
                return "lattice"
            if self.app.current_main_tab == "auxetic" and mode in {"Gradient", "Hybrid", "Anisotropic", "Graded", "Shift", "Hierarchic"}:
                return "auxetic"
            return "tpms"

        def _items_for_mode(self, mode):
            family = self._family_for_mode(mode)
            if family == "auxetic":
                return structure_items_for_family("auxetic")
            if family == "lattice":
                return self._lattice_items_for_variant()
            return structure_items_for_family("tpms")

        def _lattice_items_for_variant(self):
            variant = getattr(self.app, "lattice_variant", "Strut")
            return lattice_variant_items(variant)

        def _hierarchic_secondary_items(self):
            family_widget = self.app.inputs.get("hi_family2")
            family_key = self._family_key_from_text(family_widget.currentText()) if family_widget is not None else self._family_for_mode("Hierarchic")
            if family_key != "lattice":
                return self._fusion_items_for_family(family_key)
            variant_widget = self.app.inputs.get("hi_variant2")
            variant = variant_widget.currentText() if variant_widget is not None else "Strut"
            return lattice_variant_items(variant)

        def _family_key_from_text(self, text: str) -> str:
            normalized = (text or "").strip().lower()
            if normalized == "auxetic":
                return "auxetic"
            if normalized == "lattice":
                return "lattice"
            if normalized == "porous":
                return "porous"
            return "tpms"

        def _family_label_from_key(self, family: str) -> str:
            if family == "auxetic":
                return "Auxetic"
            if family == "lattice":
                return "Lattice"
            if family == "porous":
                return "Porous"
            return "TPMS"

        def _coordinate_system_for_mode(self, mode):
            if mode == "Gradient":
                return getattr(self.app, "_gradient_coord_system", "cartesian")
            return getattr(self.app, "coordinate_systems", {}).get(mode, "cartesian")

        def _twist_axes_for_system(self, system):
            if system == "cylindrical":
                return [("radial", "Twist Radial"), ("axial", "Twist Axial"), ("angular", "Twist Angular")]
            if system == "spherical":
                return [("radial", "Twist Radial"), ("polar", "Twist Polar"), ("azimuth", "Twist Azimuth")]
            return [("x", "Twist X"), ("y", "Twist Y"), ("z", "Twist Z")]

        def _make_scroll_page(self):
            scroll = _DragScrollArea()
            scroll.setObjectName("ModePageScroll")
            scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            container = QWidget()
            container.setStyleSheet("background: transparent;")
            layout = QVBoxLayout(container)
            layout.setContentsMargins(8, 8, 8, 8)
            layout.setSpacing(8)
            scroll.setWidget(container)
            return scroll, container, layout

        def _add_lattice_variant_selector(self, layout, mode):
            if self._family_for_mode(mode) != "lattice":
                return

            type_meta = self.app.input_meta.get(f"{mode}_type", {})
            row_widget = type_meta.get("row")
            if row_widget is None:
                return
            row = row_widget.layout()
            if row is None:
                return

            button_wrap = QWidget()
            button_row = QHBoxLayout(button_wrap)
            button_row.setContentsMargins(0, 0, 0, 0)
            button_row.setSpacing(4)
            font_px = self._input_button_font_px()
            strut_btn = make_lattice_variant_button("Strut", True, font_px=font_px, width=58, height=28)
            sheet_btn = make_lattice_variant_button("Sheet", False, font_px=font_px, width=58, height=28)
            current_variant = getattr(self.app, "lattice_variant", "Strut")
            strut_btn.setChecked(current_variant == "Strut")
            sheet_btn.setChecked(current_variant == "Sheet")

            def _apply_variant_button_styles():
                current_font_px = self._input_button_font_px()
                strut_btn.setStyleSheet(lattice_variant_button_style(strut_btn.isChecked(), current_font_px))
                sheet_btn.setStyleSheet(lattice_variant_button_style(sheet_btn.isChecked(), current_font_px))

            def _set_variant(variant: str):
                self.app.lattice_variant = variant
                strut_btn.setChecked(variant == "Strut")
                sheet_btn.setChecked(variant == "Sheet")
                _apply_variant_button_styles()
                self.refresh_lattice_family_ui()

            strut_btn.clicked.connect(lambda: _set_variant("Strut"))
            sheet_btn.clicked.connect(lambda: _set_variant("Sheet"))
            _apply_variant_button_styles()

            button_row.addWidget(strut_btn)
            button_row.addWidget(sheet_btn)
            button_row.addStretch()

            self.app.inputs[f"{mode}_lattice_variant"] = strut_btn
            self.app.input_meta[f"{mode}_lattice_variant"] = {
                "label": type_meta.get("label"),
                "unit": None,
                "base_text": "Lattice Form",
                "row": button_wrap,
            }
            if not hasattr(self.app, "lattice_variant_buttons"):
                self.app.lattice_variant_buttons = {}
            self.app.lattice_variant_buttons[mode] = {
                "strut": strut_btn,
                "sheet": sheet_btn,
                "apply_styles": _apply_variant_button_styles,
                "container": button_wrap,
            }

        def _attach_mode_equation_toggle(self, mode: str) -> QPushButton | None:
            type_meta = self.app.input_meta.get(f"{mode}_type", {})
            row_widget = type_meta.get("row")
            if row_widget is None:
                return None
            row = row_widget.layout()
            if row is None:
                return None
            button = make_equation_toggle_button(UI_LABELS["EN"].get("equation_toggle", "Equation"), False)
            row.insertWidget(max(0, row.count() - 2), button)
            return button

        def _add_standalone_lattice_variant_row(self, mode: str, container, layout) -> None:
            if layout is None:
                return
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(1)
            label = QLabel("Lattice Form")
            label.setMinimumWidth(108)
            row.addWidget(label)
            row.addWidget(container)
            row.addStretch()
            container.show()
            self.app.input_meta[f"{mode}_lattice_variant"]["row"] = row_widget
            layout.addWidget(row_widget)

        def _attach_lattice_variant_buttons_to_row(self, mode: str, row_widget, fallback_layout=None) -> None:
            variant_buttons = getattr(self.app, "lattice_variant_buttons", {}).get(mode)
            if variant_buttons is None:
                return
            container = variant_buttons.get("container")
            if container is None:
                return
            if row_widget is None:
                self._add_standalone_lattice_variant_row(mode, container, fallback_layout)
                return
            row = row_widget.layout()
            if row is None:
                return
            container.show()
            row.insertWidget(max(0, row.count() - 1), container)
