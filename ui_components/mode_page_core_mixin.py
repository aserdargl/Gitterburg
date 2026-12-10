from ui_components.sandwich_rounding_controls import create_sandwich_rounding_row
from ui_components.sandwich_layout_constants import (
    SANDWICH_AXIS_BUTTON_WIDTH, SANDWICH_INPUT_WIDTH, SANDWICH_ROW_SPACING, SANDWICH_TOGGLE_WIDTH,
)
from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator, QFont, QPainter, QPalette
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel,
    QButtonGroup, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from constants import (
    C_BTN_GREEN,
    LATTICE_LABEL,
    MESH_SPACING_MAX_MM,
    MESH_SPACING_MIN_MM,
    TRUSS_LATTICE_LABEL,
)
from mode_catalog import FUSION_GROUPS, FUSION_METHOD_DEFAULTS, TPMS_MODES
from services.fusion_mode_constants import (
    FUSION_NESTED_DEFAULT_MERGE_DISPLAY,
    FUSION_NESTED_MODE,
    is_fusion_mode,
)
from services.model_service_constants import DEFAULT_FIELD_THICKNESS_MM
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
from ui_components.mode_value_collection_constants import FAMILY_MODES
from .compact_button_tooltips import set_axis_selection_purpose
from .custom_widgets import (
    _DragScrollArea,
)
from .dropdown_styles import STANDARD_DROPDOWN_WIDTH
from .form_controls import FORM_CONTROL_WIDTH
from .button_styles import (
    density_thickness_mode_button_style,
    merge_group_button_style,
    merge_method_button_style,
    sandwich_toggle_button_style,
)
from .density_thickness_memory import (
    initialize_density_thickness_memory,
)
from .density_thickness_pair_constants import (
    DENSITY_SOURCE,
    DENSITY_THICKNESS_INPUT_SUFFIX,
    DENSITY_THICKNESS_SOURCE_PROPERTY,
    DENSITY_TOOLTIP,
    THICKNESS_SOURCE,
    THICKNESS_LABEL_INPUT_GAP,
    THICKNESS_TOOLTIP,
)
from .inline_live_slider_constants import (
    INLINE_LIVE_TOGGLE_TEXT,
    INLINE_LIVE_TOGGLE_TOOLTIP,
)
from .inline_live_slider_controller import InlineLiveSliderBinding
from .tpms_morphology_selector import TpmsMorphologySelector
from .coordinate_system_selector import create_mode_text_toggle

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


class _CompactModePageTitle(QLabel):
    """Keep room for the header buttons when the inspector is narrowed."""

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(0)
        return size

    def paintEvent(self, event):
        if self.width() >= super().minimumSizeHint().width():
            super().paintEvent(event)
            return
        text_rect = self.contentsRect()
        title = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, text_rect.width())
        with QPainter(self) as painter:
            painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
            painter.drawText(text_rect, self.alignment(), title)


class ModePageCoreMixin:
        def _input_button_font_px(self) -> int:
            return int(getattr(self.app, "input_button_font_size", DEFAULT_INPUT_BUTTON_FONT_SIZE))

        def _action_button_font_px(self) -> int:
            return int(getattr(self.app, "action_button_font_size", DEFAULT_ACTION_BUTTON_FONT_SIZE))

        def _input_text_font_px(self) -> int:
            return int(getattr(self.app, "input_text_font_size", DEFAULT_INPUT_TEXT_FONT_SIZE))

        def _combo_width_px(self) -> int:
            return STANDARD_DROPDOWN_WIDTH

        def _form_label_min_width_px(self) -> int:
            return FORM_LABEL_MIN_WIDTH

        def _form_row_spacing_px(self) -> int:
            return FORM_ROW_SPACING

        def _numeric_input_width_px(self) -> int:
            return FORM_CONTROL_WIDTH

        def _combo_style(self) -> str:
            return self.app._global_dropdown_style()

        def _is_fusion_mode(self, mode: str) -> bool:
            return is_fusion_mode(mode)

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

        def _sandwich_toggle_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
            return sandwich_toggle_button_style(active, font_px)

        def _density_thickness_mode_button_style(self, is_density: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
            return density_thickness_mode_button_style(is_density, font_px)

        def _merge_group_button_style(self, active: bool) -> str:
            font_px = int(getattr(self.app, "merge_button_font_size", DEFAULT_MERGE_BUTTON_FONT_SIZE))
            return merge_group_button_style(active, font_px)

        def _create_sandwich_row(self, mode: str, default_thickness: float = 1.0) -> QWidget:
            from ui_components.gui_slices import drain_slices

            return drain_slices(self._create_sandwich_row_steps(mode, default_thickness))

        def _create_sandwich_row_steps(self, mode, default_thickness=1.0, parent=None):
            container = QWidget(parent)
            layout = QVBoxLayout(container)
            layout.setContentsMargins(0, 0, 0, 0)
            row_widget = QWidget(container)
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(SANDWICH_ROW_SPACING)

            toggle = QPushButton("Sandwich")
            toggle.setCheckable(True)
            toggle.setFixedSize(SANDWICH_TOGGLE_WIDTH, SANDWICH_AXIS_BUTTON_WIDTH)
            toggle.setStyleSheet(self._sandwich_toggle_button_style(False))

            yield
            axis_group = QButtonGroup(row_widget)
            axis_group.setExclusive(True)
            axis_buttons = []
            for axis in SANDWICH_AXES:
                button = QPushButton(axis.upper())
                set_axis_selection_purpose(button, axis.upper())
                button.setCheckable(True)
                button.setFixedSize(SANDWICH_AXIS_BUTTON_WIDTH, SANDWICH_AXIS_BUTTON_WIDTH)
                button.setChecked(axis == DEFAULT_SANDWICH_AXIS)
                button.setStyleSheet(self._merge_method_button_style(button.isChecked()))
                button.toggled.connect(lambda checked, item=button: item.setStyleSheet(self._merge_method_button_style(checked)))
                axis_group.addButton(button)
                axis_buttons.append((axis, button))
                yield

            field = QLineEdit(str(default_thickness), row_widget)
            field.setAlignment(Qt.AlignLeft)
            validator = QDoubleValidator(0.01, 99999.9, 3)
            validator.setLocale(QLocale(QLocale.C))
            field.setValidator(validator)
            field.setFixedWidth(SANDWICH_INPUT_WIDTH)
            field.setEnabled(False)

            unit = QLabel("mm")
            unit.setEnabled(False)

            def _sync_sandwich_state(checked: bool) -> None:
                active = bool(checked)
                toggle.setStyleSheet(self._sandwich_toggle_button_style(active))
                field.setEnabled(active)
                unit.setEnabled(active)
                for _axis, button in axis_buttons:
                    button.setEnabled(active)

            toggle.toggled.connect(_sync_sandwich_state)
            _sync_sandwich_state(False)

            row.addWidget(toggle)
            for _axis, button in axis_buttons:
                row.addWidget(button)
            row.addSpacing(SANDWICH_ROW_SPACING)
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
            layout.addWidget(row_widget)
            yield
            from ui_components.sandwich_dimension_controls import create_sandwich_dimension_row
            layout.addWidget(create_sandwich_dimension_row(self, mode, toggle))
            yield
            layout.addWidget(create_sandwich_rounding_row(self, mode, toggle))
            return container

        def _add_density_mode_input(
            self,
            layout,
            mode: str,
            key: str,
            label_text: str,
            density_default: float = 30.0,
            thickness_default: float = DEFAULT_FIELD_THICKNESS_MM,
        ) -> None:
            thickness_key = f"{mode}{DENSITY_THICKNESS_INPUT_SUFFIX}"
            density_input, thickness_input = self._add_density_thickness_row(
                layout, key, thickness_key, label_text, density_default, thickness_default,
            )
            density_validator = QDoubleValidator(0.1, 99.9, 2)
            density_validator.setLocale(QLocale(QLocale.C))
            thickness_validator = QDoubleValidator(0.01, 99999.9, 3)
            thickness_validator.setLocale(QLocale(QLocale.C))
            density_input.setValidator(density_validator)
            thickness_input.setValidator(thickness_validator)
            density_input.setToolTip(DENSITY_TOOLTIP)
            thickness_input.setToolTip(THICKNESS_TOOLTIP)
            density_input.setProperty(DENSITY_THICKNESS_SOURCE_PROPERTY, DENSITY_SOURCE)
            initialize_density_thickness_memory(density_input, density_default, thickness_default)
            density_input.editingFinished.connect(
                lambda m=mode: self._recompute_density_thickness_pair(m, DENSITY_SOURCE)
            )
            thickness_input.editingFinished.connect(
                lambda m=mode: self._recompute_density_thickness_pair(m, THICKNESS_SOURCE)
            )

        def _add_density_thickness_row(
            self, layout, key, thickness_key, label_text, density_default, thickness_default, *, input_width=46,
        ):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(FORM_ROW_SPACING)

            field_label = QLabel(label_text)
            field_label.setMinimumWidth(self._form_label_min_width_px())

            density_input = QLineEdit(f"{density_default}")
            density_input.setAlignment(Qt.AlignLeft)
            density_input.setFixedSize(input_width, 20)
            density_input.setStyleSheet(self.app._global_line_edit_style())

            thickness_label = QLabel("Thickness")
            thickness_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
            thickness_input = QLineEdit(f"{thickness_default}")
            thickness_input.setAlignment(Qt.AlignLeft)
            thickness_input.setFixedSize(input_width, 20)
            thickness_input.setStyleSheet(self.app._global_line_edit_style())

            unit = QLabel("%")
            unit.setMinimumWidth(18)
            unit.setStyleSheet("font-size: 10px; color: #1E3018;")
            thickness_unit = QLabel("mm")
            thickness_unit.setMinimumWidth(18)
            thickness_unit.setStyleSheet("font-size: 10px; color: #1E3018;")

            self.app.inputs[key] = density_input
            self.app.inputs[thickness_key] = thickness_input
            self.app.input_meta[key] = {
                "label": field_label,
                "unit": unit,
                "base_text": label_text,
                "row": row_widget,
            }
            self.app.input_meta[thickness_key] = {
                "label": thickness_label,
                "unit": thickness_unit,
                "base_text": "Thickness",
                "row": row_widget,
            }

            row.addWidget(field_label)
            row.addWidget(density_input)
            row.addWidget(unit)
            row.addWidget(thickness_label)
            row.addSpacing(THICKNESS_LABEL_INPUT_GAP)
            row.addWidget(thickness_input)
            row.addWidget(thickness_unit)
            row.addStretch()
            layout.addWidget(row_widget)
            return density_input, thickness_input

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

        def _add_header_live_toggle(self, mode: str) -> QPushButton:
            toggle = create_mode_text_toggle(
                INLINE_LIVE_TOGGLE_TEXT,
                f"{INLINE_LIVE_TOGGLE_TEXT}: {INLINE_LIVE_TOGGLE_TOOLTIP}",
                checked_color=C_BTN_GREEN,
            )
            key = self.app.live_preview_policy.toggle_key(mode)
            self.app.inputs[key] = toggle
            header = self._mode_header_layouts[mode]
            # Keep Live after the stretch and before Negative.
            stretch = next((i for i in range(header.count()) if header.itemAt(i).spacerItem() is not None), header.count() - 1)
            header.insertWidget(stretch + 1, toggle)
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
            if self.app.current_main_tab == "lattice" and mode in FAMILY_MODES:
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
            scroll = _DragScrollArea(getattr(self.app, "stacked_widget", None))
            scroll.setObjectName("ModePageScroll")
            scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            container = QWidget()
            if getattr(self, "_incremental_page_build", False):
                self._incremental_page_container = container
            container.setStyleSheet("background: transparent;")
            layout = QVBoxLayout(container)
            layout.setContentsMargins(8, 8, 8, 8)
            layout.setSpacing(8)
            scroll.setWidget(container)
            # Set the inherited font floor before the page owns any controls.
            from ui_components.inspector_typography import enforce_inspector_font

            enforce_inspector_font(container)
            return scroll, container, layout

        def _mode_page_title_text(self, mode: str) -> str:
            """Return the visible sub-tab title for a mode page."""
            return self.app.mode_titles.get(mode, mode)

        def _add_mode_page_header(
            self, layout, mode: str, subtitle_text=None, coordinate_selector=False,
            post_title_widgets=(), trailing_title_widgets=(),
        ):
            """Add the selected sub-tab name before all page content."""
            from ui_components.gui_slices import drain_slices

            return drain_slices(self._add_mode_page_header_steps(
                layout, mode, subtitle_text, coordinate_selector,
                post_title_widgets, trailing_title_widgets,
            ))

        def _add_mode_page_header_steps(
            self,
            layout,
            mode: str,
            subtitle_text: str | None = None,
            coordinate_selector: bool = False,
            post_title_widgets: tuple[QWidget, ...] = (),
            trailing_title_widgets: tuple[QWidget, ...] = (),
        ) -> tuple[QLabel, QLabel | None]:
            """Add the selected sub-tab name before all page content."""
            title_type = _CompactModePageTitle if coordinate_selector else QLabel
            title = title_type(self._mode_page_title_text(mode))
            self._configure_mode_page_title(title)
            yield
            title_row = QHBoxLayout()
            title_row.setContentsMargins(0, 0, 0, 0)
            title_row.setSpacing(MODE_PAGE_HEADER_SPACING)
            title_row.addWidget(title)
            self._mode_header_layouts[mode] = title_row
            yield
            morphology_selector = self._create_tpms_morphology_selector(mode)
            yield
            if morphology_selector is not None and not coordinate_selector:
                title_row.addWidget(morphology_selector)
            title_row.addStretch()
            for widget in post_title_widgets:
                title_row.addWidget(widget)
            for widget in trailing_title_widgets:
                title_row.addWidget(widget)
            layout.addLayout(title_row)
            if morphology_selector is not None:
                if coordinate_selector:
                    layout.addWidget(morphology_selector, alignment=Qt.AlignmentFlag.AlignLeft)
                morphology_selector.setVisible(self.app.current_main_tab == "tpms")
            yield
            if coordinate_selector:
                self._add_coordinate_selector(mode)
                yield
            return title, self._add_mode_page_subtitle(layout, subtitle_text)

        def _create_tpms_morphology_selector(self, mode: str) -> QWidget | None:
            """Create the shared selector on every TPMS sub-tab page."""
            if mode not in TPMS_MODES or mode == "Gyroid-Diamond Morphing":
                return None
            selector = TpmsMorphologySelector(
                self.app.tpms_morphology,
                self.app.tpms_solid_phase,
                self.app._set_tpms_morphology,
                self._make_combo([]),
            )
            self.app.tpms_morphology_selectors[mode] = selector
            return selector

        def _place_tpms_morphology_next_to_structure(self, mode: str) -> None:
            """Move the shared morphology button beside the TPMS structure dropdown."""
            selector = self.app.tpms_morphology_selectors.get(mode)
            row_widget = self.app.input_meta.get(f"{mode}_type", {}).get("row")
            if selector is None or row_widget is None or row_widget.layout() is None:
                return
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
            title.setMinimumWidth(0)
            title.setWordWrap(True)

        def _add_mode_page_subtitle(self, layout, subtitle_text: str | None) -> QLabel | None:
            """Add optional mode subtitle after the mode title."""
            if subtitle_text is None:
                return None
            subtitle = QLabel(subtitle_text)
            subtitle.setProperty("role", "subtle")
            subtitle.setWordWrap(True)
            layout.addWidget(subtitle)
            return subtitle
