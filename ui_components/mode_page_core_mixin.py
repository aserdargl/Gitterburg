from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator, QFont
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel,
    QButtonGroup, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from constants import (
    LATTICE_LABEL,
    MESH_SPACING_MAX_MM,
    MESH_SPACING_MIN_MM,
    TRUSS_LATTICE_LABEL,
)
from localization import UI_LABELS
from mode_catalog import FUSION_GROUPS, FUSION_METHOD_DEFAULTS, TPMS_MODES
from services.fusion_mode_constants import (
    FUSION_NESTED_DEFAULT_MERGE_DISPLAY,
    FUSION_NESTED_MODE,
    FUSION_STANDARD_MODE,
    is_fusion_mode,
)
from services.model_service_constants import CORE_LAYERS_MODE, DEFAULT_FIELD_THICKNESS_MM
from ui_components.main_window_state_constants import (
    DEFAULT_ACTION_BUTTON_FONT_SIZE,
    DEFAULT_INPUT_BUTTON_FONT_SIZE,
    DEFAULT_INPUT_TEXT_FONT_SIZE,
    DEFAULT_MERGE_BUTTON_FONT_SIZE,
)
from services.merge_method_labels import short_merge_method_label
from services.sandwich_axis import DEFAULT_SANDWICH_AXIS, SANDWICH_AXES
from services.structure_item_catalog import lattice_items, structure_items_for_family
from services.z_origin import z_origin_input_key
from .compact_button_tooltips import set_axis_selection_purpose
from .custom_widgets import (
    _DragScrollArea,
)
from .button_styles import (
    density_thickness_mode_button_style,
    equation_toggle_button_style,
    merge_group_button_style,
    merge_method_button_style,
    unavailable_merge_button_style,
)
from .button_factory import make_equation_toggle_button
from .density_thickness_memory import (
    density_thickness_memory_text,
    initialize_density_thickness_memory,
    remember_density_thickness_text,
)
from .inline_live_slider_constants import (
    INLINE_LIVE_TOGGLE_TEXT,
    INLINE_LIVE_TOGGLE_TOOLTIP,
)
from .inline_live_slider_controller import InlineLiveSliderBinding
from .tpms_morphology_selector import TpmsMorphologySelector

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value

MODE_PAGE_HEADER_SPACING = 6
MODE_PAGE_TITLE_FONT_PX = 19
MODE_PAGE_TITLE_WEIGHT = 700
MODE_PAGE_TITLE_MIN_HEIGHT = 24
MODE_PAGE_TITLE_STYLE = "QLabel { color: #0F172A; font-size: 19px; font-weight: 700; letter-spacing: 0px; }"
FORM_LABEL_MIN_WIDTH = 108
FORM_ROW_SPACING = 1


class ModePageCoreMixin:
        def _input_button_font_px(self) -> int:
            return int(getattr(self.app, "input_button_font_size", DEFAULT_INPUT_BUTTON_FONT_SIZE))

        def _action_button_font_px(self) -> int:
            return int(getattr(self.app, "action_button_font_size", DEFAULT_ACTION_BUTTON_FONT_SIZE))

        def _input_text_font_px(self) -> int:
            return int(getattr(self.app, "input_text_font_size", DEFAULT_INPUT_TEXT_FONT_SIZE))

        def _combo_width_px(self) -> int:
            return 108

        def _form_label_min_width_px(self) -> int:
            return FORM_LABEL_MIN_WIDTH

        def _form_row_spacing_px(self) -> int:
            return FORM_ROW_SPACING

        def _numeric_input_width_px(self) -> int:
            return 46

        def _combo_style(self) -> str:
            return self.app._global_dropdown_style()

        def _is_fusion_mode(self, mode: str) -> bool:
            return is_fusion_mode(mode)

        def _sequential_mode_prefix(self, mode: str) -> str:
            if mode == "Hybrid":
                return "hybrid"
            if mode == CORE_LAYERS_MODE:
                return "core_layers"
            if mode == FUSION_STANDARD_MODE:
                return "fusion"
            if self._is_fusion_mode(mode):
                slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in mode).strip("_")
                return f"fusion_{slug}"
            return mode.lower()

        def _default_merge_display_for_mode(self, mode: str) -> str:
            if mode == FUSION_NESTED_MODE:
                return FUSION_NESTED_DEFAULT_MERGE_DISPLAY
            return FUSION_METHOD_DEFAULTS.get(mode, "Hermite Interpolation / Smoothstep")

        def _merge_method_short_label(self, display_name: str) -> str:
            return short_merge_method_label(display_name)

        def _selected_merge_display_name(self, combo) -> str:
            data = combo.currentData()
            if isinstance(data, str) and data:
                return data
            return combo.currentText()

        def _merge_method_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
            return merge_method_button_style(active, font_px)

        def _density_thickness_mode_button_style(self, is_density: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
            return density_thickness_mode_button_style(is_density, font_px)

        def _equation_toggle_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
            return equation_toggle_button_style(active, font_px)

        def _merge_group_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
            return merge_group_button_style(active, font_px)

        def _merge_method_unavailable_style(self) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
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
                set_axis_selection_purpose(button, axis.upper())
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
            row.setSpacing(FORM_ROW_SPACING)

            mode_button = QPushButton("Density")
            mode_button.setCheckable(True)
            mode_button.setFixedSize(82, 24)
            mode_button.setToolTip("Toggle density/thickness generation mode.")
            mode_button.setStyleSheet(self._density_thickness_mode_button_style(True))

            field_label = QLabel(label_text)
            field_label.setMinimumWidth(FORM_LABEL_MIN_WIDTH)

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

            row.addWidget(field_label)
            row.addWidget(density_input)
            row.addWidget(unit)
            row.addWidget(mode_button)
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
            if key.lower().endswith("_mesh") and unit == "mm":
                return MESH_SPACING_MIN_MM, MESH_SPACING_MAX_MM, 1000, False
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

        def _add_live_slider_panel(self, _layout, mode: str, slider_keys: list[str], live_widgets: list[QWidget]):
            toggle = self._add_header_live_toggle(mode)
            self._activate_inline_live_sliders(mode, slider_keys, toggle)
            z_origin = self.app.inputs.get(z_origin_input_key(mode))
            for widget in [toggle, *live_widgets, z_origin]:
                if widget is not None:
                    self.app.register_live_preview_widget(widget, mode)
            return None, toggle, None

        def _activate_inline_live_sliders(self, mode: str, keys: list[str], toggle: QCheckBox) -> None:
            self._bind_inline_live_sliders(mode, keys, toggle)
            toggle.toggled.connect(
                lambda checked: self.app.inline_live_slider_controller.set_mode_enabled(mode, checked)
            )

        def _add_header_live_toggle(self, mode: str) -> QCheckBox:
            toggle = QCheckBox(INLINE_LIVE_TOGGLE_TEXT)
            toggle.setToolTip(INLINE_LIVE_TOGGLE_TOOLTIP)
            key = self.app.live_preview_policy.toggle_key(mode)
            self.app.inputs[key] = toggle
            header = self._mode_header_layouts[mode]
            header.insertWidget(1, toggle)
            return toggle

        def _bind_inline_live_sliders(self, mode: str, keys: list[str], toggle: QCheckBox) -> list[QLabel]:
            labels = []
            for key in keys:
                label = self._bind_inline_live_slider(mode, key, toggle)
                if label is not None:
                    labels.append(label)
            return labels

        def _bind_inline_live_slider(self, mode: str, key: str, toggle: QCheckBox) -> QLabel | None:
            source = self.app.inputs.get(key)
            meta = self.app.input_meta.get(key, {})
            label = meta.get("label")
            if not isinstance(source, QLineEdit) or not isinstance(label, QLabel):
                return None
            binding = self._inline_live_slider_binding(mode, key, source, toggle)
            self.app.inline_live_slider_controller.bind(label, binding)
            return label

        def _inline_live_slider_binding(self, mode, key, source, toggle) -> InlineLiveSliderBinding:
            minimum, maximum, scale, integer = self._slider_spec_for_input(key)
            return InlineLiveSliderBinding(
                mode, source, self.app.input_meta[key].get("base_text", key), minimum, maximum,
                scale, integer, self._input_text_font_px(), self._format_slider_value,
                lambda: self.app.schedule_live_preview(mode), toggle.isChecked,
            )

        def _bind_external_inline_live_slider(self, mode, label, source, text, spec, toggle) -> None:
            minimum, maximum, scale, integer = spec
            binding = InlineLiveSliderBinding(
                mode, source, text, minimum, maximum, scale, integer,
                self._input_text_font_px(), self._format_slider_value,
                lambda: self.app.schedule_live_preview(mode), toggle.isChecked,
            )
            self.app.inline_live_slider_controller.bind(label, binding)

        def _family_for_mode(self, mode):
            if self.app.current_main_tab == "lattice" and mode in {"Normal", "Gradient", "Hybrid", "Anisotropic", "Graded", "Shift", "Hierarchic"}:
                return "lattice"
            return "tpms"

        def _items_for_mode(self, mode):
            family = self._family_for_mode(mode)
            if family == "lattice":
                return lattice_items()
            return structure_items_for_family("tpms")

        def _structure_selector_label(self, mode: str) -> str:
            """Return the visible structure selector label for the active family."""
            if self._family_for_mode(mode) == "lattice":
                return TRUSS_LATTICE_LABEL
            return LATTICE_LABEL

        def _hierarchic_secondary_items(self):
            family_widget = self.app.inputs.get("hi_family2")
            family_key = self._family_key_from_text(family_widget.currentText()) if family_widget is not None else self._family_for_mode("Hierarchic")
            if family_key != "lattice":
                return self._fusion_items_for_family(family_key)
            return lattice_items()

        def _family_key_from_text(self, text: str) -> str:
            normalized = (text or "").strip().lower()
            if normalized == TRUSS_LATTICE_LABEL.lower():
                return "lattice"
            if normalized == "porous":
                return "porous"
            return "tpms"

        def _family_label_from_key(self, family: str) -> str:
            if family == "lattice":
                return TRUSS_LATTICE_LABEL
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

        def _mode_page_title_text(self, mode: str) -> str:
            """Return the visible sub-tab title for a mode page."""
            return self.app.mode_titles.get(mode, mode)

        def _add_mode_page_header(
            self,
            layout,
            mode: str,
            subtitle_text: str | None = None,
            coordinate_selector: bool = False,
            post_title_widgets: tuple[QWidget, ...] = (),
            trailing_title_widgets: tuple[QWidget, ...] = (),
        ) -> tuple[QLabel, QLabel | None]:
            """Add the selected sub-tab name before all page content."""
            title = QLabel(self._mode_page_title_text(mode))
            self._configure_mode_page_title(title)
            title_row = QHBoxLayout()
            title_row.setContentsMargins(0, 0, 0, 0)
            title_row.setSpacing(MODE_PAGE_HEADER_SPACING)
            title_row.addWidget(title)
            self._mode_header_layouts[mode] = title_row
            morphology_selector = self._create_tpms_morphology_selector(mode)
            if morphology_selector is not None:
                title_row.addWidget(morphology_selector)
            for widget in post_title_widgets:
                title_row.addWidget(widget)
            title_row.addStretch()
            for widget in trailing_title_widgets:
                title_row.addWidget(widget)
            layout.addLayout(title_row)
            if coordinate_selector:
                self._add_coordinate_selector(layout, mode)
            return title, self._add_mode_page_subtitle(layout, subtitle_text)

        def _create_tpms_morphology_selector(self, mode: str) -> QWidget | None:
            """Create the shared selector on every TPMS sub-tab page."""
            if mode not in TPMS_MODES:
                return None
            selector = TpmsMorphologySelector(
                self.app.tpms_morphology,
                self.app.tpms_solid_phase,
                self.app._set_tpms_morphology,
                FORM_LABEL_MIN_WIDTH,
                FORM_ROW_SPACING,
            )
            self.app.tpms_morphology_selectors[mode] = selector
            selector.setVisible(self.app.current_main_tab == "tpms")
            return selector

        def _place_tpms_morphology_next_to_structure(self, mode: str) -> None:
            """Move the shared morphology button beside the TPMS structure dropdown."""
            selector = self.app.tpms_morphology_selectors.get(mode)
            row_widget = self.app.input_meta.get(f"{mode}_type", {}).get("row")
            if selector is None or row_widget is None or row_widget.layout() is None:
                return
            self._mode_header_layouts[mode].removeWidget(selector)
            row_widget.layout().insertWidget(2, selector)

        def _configure_mode_page_title(self, title: QLabel) -> None:
            """Apply one title font to every left-panel mode page."""
            font = title.font()
            font.setPixelSize(MODE_PAGE_TITLE_FONT_PX)
            font.setWeight(QFont.Weight(MODE_PAGE_TITLE_WEIGHT))
            title.setFont(font)
            title.setProperty("role", "heading")
            title.setStyleSheet(MODE_PAGE_TITLE_STYLE)
            title.setMinimumHeight(MODE_PAGE_TITLE_MIN_HEIGHT)

        def _add_mode_page_subtitle(self, layout, subtitle_text: str | None) -> QLabel | None:
            """Add optional mode subtitle after the mode title."""
            if subtitle_text is None:
                return None
            subtitle = QLabel(subtitle_text)
            subtitle.setProperty("role", "subtle")
            subtitle.setWordWrap(True)
            layout.addWidget(subtitle)
            return subtitle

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

        def _bind_equation_structure_selector(self, mode: str, toggle: QPushButton) -> None:
            """Disable the mode's lattice selector while a custom equation is active."""
            selector = self.app.inputs.get(f"{mode}_type")
            if selector is None:
                return
            toggle.toggled.connect(lambda checked, widget=selector: widget.setEnabled(not checked))
            selector.setEnabled(not toggle.isChecked())
