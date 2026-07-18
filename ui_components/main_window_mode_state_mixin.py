
import numpy as np

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import (
    QComboBox,
    QWidget,
)

from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.cad_structure_modes import CAD_STRUCTURE_MODE_DEFINITIONS, cad_structure_mode_definition
from services.core_layer_cell_size import core_layer_grid_cell_size
from services.fdm_surface_effect import apply_fdm_surface_effect
from services.file_dialog_history import get_open_file_name
from services.gcode_fdm_importer import import_gcode_as_fdm_model
from services.gcode_layer_solidifier import solidify_gcode_layers
from services.mesh_auto_spacing import auto_mesh_spacing
from services.mesh_spacing import (
    mesh_spacing_from_mm,
    mesh_spacing_text,
    mesh_spacing_unit_range,
    normalized_mesh_spacing,
)
from services.model_service_constants import (
    CENTER_GAP_ENABLED_KEY,
    CENTER_GAP_INPUT_SUFFIX,
    CENTER_GAP_MM_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_TOGGLE_SUFFIX,
    CORE_LAYERS_MODE,
    DEFAULT_FIELD_THICKNESS_MM,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
    WALL_LAYERS_COUNT_SUFFIX,
    WALL_LAYERS_GAP_SUFFIX,
    WALL_LAYERS_THICKNESS_SUFFIX,
)
from services.multiple_design_constants import (
    MULTIPLE_EMPTY_PREVIEW_MESSAGE,
    MULTIPLE_GRID_X_KEY,
    MULTIPLE_GRID_Y_KEY,
    MULTIPLE_GRID_Z_KEY,
    MULTIPLE_MODE,
    MULTIPLE_SAMPLE_MESH_KEY,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_VALUES_KEY,
    MULTIPLE_SPACING_INPUT_KEY,
    MULTIPLE_SELECTED_INDEX_KEY,
)

from constants import (
    C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED, INPUT_PANEL_DEFAULT_WIDTH,
    INPUT_PANEL_HINT_PADDING,
    INPUT_PANEL_MAX_WIDTH,
    MODE_INPUT_PANEL_MAX_WIDTHS,
    INPUT_PANEL_MIN_WIDTH,
    MODE_INPUT_PANEL_WIDTH_HINTS,
    STICKY_AUTO_MESH_BUTTON_TEXT,
)
from localization import UI_LABELS
from mode_catalog import FUSION_METHOD_DEFAULTS, NON_GENERATIVE_MODES
from ui_components import (
    _NoScrollComboBox,
)
from ui_components.button_styles import tight_action_button_style
from ui_components.mode_value_collectors import (
    collect_boundary_base_values,
    collect_core_layer_boundary_base_values,
    collect_cuboid_base_values,
    collect_density_boundary_base_values,
    collect_merge_region_values,
    collect_structure_values,
    family_from_main_tab,
    normalize_family_text,
    structure_density_value,
)

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
APP_VERSION = "1.0"
try:
    from app_version import APP_VERSION
except ImportError:
    pass

class MainWindowModeStateMixin:
        def _is_mesh_input_key(self, key: str) -> bool:
            return key.endswith("_mesh")

        def mesh_points_to_percent(self, points: float) -> int:
            min_points = float(self.mesh_quality_min_points)
            mid_points = float(self.mesh_quality_mid_points)
            max_points = float(self.mesh_quality_max_points)
            points = min(max(float(points), min_points), max_points)
            if points <= mid_points:
                low_span = max(mid_points - min_points, 1.0)
                return int(round(((points - min_points) / low_span) * 50.0))
            high_span = max(max_points - mid_points, 1.0)
            return int(round(50.0 + ((points - mid_points) / high_span) * 50.0))

        def _mesh_percent_to_points_v2(self, percent: float) -> int:
            min_points = float(self.mesh_quality_min_points)
            legacy_max_points = 52.0
            percent = min(max(float(percent), 0.0), 100.0)
            return int(round(min_points + ((legacy_max_points - min_points) * (percent / 100.0))))

        def mesh_percent_to_points(self, percent: float) -> int:
            min_points = float(self.mesh_quality_min_points)
            mid_points = float(self.mesh_quality_mid_points)
            max_points = float(self.mesh_quality_max_points)
            percent = min(max(float(percent), 0.0), 100.0)
            if percent <= 50.0:
                low_span = max(mid_points - min_points, 1.0)
                return int(round(min_points + (low_span * (percent / 50.0))))
            high_span = max(max_points - mid_points, 1.0)
            return int(round(mid_points + (high_span * ((percent - 50.0) / 50.0))))

        def get_val(self, key: str) -> float:
            widget = self.inputs[key]
            text = widget.text()
            if self._is_mesh_input_key(key):
                if self._is_auto_mesh_enabled(key):
                    return self._auto_mesh_spacing_for_key(key)
                return normalized_mesh_spacing(text, self._mesh_unit_for_key(key))
            return float(text) if text else 0.0

        def _is_auto_mesh_enabled(self, key: str) -> bool:
            button = self.input_meta.get(key, {}).get("auto")
            return bool(button is not None and hasattr(button, "isChecked") and button.isChecked())

        def _auto_mesh_spacing_for_key(self, key: str) -> float:
            if self._is_cad_structure_mesh_key(key):
                return auto_mesh_spacing(*self._cad_region_project_extents())
            values = [self._input_text(dimension_key) for dimension_key in self._auto_mesh_dimension_keys(key)]
            return auto_mesh_spacing(*values)

        def _is_cad_structure_mesh_key(self, key: str) -> bool:
            return key[:-5] in CAD_STRUCTURE_MODE_DEFINITIONS

        def _cad_region_project_extents(self) -> tuple[float, float, float]:
            regions = list(getattr(getattr(self, "region_studio_project", None), "regions", []) or [])
            if not regions:
                return 1.0, 1.0, 1.0
            from services.region_project_mesh import _load_imported_geometry

            boxes = [np.array(_load_imported_geometry(recipe.input).mesh.bounds, dtype=float) for recipe in regions]
            mins = np.min([[box[0], box[2], box[4]] for box in boxes], axis=0)
            maxs = np.max([[box[1], box[3], box[5]] for box in boxes], axis=0)
            return tuple(float(max(value, 0.001)) for value in (maxs - mins))

        def _auto_mesh_dimension_keys(self, key: str) -> tuple[str, str, str]:
            mode = key[:-5]
            return f"{mode}_lx", f"{mode}_ly", self._auto_mesh_height_key(mode)

        def _auto_mesh_height_key(self, mode: str) -> str:
            if mode == CORE_LAYERS_MODE:
                return f"{mode}_ly"
            return f"{mode}_lz"

        def _input_text(self, key: str) -> str:
            widget = self.inputs.get(key)
            return widget.text() if widget is not None and hasattr(widget, "text") else ""

        def _mesh_unit_for_key(self, key: str) -> str:
            unit_widget = self.input_meta.get(key, {}).get("unit")
            if unit_widget is not None and hasattr(unit_widget, "currentText"):
                return str(unit_widget.currentText())
            return "mm"

        def _on_mesh_unit_changed(self, key: str, unit_widget) -> None:
            widget = self.inputs.get(key)
            if widget is None or not hasattr(widget, "text"):
                return
            old_unit = str(unit_widget.property("previous_unit") or "mm")
            spacing_mm = normalized_mesh_spacing(widget.text(), old_unit)
            unit_widget.setProperty("previous_unit", unit_widget.currentText())
            widget.setText(mesh_spacing_text(spacing_mm, unit_widget.currentText()))
            if key == f"{self.current_mode}_mesh":
                self._sync_sticky_mesh_control()

        def _sticky_mesh_unit(self) -> str:
            combo = getattr(self, "sticky_mesh_unit_combo", None)
            if combo is not None and hasattr(combo, "currentText"):
                return str(combo.currentText())
            return "mm"

        def _set_sticky_mesh_value_mm(self, spacing_mm: float) -> None:
            unit = self._sticky_mesh_unit()
            minimum, maximum = mesh_spacing_unit_range(unit)
            self.sticky_mesh_input.blockSignals(True)
            self.sticky_mesh_input.setRange(minimum, maximum)
            self.sticky_mesh_input.setValue(mesh_spacing_from_mm(spacing_mm, unit))
            self.sticky_mesh_input.blockSignals(False)

        def _on_sticky_mesh_unit_changed(self, unit: str) -> None:
            old_unit = str(getattr(self, "_sticky_mesh_previous_unit", "mm"))
            spacing_mm = normalized_mesh_spacing(self.sticky_mesh_input.value(), old_unit)
            self._sticky_mesh_previous_unit = unit
            self._set_sticky_mesh_value_mm(spacing_mm)
            self._on_sticky_mesh_changed(self.sticky_mesh_input.value())

        def _on_sticky_mesh_auto_toggled(self, checked: bool) -> None:
            button = self._current_mesh_auto_button()
            if button is None:
                self._sync_sticky_mesh_control()
                return
            button.setChecked(bool(checked))

        def _current_mesh_auto_button(self):
            key = f"{self.current_mode}_mesh"
            return self.input_meta.get(key, {}).get("auto")

        def _set_sticky_mesh_auto_state(self, checked: bool, visible: bool) -> None:
            button = getattr(self, "sticky_mesh_auto_btn", None)
            if button is None:
                return
            button.blockSignals(True)
            button.setVisible(bool(visible))
            button.setChecked(bool(checked))
            button.blockSignals(False)
            self._style_sticky_mesh_auto_button(bool(checked))

        def _style_sticky_mesh_auto_button(self, active: bool) -> None:
            button = getattr(self, "sticky_mesh_auto_btn", None)
            if button is None:
                return
            button.setText(STICKY_AUTO_MESH_BUTTON_TEXT)
            button.setStyleSheet(tight_action_button_style(C_BTN_GREEN, self.page_builder._action_button_font_px()))

        def _sync_sticky_generate_all_button(self) -> None:
            button = getattr(self, "sticky_generate_all_btn", None)
            if button is None:
                return
            button.setVisible(self.current_mode == MULTIPLE_MODE)

        def _sandwich_values(self, mode: str) -> dict:
            toggle = self.inputs.get(f"{mode}_sandwich_en")
            thickness_key = f"{mode}_sandwich_thk"
            thickness = self.get_val(thickness_key) if thickness_key in self.inputs else 0.0
            enabled = bool(toggle is not None and hasattr(toggle, "isChecked") and toggle.isChecked())
            axis = next((item for item in ("x", "y", "z") if self._checked_input(f"{mode}_sandwich_axis_{item}")), "z")
            return {
                "sandwich_enabled": enabled,
                "sandwich_thickness": thickness,
                "sandwich_axis": axis,
            }

        def _with_sandwich(self, mode: str, values: dict) -> dict:
            values.update(self._sandwich_values(mode))
            return values

        def _checked_input(self, key: str) -> bool:
            widget = self.inputs.get(key)
            return bool(widget is not None and hasattr(widget, "isChecked") and widget.isChecked())

        def _is_parameter_menu_active(self, button) -> bool:
            return bool(button is not None and hasattr(button, "isChecked") and button.isChecked())

        def _is_twist_parameter_menu_active(self, mode: str) -> bool:
            controls = getattr(self, "twist_controls", {}).get(mode)
            if not isinstance(controls, dict):
                return False
            return self._is_parameter_menu_active(controls.get("button"))

        def _is_gradient_parameter_menu_active(self) -> bool:
            return self._is_parameter_menu_active(getattr(self, "_gradient_parameter_button", None))

        def _boundary_layer_values(self, mode: str) -> dict:
            toggle = self.inputs.get(f"{mode}_boundary_layers_en")
            enabled = bool(toggle is not None and hasattr(toggle, "isChecked") and toggle.isChecked())
            direction_widget = self.inputs.get(f"{mode}_boundary_layer_direction")
            direction = direction_widget.currentText() if isinstance(direction_widget, QComboBox) else "Outward"
            sides = {}
            for side in ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax", "radial", "sphere"):
                widget = self.inputs.get(f"{mode}_boundary_layer_{side}")
                sides[side] = bool(widget is not None and hasattr(widget, "isChecked") and widget.isChecked())
            return {
                "boundary_layers_enabled": enabled,
                "boundary_layer_thickness": self.get_val(f"{mode}_boundary_layer_thickness") if f"{mode}_boundary_layer_thickness" in self.inputs else 0.0,
                "boundary_layer_direction": direction,
                "boundary_layer_sides": sides,
            }

        def _with_boundary_layers(self, mode: str, values: dict) -> dict:
            values.update(self._boundary_layer_values(mode))
            return values

        def _wall_layer_values(self, mode: str) -> dict:
            thickness_key = f"{mode}{WALL_LAYERS_THICKNESS_SUFFIX}"
            enabled = mode == "Wall Layers" and thickness_key in self.inputs
            return {
                "wall_layers_enabled": enabled,
                "wall_layer_thickness": self._wall_layer_input_value(mode, WALL_LAYERS_THICKNESS_SUFFIX),
                "wall_layer_gap": self._wall_layer_input_value(mode, WALL_LAYERS_GAP_SUFFIX),
                "wall_layer_count": int(self._wall_layer_input_value(mode, WALL_LAYERS_COUNT_SUFFIX)),
            }

        def _wall_layer_input_value(self, mode: str, suffix: str) -> float:
            key = f"{mode}{suffix}"
            return self.get_val(key) if key in self.inputs else 0.0

        def _with_wall_layers(self, mode: str, values: dict) -> dict:
            values.update(self._wall_layer_values(mode))
            return values

        def _with_density_thickness_control(self, mode: str, values: dict, input_key: str) -> dict:
            toggle = self.inputs.get(f"{mode}_thickness_control_mode")
            use_density = bool(toggle is None or not hasattr(toggle, "isChecked") or toggle.isChecked())
            if use_density:
                values[THICKNESS_CONTROL_MODE_KEY] = "density"
            else:
                values[THICKNESS_CONTROL_MODE_KEY] = THICKNESS_CONTROL_MODE
                values[FIELD_THICKNESS_KEY] = self.get_val(input_key)
            return values

        def _apply_boundary_dimensions(self, values: dict) -> dict:
            boundary = values.get("boundary", "Cuboid")
            radius = max(float(values.get("radius", 0.0)), 0.0)
            if boundary == "Cylindrical":
                diameter = max(radius * 2.0, 1e-6)
                values["length"] = diameter
                values["width"] = diameter
            elif boundary == "Spherical":
                diameter = max(radius * 2.0, 1e-6)
                values["length"] = diameter
                values["width"] = diameter
                values["height"] = diameter
            return values

        def _boundary_combo_widgets(self) -> list[QComboBox]:
            widgets = []
            for key, widget in self.inputs.items():
                if key.endswith("_bound") and isinstance(widget, (QComboBox, _NoScrollComboBox)):
                    widgets.append(widget)
            return widgets

        def _sync_imported_geometry_boundary_options(self, auto_select: bool = False) -> None:
            previous_label = self.imported_geometry_boundary_label
            current_label = self.imported_geometry.name if self.imported_geometry is not None else None
            self.imported_geometry_boundary_label = current_label
            base_items = ["Cuboid", "Cylindrical", "Spherical"]

            for combo in self._boundary_combo_widgets():
                selected = combo.currentText()
                combo.blockSignals(True)
                combo.clear()
                combo.addItems(base_items)
                if current_label:
                    combo.addItem(current_label)
                target = current_label if auto_select and current_label else selected
                if target == previous_label and previous_label and current_label is None:
                    target = "Cuboid"
                index = combo.findText(target)
                combo.setCurrentIndex(index if index >= 0 else 0)
                combo.blockSignals(False)

            for mode in self.all_modes:
                if f"{mode}_bound" in self.inputs:
                    self.update_radius_state(mode)

        def _is_fusion_mode(self, mode: str) -> bool:
            return mode == "Fusion" or mode in FUSION_METHOD_DEFAULTS

        def _sequential_mode_prefix(self, mode: str) -> str:
            if mode == "Hybrid":
                return "hybrid"
            if mode == CORE_LAYERS_MODE:
                return "core_layers"
            if mode == "Fusion":
                return "fusion"
            if self._is_fusion_mode(mode):
                slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in mode).strip("_")
                return f"fusion_{slug}"
            return mode.lower()

        def _sequential_mode_state(self, mode: str) -> dict:
            prefix = self._sequential_mode_prefix(mode)
            return {
                "count_input_attr": f"{prefix}_count_input",
                "structure_widgets_attr": f"{prefix}_region_widgets",
                "merge_widgets_attr": f"{prefix}_merge_widgets",
            }

        def switch_main_tab(self, main_tab_id: str) -> None:
            if main_tab_id not in self.sub_tabs_by_main:
                return
            self.current_main_tab = main_tab_id
            self.page_builder.refresh_lattice_family_ui()
            available_modes = self.sub_tabs_by_main[main_tab_id]
            if self.current_mode not in available_modes:
                self.current_mode = available_modes[0]
            self.navigation_builder.refresh_sub_tabs()
            self.switch_sub_tab(self.current_mode, refresh_tabs=False)

        def switch_sub_tab(self, mode: str, refresh_tabs: bool = True) -> None:
            if mode not in self.page_index_by_mode:
                return

            if self.current_mode == "Texture Studio" and mode != "Texture Studio":
                self.set_texture_live_preview(False)

            self._cleanup_multiple_viewport_selection_if_needed(mode)

            # Clean up selection controller if leaving Texture Studio
            if getattr(self, "selection_controller", None) is not None:
                from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES
                if mode not in TEXTURE_WORKSPACE_MODES:
                    self.selection_controller.cleanup()
                    self.selection_controller = None

            if self.visual_preview_active:
                self._hide_visual_preview()
                if self.current_model is None:
                    self.preview_hint.show()
            self.current_mode = mode
            self.live_preview_mode = mode
            self._ensure_mode_page(mode)
            self.stacked_widget.setCurrentIndex(self.page_index_by_mode[mode])
            self._sync_sticky_mesh_control()
            self._sync_empty_preview_hint(mode)
            if hasattr(self, "_sync_left_panel_stack_height"):
                self._sync_left_panel_stack_height()
            if mode == "Region Studio":
                self.page_builder._region_studio_refresh_table()
            elif mode == "Contacts":
                self.page_builder._region_contacts_refresh()
            elif mode == "Surface Mesh":
                self.page_builder._refresh_mesh_workspace_summary()
            elif mode == MULTIPLE_MODE:
                self._ensure_multiple_viewport_selection_controller()

            # Initialize one shared selection controller for Texture Studio pages.
            from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES
            if mode in TEXTURE_WORKSPACE_MODES and self.selection_controller is None:
                from services.texture import SelectionController
                self.selection_controller = SelectionController(
                    self.plotter,
                    interactor=getattr(self, "preview_interactor", None),
                    on_selection_changed_cb=self.on_selection_changed,
                )
                if self.current_mesh is not None:
                    self.selection_controller.set_mesh(self.current_mesh)
                    self.selection_controller.set_pick_actor(self.current_mesh_actor)

            self.navigation_builder._apply_tab_styles()
            self._apply_mode_panel_width(mode)
            self._normalize_button_layout()
            self.status.setText(self.tr("ready"))

        def _cleanup_multiple_viewport_selection_if_needed(self, mode: str) -> None:
            controller = getattr(self, "multiple_viewport_selection_controller", None)
            if controller is None or mode == MULTIPLE_MODE:
                return
            controller.cleanup()
            self.multiple_viewport_selection_controller = None

        def _ensure_multiple_viewport_selection_controller(self) -> None:
            if getattr(self, "multiple_viewport_selection_controller", None) is not None:
                return
            from services.multiple_viewport_selection import MultipleViewportSelectionController
            self.multiple_viewport_selection_controller = MultipleViewportSelectionController(
                self,
                interactor=getattr(self, "preview_interactor", None),
            )

        def is_multiple_viewport_selection_active(self) -> bool:
            """Return whether viewport clicks may select Multiple samples."""
            return bool(
                self.current_mode == MULTIPLE_MODE
                and getattr(self, "current_model", None) is not None
                and getattr(self, "plotter", None) is not None
            )

        def select_multiple_sample_from_viewport(self, index: int) -> None:
            """Select a Multiple sample through the existing workspace owner."""
            selector = getattr(getattr(self, "page_builder", None), "_select_multiple_sample", None)
            if selector is not None:
                selector(index)

        def _sync_empty_preview_hint(self, mode: str) -> None:
            if self.current_model is not None or not hasattr(self, "preview_hint"):
                return
            text = MULTIPLE_EMPTY_PREVIEW_MESSAGE if mode == MULTIPLE_MODE else UI_LABELS[self.current_language]["view_empty"]
            self.preview_hint.setText(text)

        def _apply_mode_panel_width(self, mode: str) -> None:
            if not hasattr(self, "_set_input_panel_width"):
                return
            self._programmatic_panel_resize = True
            try:
                width = self._resolve_input_panel_width(mode)
                self._set_input_panel_width(width, update_controls=True, remember_manual=False)
            finally:
                self._programmatic_panel_resize = False

        def _resolve_input_panel_width(self, mode: str) -> int:
            manual = self._manual_input_panel_width_by_mode.get(mode)
            mode_maximum = MODE_INPUT_PANEL_MAX_WIDTHS.get(mode, INPUT_PANEL_MAX_WIDTH)
            if manual is not None:
                return min(mode_maximum, manual)
            measured = MODE_INPUT_PANEL_WIDTH_HINTS.get(mode)
            if measured is None:
                measured = self._measure_mode_panel_width(mode)
            return max(
                INPUT_PANEL_MIN_WIDTH,
                min(mode_maximum, measured),
            )

        def _measure_mode_panel_width(self, mode: str) -> int:
            if mode not in self.page_index_by_mode:
                return INPUT_PANEL_DEFAULT_WIDTH
            self._ensure_mode_page(mode)
            mode_index = self.page_index_by_mode.get(mode)
            if mode_index is None:
                return INPUT_PANEL_DEFAULT_WIDTH
            mode_widget = self.stacked_widget.widget(mode_index)
            if mode_widget is None:
                return INPUT_PANEL_DEFAULT_WIDTH
            mode_widget.adjustSize()
            return max(self._collect_mode_panel_width_candidates(mode_widget)) + INPUT_PANEL_HINT_PADDING

        def _collect_mode_panel_width_candidates(self, mode_widget: QWidget) -> list[int]:
            width_candidates: list[int] = self._mode_widget_width_candidates(mode_widget)
            if hasattr(self, "sticky_actions_group"):
                width_candidates.append(self.sticky_actions_group.minimumSizeHint().width())
            return width_candidates

        def _mode_widget_width_candidates(self, mode_widget: QWidget) -> list[int]:
            widgets = [mode_widget]
            widgets.extend(mode_widget.findChildren(QWidget))
            candidates = [self._widget_required_width(widget) for widget in widgets if self._should_measure_width_widget(widget)]
            return candidates or [mode_widget.minimumSizeHint().width()]

        @staticmethod
        def _should_measure_width_widget(widget: QWidget) -> bool:
            return bool(widget is not None and widget.isVisibleTo(widget.window()) and not widget.isWindow())

        @staticmethod
        def _widget_required_width(widget: QWidget) -> int:
            hint_width = widget.minimumSizeHint().width()
            minimum_width = widget.minimumWidth() if widget.minimumWidth() > 0 else 0
            return max(hint_width, minimum_width)

        def _sync_sticky_mesh_control(self) -> None:
            if hasattr(self, "sticky_actions_group"):
                hidden = self.current_mode in NON_GENERATIVE_MODES
                self.sticky_actions_group.setMaximumHeight(0 if hidden else 16777215)
                self.sticky_actions_group.setVisible(not hidden)
                self._sync_sticky_generate_all_button()
                if hasattr(self, "_sync_left_panel_content_spacer"):
                    self._sync_left_panel_content_spacer()
                self.left_panel.layout().activate()
            if self.current_mode in NON_GENERATIVE_MODES:
                return
            if hasattr(self, "sticky_cad_mesh_btn"):
                self.sticky_cad_mesh_btn.setVisible(self.current_mode in {"Region Studio", "Contacts"})
                self._style_sticky_cad_mesh_button(bool(getattr(self, "general_cad_mesh_enabled", False)))
            if self.current_mode in {"Region Studio", "Contacts"}:
                self._set_sticky_mesh_auto_state(False, False)
                if hasattr(self, "sticky_mesh_input"):
                    self.sticky_mesh_input.setEnabled(True)
                project = getattr(self, "region_studio_project", None)
                regions = list(getattr(project, "regions", []) or [])
                if regions and hasattr(self, "sticky_mesh_input"):
                    self._set_sticky_mesh_value_mm(normalized_mesh_spacing(getattr(regions[0], "mesh", self.sticky_mesh_input.value())))
                return
            widget = self.inputs.get(f"{self.current_mode}_mesh")
            if widget is None or not hasattr(self, "sticky_mesh_input"):
                self._set_sticky_mesh_auto_state(False, False)
                if hasattr(self, "sticky_mesh_input"):
                    self.sticky_mesh_input.setEnabled(True)
                return
            self._set_sticky_mesh_auto_state(self._is_auto_mesh_enabled(f"{self.current_mode}_mesh"), True)
            try:
                value = self.get_val(f"{self.current_mode}_mesh")
            except Exception:
                value = normalized_mesh_spacing(self.sticky_mesh_input.value())
            self._set_sticky_mesh_value_mm(value)
            self.sticky_mesh_input.setEnabled(not self._is_auto_mesh_enabled(f"{self.current_mode}_mesh"))

        def _refresh_fdm_target_summary(self) -> None:
            label = getattr(self, "printing_target_summary_label", None)
            if label is None:
                return
            label.setText(self._fdm_target_summary_text())

        def _fdm_target_summary_text(self) -> str:
            model = getattr(self, "printing_target_model", None)
            if model is None:
                gcode_path = getattr(self, "printing_gcode_source_path", None)
                if gcode_path:
                    return f"G-Code Loaded: {self._gcode_file_name(gcode_path)}"
                return "Current Target: None"
            title = getattr(model, "title", None) or getattr(model, "description", None) or "Generated Model"
            source = getattr(self, "printing_target_source_mode", "Current Model")
            applied = self._fdm_target_profile_summary()
            return f"Current Target: {title} | Source: {self.mode_titles.get(source, source)}{applied}"

        def _fdm_target_profile_summary(self) -> str:
            profile = getattr(self, "printing_target_fdm_profile", None)
            if not profile:
                return ""
            layer = float(profile.get("layer_thickness", 0.0) or 0.0)
            status = self._fdm_profile_status(profile)
            return f" | FDM: layer {layer:.3g} mm, {status}"

        def apply_fdm_printing_settings(self) -> bool:
            if getattr(self, "printing_gcode_source_path", None):
                return self._solidify_gcode_layers_for_fdm()
            target_model = self._active_fdm_target_model()
            if target_model is None:
                self.status.setText("Generate or import a model before applying FDM settings.")
                return False
            self._begin_fdm_apply_feedback()
            self.printing_target_model = target_model
            self._refresh_fdm_auto_mesh_value()
            profile = self._collect_fdm_printing_profile()
            self._set_fdm_apply_progress(35)
            effect_result = apply_fdm_surface_effect(target_model, profile)
            layer_metrics = effect_result.metrics
            self._set_fdm_apply_progress(70)
            self.printing_target_fdm_profile = profile
            self.current_model = effect_result.model
            self._store_fdm_layer_metrics(self.current_model, profile, layer_metrics)
            self._refresh_fdm_target_summary()
            self._render_current_model("FDM", preview=True)
            self._finish_fdm_apply_feedback()
            self.status.setText(self._fdm_apply_status(layer_metrics, profile))
            return True

        def import_gcode_for_fdm(self) -> bool:
            """Import a G-Code file using the shared last-directory dialog history."""
            filename = get_open_file_name(
                self,
                "Import G-Code",
                "",
                "G-Code Files (*.gcode *.gco *.gc *.nc *.txt);;All Files (*)",
            )
            if not filename:
                return False
            return self._import_gcode_for_fdm_path(filename)

        def _import_gcode_for_fdm_path(self, filename: str) -> bool:
            self._begin_fdm_apply_feedback()
            profile = self._collect_fdm_printing_profile()
            result = import_gcode_as_fdm_model(
                filename,
                float(profile.get("layer_thickness", 0.0) or 0.0),
                float(profile.get("nozzle_diameter", 0.0) or 0.0),
            )
            if result.model.vertices.size == 0:
                self._finish_fdm_apply_feedback()
                self.status.setText("No extruding G-code moves found.")
                return False
            self._set_fdm_apply_progress(70)
            self._apply_gcode_metadata_to_fdm_inputs(result.metrics)
            self.printing_target_model = result.model
            self._refresh_fdm_auto_mesh_value()
            profile = self._collect_fdm_printing_profile()
            self.printing_target_source_mode = "G-Code"
            self.printing_gcode_source_path = filename
            self.printing_gcode_metrics = result.metrics
            self.printing_target_fdm_profile = profile
            self._refresh_fdm_target_summary()
            return self._solidify_gcode_layers_for_fdm()

        def _apply_gcode_metadata_to_fdm_inputs(self, metrics: dict) -> None:
            gcode_keys = set(metrics.get("metadata_keys") or ())
            for name in ("layer_thickness", "nozzle_diameter"):
                from_gcode = name in gcode_keys
                if from_gcode:
                    self._set_fdm_input_value(name, metrics.get(name))
                self._set_fdm_field_locked(name, from_gcode)

        def _set_fdm_input_value(self, name: str, value) -> None:
            if value is None:
                return
            widget = self.inputs.get(f"printing_fdm_{name}")
            if widget is not None and hasattr(widget, "setText"):
                widget.setText(f"{float(value):.4g}")

        def _set_fdm_field_locked(self, name: str, locked: bool) -> None:
            key = f"printing_fdm_{name}"
            widget = self.inputs.get(key)
            if widget is not None and hasattr(widget, "setReadOnly"):
                widget.setReadOnly(locked)
            button = self.input_meta.get(key, {}).get("override")
            if button is not None and hasattr(button, "setVisible"):
                button.setVisible(locked)

        def _on_fdm_override_clicked(self, name: str) -> None:
            self._set_fdm_field_locked(name, False)
            widget = self.inputs.get(f"printing_fdm_{name}")
            if widget is not None and hasattr(widget, "setFocus"):
                widget.setFocus()

        def _solidify_gcode_layers_for_fdm(self) -> bool:
            filename = getattr(self, "printing_gcode_source_path", None)
            if not filename:
                self.status.setText("Import G-Code before solidifying layers.")
                return False
            self._begin_fdm_apply_feedback()
            profile = self._collect_fdm_printing_profile()
            result = solidify_gcode_layers(
                filename,
                float(profile.get("layer_thickness", 0.0) or 0.0),
                float(profile.get("mesh_size", 0.0) or 0.0),
            )
            if result.model.vertices.size == 0:
                return self._show_gcode_toolpath_fallback(filename, profile)
            self._set_fdm_apply_progress(70)
            self.current_model = result.model
            self._store_fdm_layer_metrics(self.current_model, profile, result.metrics)
            self.printing_target_model = result.model
            self.printing_target_source_mode = "G-Code Solid"
            self.printing_target_fdm_profile = profile
            self._refresh_fdm_target_summary()
            self._render_current_model("FDM", preview=True)
            self._finish_fdm_apply_feedback()
            self.status.setText(self._gcode_solidify_status(result.metrics))
            return True

        def _show_gcode_toolpath_fallback(self, filename: str, profile: dict) -> bool:
            result = import_gcode_as_fdm_model(
                filename,
                float(profile.get("layer_thickness", 0.0) or 0.0),
                float(profile.get("nozzle_diameter", 0.0) or 0.0),
            )
            if result.model.vertices.size == 0:
                self._finish_fdm_apply_feedback()
                self.status.setText("No closed contours or extrusion moves found.")
                return False
            return self._show_gcode_result_model(
                result.model,
                profile,
                "G-Code Toolpath",
                self._gcode_toolpath_fallback_status(result.metrics),
                result.metrics,
            )

        def _show_gcode_result_model(self, model, profile: dict, source_mode: str, status_text: str, metrics: dict) -> bool:
            self._set_fdm_apply_progress(70)
            self.current_model = model
            self._store_fdm_layer_metrics(self.current_model, profile, metrics)
            self.printing_target_model = model
            self.printing_target_source_mode = source_mode
            self.printing_target_fdm_profile = profile
            self._refresh_fdm_target_summary()
            self._render_current_model("FDM", preview=True)
            self._finish_fdm_apply_feedback()
            self.status.setText(status_text)
            return True

        def _begin_fdm_apply_feedback(self) -> None:
            self.status.setText("Applying FDM settings...")
            if hasattr(self, "_progress_timer"):
                self._progress_timer.stop()
            self._set_fdm_apply_progress(0)

        def _set_fdm_apply_progress(self, value: int) -> None:
            if not hasattr(self, "spinner"):
                return
            self.spinner.setValue(int(value))
            self.spinner.show()
            QApplication.processEvents()

        def _finish_fdm_apply_feedback(self) -> None:
            self._set_fdm_apply_progress(100)
            if hasattr(self, "spinner"):
                QTimer.singleShot(800, self.spinner.hide)

        def _active_fdm_target_model(self):
            target_model = getattr(self, "printing_target_model", None)
            if target_model is not None:
                return target_model
            current_model = getattr(self, "current_model", None)
            if current_model is None:
                return None
            self.printing_target_source_mode = getattr(self, "printing_target_source_mode", "Current Model")
            return current_model

        @staticmethod
        def _fdm_apply_status(layer_metrics: dict, profile: dict) -> str:
            if not layer_metrics.get("enabled"):
                return "FDM layer slicing skipped. Check layer thickness and target model."
            count = int(layer_metrics.get("layer_count", 0) or 0)
            thickness = float(layer_metrics.get("layer_thickness", 0.0) or 0.0)
            settings = MainWindowModeStateMixin._fdm_profile_status(profile)
            return f"FDM surface layers applied: {count} layer(s) at {thickness:.3g} mm; {settings}."

        @staticmethod
        def _fdm_profile_status(profile: dict) -> str:
            nozzle = float(profile.get("nozzle_diameter", 0.0) or 0.0)
            return f"nozzle {nozzle:.3g} mm"

        @staticmethod
        def _gcode_import_status(metrics: dict) -> str:
            layers = int(metrics.get("layer_count", 0) or 0)
            paths = int(metrics.get("path_count", 0) or 0)
            nozzle = float(metrics.get("nozzle_diameter", 0.0) or 0.0)
            layer = float(metrics.get("layer_thickness", 0.0) or 0.0)
            return f"G-code imported: {paths} extrusion path(s), {layers} layer(s), nozzle {nozzle:.3g} mm, layer {layer:.3g} mm."

        @staticmethod
        def _gcode_loaded_status(metrics: dict) -> str:
            layers = int(metrics.get("layer_count", 0) or 0)
            paths = int(metrics.get("path_count", 0) or 0)
            return f"G-code loaded: {paths} extrusion path(s), {layers} layer(s). Solid mesh is generated automatically."

        @staticmethod
        def _gcode_file_name(filename: str) -> str:
            from pathlib import Path

            return Path(filename).name

        @staticmethod
        def _gcode_solidify_status(metrics: dict) -> str:
            layers = int(metrics.get("layer_count", 0) or 0)
            loops = int(metrics.get("loop_count", 0) or 0)
            faces = int(metrics.get("face_count", 0) or 0)
            layer = float(metrics.get("layer_thickness", 0.0) or 0.0)
            return f"G-code layers solidified: {loops} contour loop(s), {layers} solid layer(s), {faces} face(s), layer {layer:.3g} mm."

        @staticmethod
        def _gcode_toolpath_fallback_status(metrics: dict) -> str:
            layers = int(metrics.get("layer_count", 0) or 0)
            paths = int(metrics.get("path_count", 0) or 0)
            nozzle = float(metrics.get("nozzle_diameter", 0.0) or 0.0)
            return f"No closed contours found; showing nozzle toolpath mesh: {paths} path(s), {layers} layer(s), nozzle {nozzle:.3g} mm."

        def stop_fdm_printing_operation(self) -> None:
            if self.stop_active_operations():
                return
            self.clear_current_model()
            self.status.setText("FDM operation stopped.")

        @staticmethod
        def _store_fdm_layer_metrics(model, profile: dict, layer_metrics: dict) -> None:
            payload = dict(getattr(model, "profile", {}) or {})
            payload["fdm_printing"] = dict(profile)
            payload["fdm_layer_metrics"] = dict(layer_metrics)
            model.profile = payload

        def _collect_fdm_printing_profile(self) -> dict:
            prefix = "printing_fdm_"
            profile = {}
            for key, widget in self.inputs.items():
                if not key.startswith(prefix):
                    continue
                name = key.removeprefix(prefix)
                profile[name] = self._fdm_profile_value(name, widget)
            return profile

        def _fdm_profile_value(self, name: str, widget):
            if name == "mesh_size" and self._is_fdm_auto_mesh_enabled():
                return self._fdm_auto_mesh_spacing()
            return self._fdm_widget_value(widget)

        def _on_fdm_mesh_auto_toggled(self, checked: bool) -> None:
            button = self._fdm_mesh_auto_button()
            widget = self.inputs.get("printing_fdm_mesh_size")
            if widget is not None:
                widget.setEnabled(not checked)
            if button is not None:
                button.setStyleSheet(self._fdm_auto_mesh_style(checked))
            self._refresh_fdm_auto_mesh_value()

        def _refresh_fdm_auto_mesh_value(self) -> None:
            if not self._is_fdm_auto_mesh_enabled():
                return
            widget = self.inputs.get("printing_fdm_mesh_size")
            if widget is not None and hasattr(widget, "setText"):
                widget.setText(f"{self._fdm_auto_mesh_spacing():.4g}")

        def _is_fdm_auto_mesh_enabled(self) -> bool:
            button = self._fdm_mesh_auto_button()
            return bool(button is not None and button.isChecked())

        def _fdm_mesh_auto_button(self):
            return self.input_meta.get("printing_fdm_mesh_size", {}).get("auto")

        @staticmethod
        def _fdm_auto_mesh_style(checked: bool) -> str:
            color = C_BTN_RED if checked else C_BTN_GREEN
            return f"QPushButton {{ background: {color}; color: white; border: none; border-radius: 4px; font-weight: 700; padding: 0px; }}"

        def _fdm_auto_mesh_spacing(self) -> float:
            length, width, height = self._fdm_target_dimensions()
            return auto_mesh_spacing(length, width, height)

        def _fdm_target_dimensions(self) -> tuple[float, float, float]:
            model = self._active_fdm_target_model()
            if model is None:
                return 1.0, 1.0, 1.0
            bounds = self._fdm_model_bounds(model)
            return tuple(float(max(value, 0.001)) for value in bounds)

        @staticmethod
        def _fdm_model_bounds(model) -> tuple[float, float, float]:
            mins = np.asarray(getattr(model, "grid_min", (0.0, 0.0, 0.0)), dtype=np.float32)
            maxs = np.asarray(getattr(model, "grid_max", (0.0, 0.0, 0.0)), dtype=np.float32)
            if np.any(maxs > mins):
                return tuple((maxs - mins).tolist())
            vertices = np.asarray(getattr(model, "vertices", []), dtype=np.float32)
            if vertices.size == 0:
                return 1.0, 1.0, 1.0
            return tuple((np.max(vertices, axis=0) - np.min(vertices, axis=0)).tolist())

        @staticmethod
        def _fdm_widget_value(widget):
            if hasattr(widget, "isChecked"):
                return bool(widget.isChecked())
            if hasattr(widget, "currentText"):
                return widget.currentText()
            if hasattr(widget, "text"):
                text = widget.text().strip()
                try:
                    return float(text)
                except ValueError:
                    return text
            return None

        def _on_sticky_mesh_changed(self, value: float) -> None:
            spacing_mm = normalized_mesh_spacing(value, self._sticky_mesh_unit())
            if self.current_mode in {"Region Studio", "Contacts"}:
                if bool(getattr(self, "general_cad_mesh_enabled", False)):
                    self.apply_sticky_mesh_to_cad_regions()
                return
            widget = self.inputs.get(f"{self.current_mode}_mesh")
            if widget is None:
                return
            if self._is_auto_mesh_enabled(f"{self.current_mode}_mesh"):
                return
            widget.setText(mesh_spacing_text(spacing_mm, self._mesh_unit_for_key(f"{self.current_mode}_mesh")))
            if self.current_mode == MULTIPLE_MODE:
                self._store_current_multiple_sample()

        def _store_current_multiple_sample(self) -> None:
            store = getattr(getattr(self, "page_builder", None), "_store_selected_multiple_sample", None)
            if store is not None:
                store()

        def generate_all_current_mode(self) -> None:
            """Generate the active mode after applying shared Multiple mesh state."""
            if self.current_mode == MULTIPLE_MODE:
                self._apply_sticky_mesh_to_multiple_samples()
            self.run_generator(self.current_mode)

        def _apply_sticky_mesh_to_multiple_samples(self) -> None:
            spacing_mm = normalized_mesh_spacing(self.sticky_mesh_input.value(), self._sticky_mesh_unit())
            for sample in getattr(self, "multiple_samples", []) or []:
                sample[MULTIPLE_SAMPLE_MESH_KEY] = spacing_mm
            self._sync_multiple_mesh_input(spacing_mm)

        def _sync_multiple_mesh_input(self, spacing_mm: float) -> None:
            key = f"{MULTIPLE_MODE}_mesh"
            widget = self.inputs.get(key)
            if widget is None or not hasattr(widget, "setText"):
                return
            widget.setText(mesh_spacing_text(spacing_mm, self._mesh_unit_for_key(key)))

        def _style_sticky_cad_mesh_button(self, active: bool) -> None:
            button = getattr(self, "sticky_cad_mesh_btn", None)
            if button is None:
                return
            button.setText("Mesh")
            button.setToolTip("General CAD mesh is ON." if active else "General CAD mesh is OFF.")
            if active:
                button.setStyleSheet(
                    f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; "
                    "border-radius: 6px; border: 1px solid #17385C; padding: 0px; font-size: 10px; }}"
                    "QPushButton:hover { border: 1px solid #0F2745; }"
                    "QPushButton:pressed { padding: 0px; }"
                )
            else:
                button.setStyleSheet(
                    "QPushButton { background: #E4E0D5; color: #6E6758; font-weight: 700; "
                    "border-radius: 6px; border: 1px solid #C8BEAA; padding: 0px; font-size: 10px; }"
                    "QPushButton:hover { border: 1px solid #AFA48F; }"
                    "QPushButton:pressed { padding: 0px; }"
                )

        def apply_sticky_mesh_to_cad_regions(self) -> None:
            if self.current_mode not in {"Region Studio", "Contacts"}:
                return
            button = getattr(self, "sticky_cad_mesh_btn", None)
            if button is not None:
                self.general_cad_mesh_enabled = bool(button.isChecked())
                self._style_sticky_cad_mesh_button(self.general_cad_mesh_enabled)
            if not bool(getattr(self, "general_cad_mesh_enabled", False)):
                self.status.setText("General Mesh OFF.")
                return
            project = getattr(self, "region_studio_project", None)
            regions = list(getattr(project, "regions", []) or [])
            if not regions:
                self.status.setText("Import geometry first.")
                return
            mesh_value = normalized_mesh_spacing(self.sticky_mesh_input.value(), self._sticky_mesh_unit())
            for control in getattr(self, "region_studio_controls", []) or []:
                mesh_input = control.get("mesh") if isinstance(control, dict) else None
                if mesh_input is None:
                    continue
                mesh_input.blockSignals(True)
                mesh_input.setValue(mesh_value)
                mesh_input.blockSignals(False)
            for recipe in regions:
                recipe.mesh = mesh_value
            if hasattr(self.page_builder, "_region_studio_sync_project"):
                self.page_builder._region_studio_sync_project()
            self.status.setText(f"CAD mesh spacing: {mesh_value:.4g} mm applied to {len(regions)} region(s).")

        def _collect_mode_values(self, mode: str) -> dict:
            if mode == MULTIPLE_MODE:
                return self._collect_multiple_values()
            if mode in CAD_STRUCTURE_MODE_DEFINITIONS:
                return self._collect_cad_structure_values(mode)
            if mode == "Equation":
                return self._apply_boundary_dimensions({
                    **collect_boundary_base_values(mode, self.get_val, self.inputs),
                    "cell": 1.0,
                    "density": 30.0,
                    "tpms": "Custom Equation",
                    "lattice_family": "tpms",
                    "custom_enabled": True,
                    "equation_type": self.inputs["Equation_type"].currentText(),
                    "custom_equation": self.inputs["Equation_custom_eq"].toPlainText().strip(),
                })
            if mode in {"Weierstrass Parametric", "Weierstrass Implicit"}:
                values = self._apply_boundary_dimensions({
                    **collect_boundary_base_values(mode, self.get_val, self.inputs),
                    "cell": 1.0,
                    "density": 30.0,
                    "tpms": mode,
                    "lattice_family": "tpms",
                    "weierstrass_surface": self.inputs[f"{mode}_surface"].currentText(),
                    "surface_thickness": self.get_val(f"{mode}_thickness"),
                    "repeat_count_x": int(self.get_val(f"{mode}_repeat_count_x")),
                    "repeat_count_y": int(self.get_val(f"{mode}_repeat_count_y")),
                    "repeat_count_z": int(self.get_val(f"{mode}_repeat_count_z")),
                })
                if mode == "Weierstrass Implicit":
                    values["custom_equation"] = self.inputs[f"{mode}_custom_eq"].toPlainText().strip()
                    values["custom_parameters"] = f"a={self.get_val(f'{mode}_a')}"
                else:
                    values["parameter_min"] = self.get_val(f"{mode}_umin")
                    values["parameter_max"] = self.get_val(f"{mode}_umax")
                    values["parameter_samples"] = int(self.get_val(f"{mode}_samples"))
                    values["surface_scale"] = self.get_val(f"{mode}_scale")
                return values
            if mode == "Waffle Slabs":
                return self._with_sandwich(mode, {
                    **collect_cuboid_base_values(mode, self.get_val),
                    "plate_thickness": self.get_val("waffle_top_thickness"),
                    "rib_width": self.get_val("waffle_rib_width"),
                    "rib_depth": self.get_val("waffle_rib_depth"),
                    "spacing_x": self.get_val("waffle_spacing_x"),
                    "spacing_y": self.get_val("waffle_spacing_y"),
                    "edge_margin": self.get_val("waffle_edge_margin"),
                    "pattern_repeat_x": self.get_val(f"{mode}_pattern_repeat_x"),
                    "pattern_repeat_y": self.get_val(f"{mode}_pattern_repeat_y"),
                    "tpms": mode,
                    "lattice_family": "plate",
                })
            if mode == "Folded Plate Structures":
                return self._with_sandwich(mode, {
                    **collect_cuboid_base_values(mode, self.get_val),
                    "plate_thickness": self.get_val("folded_thickness"),
                    "fold_count": self.get_val("folded_count"),
                    "fold_amplitude": self.get_val("folded_amplitude"),
                    "pattern_repeat_x": self.get_val(f"{mode}_pattern_repeat_x"),
                    "pattern_repeat_y": self.get_val(f"{mode}_pattern_repeat_y"),
                    "tpms": mode,
                    "lattice_family": "plate",
                })
            if mode == "Shell Structures":
                return self._with_sandwich(mode, {
                    **collect_cuboid_base_values(mode, self.get_val),
                    "plate_thickness": self.get_val("shell_thickness"),
                    "shell_type": self.inputs["shell_type"].currentText(),
                    "shell_rise": self.get_val("shell_rise"),
                    "pattern_repeat_x": self.get_val(f"{mode}_pattern_repeat_x"),
                    "pattern_repeat_y": self.get_val(f"{mode}_pattern_repeat_y"),
                    "tpms": mode,
                    "lattice_family": "plate",
                })
            if mode == "Custom Field":
                return self._apply_boundary_dimensions(self._with_boundary_layers(
                    mode,
                    self._with_sandwich(mode, self._with_density_thickness_control(mode, {
                        **collect_boundary_base_values(mode, self.get_val, self.inputs),
                        "cell": self.get_val("cf_cell"),
                        "density": self.get_val("cf_density"),
                        "tpms": "Custom Field",
                        "custom_name": self.inputs["cf_name"].text().strip() or "Custom Field",
                        "custom_enabled": True,
                        "custom_equation": self.inputs["Custom Field_custom_eq"].toPlainText().strip(),
                        "custom_parameters": self.inputs["cf_params"].toPlainText(),
                    }, "cf_density")
                )))
            if mode == "Wall Layers":
                lattice_family = "lattice" if self.current_main_tab == "lattice" else "tpms"
                values = self._with_sandwich(mode, self._with_density_thickness_control(mode, {
                    **collect_boundary_base_values(mode, self.get_val, self.inputs),
                    "cell": self.get_val("Wall Layers_cell"),
                    "density": self.get_val("Wall Layers_dens"),
                    "tpms": self.inputs["Wall Layers_type"].currentText(),
                    "lattice_family": lattice_family,
                    "custom_enabled": bool(self.inputs["Wall Layers_custom_enabled"].isChecked()),
                    "custom_equation": self.inputs["Wall Layers_custom_eq"].toPlainText().strip(),
                }, "Wall Layers_dens"))
                values[CENTER_GAP_ENABLED_KEY] = True
                values[CENTER_GAP_MM_KEY] = self.get_val(f"{mode}{CENTER_GAP_INPUT_SUFFIX}")
                values["wall_layers_enabled"] = False
                return self._apply_boundary_dimensions(self._with_boundary_layers(mode, values))
            if mode == "Voronoi Cell":
                return self._apply_boundary_dimensions(self._with_boundary_layers(mode, self._with_sandwich(mode, {
                    **collect_density_boundary_base_values(mode, self.get_val, self.inputs),
                    "cell": self.get_val(f"{mode}_cell"),
                    "seed_count": self.get_val("Voronoi_seed_count"),
                    "random_seed": self.get_val("Voronoi_random_seed"),
                    "tpms": mode,
                    "lattice_family": "porous",
                })))
            if mode == "Advanced Voronoi":
                return self._apply_boundary_dimensions(self._with_boundary_layers(mode, self._with_sandwich(mode, {
                    **collect_density_boundary_base_values(mode, self.get_val, self.inputs),
                    "cell": self.get_val(f"{mode}_cell"),
                    "seed_count": self.get_val("Advanced Voronoi_seed_count"),
                    "random_seed": self.get_val("Advanced Voronoi_random_seed"),
                    "weight_scale": self.get_val("Advanced Voronoi_weight_scale"),
                    "centroidal_iterations": self.get_val("Advanced Voronoi_centroidal_iterations"),
                    "weighted_voronoi": self.inputs["Advanced Voronoi_weighted"].isChecked(),
                    "centroidal_voronoi": self.inputs["Advanced Voronoi_centroidal"].isChecked(),
                    "tpms": mode,
                    "lattice_family": "porous",
                })))
            if mode == "Stochastic Foam":
                return self._apply_boundary_dimensions(self._with_boundary_layers(mode, self._with_sandwich(mode, {
                    **collect_density_boundary_base_values(mode, self.get_val, self.inputs),
                    "cell": self.get_val(f"{mode}_cell"),
                    "foam_sigma": self.get_val("Stochastic_sigma"),
                    "random_seed": self.get_val("Stochastic_random_seed"),
                    "tpms": mode,
                    "lattice_family": "porous",
                })))
            if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                state = self._sequential_mode_state(mode)
                structure_widgets = getattr(self, state["structure_widgets_attr"], [])
                merge_widgets = getattr(self, state["merge_widgets_attr"], [])
                structures = collect_structure_values(
                    structure_widgets,
                    lambda region: normalize_family_text(region["family"].currentText()),
                    self._sequential_structure_color,
                    structure_density_value,
                )
                merge_regions = collect_merge_region_values(merge_widgets, self._collect_merge_parameter_value)
                n = len(structures)
                avg_density = sum(r["density"] for r in structures) / max(n, 1)
                core_toggle = self.inputs.get(f"{mode}{CORE_LAYER_TOGGLE_SUFFIX}")
                cell = core_layer_grid_cell_size(structures) if mode == CORE_LAYERS_MODE else self.get_val(f"{mode}_cell")
                base_values = (
                    collect_core_layer_boundary_base_values(mode, self.get_val, self.inputs)
                    if mode == CORE_LAYERS_MODE
                    else collect_boundary_base_values(mode, self.get_val, self.inputs)
                )
                return self._apply_boundary_dimensions(self._with_boundary_layers(mode, self._with_sandwich(mode, {
                    **base_values,
                    "cell": cell,
                    "density": avg_density,
                    CORE_LAYER_ENABLED_KEY: bool(core_toggle and core_toggle.isChecked()),
                    "merge_axis": self.inputs[f"{mode}_axis"].currentText(),
                    "structures": structures,
                    "merge_regions": merge_regions,
                    "tpms": mode,
                    "lattice_family": "fusion",
                })))
            if mode in ADVANCED_POROUS_MODES:
                generator = get_advanced_porous_generator(mode)
                values = self._apply_boundary_dimensions(self._with_boundary_layers(mode, self._with_sandwich(mode, {
                    **collect_density_boundary_base_values(mode, self.get_val, self.inputs),
                    "tpms": mode,
                    "lattice_family": "porous",
                })))
                for parameter in generator.parameter_definitions():
                    values[parameter.key] = self.get_val(f"{mode}_{parameter.key}")
                    values[f"advanced_param_{parameter.key}"] = values[parameter.key]
                return values

            family_modes = {"Auxetic", "Gradient", "Hybrid", "Anisotropic", "Graded", "Shift", "Hierarchic", "Normal"}
            if self.current_main_tab == "auxetic" and mode in family_modes:
                lattice_family = "auxetic"
            elif self.current_main_tab == "lattice" and mode in family_modes:
                lattice_family = "lattice"
            else:
                lattice_family = "tpms"

            values = {
                **collect_boundary_base_values(mode, self.get_val, self.inputs),
                "lattice_family": lattice_family,
            }
            type_widget = self.inputs.get(f"{mode}_type")
            if type_widget is not None:
                values["tpms"] = type_widget.currentText()
            custom_enabled_widget = self.inputs.get(f"{mode}_custom_enabled")
            custom_eq_widget = self.inputs.get(f"{mode}_custom_eq")
            if custom_enabled_widget is not None and custom_eq_widget is not None:
                values["custom_enabled"] = custom_enabled_widget.isChecked()
                values["custom_equation"] = custom_eq_widget.toPlainText().strip()

            twist_enabled_widget = self.inputs.get(f"{mode}_twist_enabled")
            after_twist_widget = self.inputs.get(f"{mode}_twist_after_generated")
            twist_menu_active = self._is_twist_parameter_menu_active(mode)
            twist_enabled = bool(twist_menu_active and twist_enabled_widget is not None and twist_enabled_widget.isChecked())
            after_twist_enabled = bool(twist_menu_active and after_twist_widget is not None and after_twist_widget.isChecked())
            if twist_enabled or after_twist_enabled:
                twist_system = self.page_builder._coordinate_system_for_mode(mode)
                twist_axes = self.page_builder._twist_axes_for_system(twist_system)
                values["twist_enabled"] = twist_enabled
                values["twist_system"] = twist_system
                values["twist_after_generated"] = after_twist_enabled
                values["twist_components"] = {
                    axis_key: self.get_val(f"{mode}_twist_{index}")
                    for index, (axis_key, _label_key) in enumerate(twist_axes)
                }

            if mode == "Anisotropic":
                values.update({
                    "cell_x":  self.get_val("aniso_cx"),
                    "cell_y":  self.get_val("aniso_cy"),
                    "cell_z":  self.get_val("aniso_cz"),
                    "density": self.get_val("aniso_dens"),
                })
            elif mode == "Gradient":
                gmode = getattr(self, "_gradient_mode", "density")  # set by mode_pages toggle
                gradient_menu_active = self._is_gradient_parameter_menu_active()
                if not gradient_menu_active:
                    gmode = "density"
                values.update({
                    "cell":          self.get_val("g_cell"),
                    "gradient_mode": gmode,
                    "gradient_coord_system": getattr(self, "_gradient_coord_system", "cartesian"),
                    "gradient_helical_enabled": gradient_menu_active and self.inputs["g_helical_en"].isChecked(),
                    "gradient_helical_turns": self.get_val("g_helical_turns"),
                    "gradient_helical_soft": gradient_menu_active and self.inputs["g_helical_soft"].isChecked(),
                    "gradient_helical_softness": self.get_val("g_helical_softness"),
                    "cp_density":    self.get_val("g_cp_dens") if gmode == "cell_pitch" else 30.0,
                    "grad_x":  gradient_menu_active and self.inputs["g_x_en"].isChecked(),
                    "x_start": self.get_val("g_x_s"),
                    "x_end":   self.get_val("g_x_e"),
                    "grad_y":  gradient_menu_active and self.inputs["g_y_en"].isChecked(),
                    "y_start": self.get_val("g_y_s"),
                    "y_end":   self.get_val("g_y_e"),
                    "grad_z":  gradient_menu_active and self.inputs["g_z_en"].isChecked(),
                    "z_start": self.get_val("g_z_s"),
                    "z_end":   self.get_val("g_z_e"),
                })
            elif mode == "Graded":
                values.update({
                    "density":    self.get_val("gr_dens"),
                    "grade_mode": getattr(self, "graded_mode_value", "mm"),
                    "gr_xs": self.get_val("gr_xs"),
                    "gr_xe": self.get_val("gr_xe"),
                    "gr_ys": self.get_val("gr_ys"),
                    "gr_ye": self.get_val("gr_ye"),
                    "gr_zs": self.get_val("gr_zs"),
                    "gr_ze": self.get_val("gr_ze"),
                })
            elif mode == "Hybrid":
                structures = collect_structure_values(
                    getattr(self, "hybrid_region_widgets", []),
                    lambda _region: family_from_main_tab(self.current_main_tab),
                    self._sequential_structure_color,
                    structure_density_value,
                )
                merge_regions = collect_merge_region_values(
                    getattr(self, "hybrid_merge_widgets", []),
                    self._collect_merge_parameter_value,
                )
                values.update({
                    "cell":         self.get_val("hy_cell"),
                    "merge_axis":   self.inputs["hy_axis"].currentText(),
                    "structures":   structures,
                    "merge_regions": merge_regions,
                })
            elif mode == "Hierarchic":
                secondary_family = self.inputs["hi_family2"].currentText().strip().lower()
                values.update({
                    "cell":            self.get_val("hi_c1"),
                    "density":         self.get_val("hi_dens"),
                    "primary_cell":    self.get_val("hi_c1"),
                    "secondary_cell":  self.get_val("hi_c2"),
                    "blend_ratio":     self.get_val("hi_blend"),
                    "secondary_family": "porous" if secondary_family == "porous" else ("auxetic" if secondary_family == "auxetic" else ("lattice" if secondary_family == "lattice" else "tpms")),
                    "tpms_secondary":  self.inputs["hi_type2"].currentText(),
                })
            elif mode == "Shift":
                values.update(self._with_density_thickness_control(mode, {
                    "cell":        self.get_val("Shift_cell"),
                    "shift_angle": self.get_val("shift_angle"),
                    "shift_axis":  self.inputs["shift_axis"].currentText(),
                    "density":     self.get_val("Shift_dens"),
                }, "Shift_dens"))
            elif mode == "Auxetic":
                values.update(self._with_density_thickness_control(mode, {
                    "cell":    self.get_val("Auxetic_cell"),
                    "density": self.get_val("Auxetic_dens"),
                    "auxetic_angle": self.get_val("Auxetic_angle"),
                    "tpms":    self.inputs[f"{mode}_type"].currentText(),
                }, "Auxetic_dens"))
            else:
                values.update(self._with_density_thickness_control(mode, {
                    "cell":    self.get_val("Normal_cell"),
                    "density": self.get_val("Normal_dens"),
                }, "Normal_dens"))

            return self._apply_boundary_dimensions(self._with_boundary_layers(mode, self._with_wall_layers(mode, self._with_sandwich(mode, values))))

        def _collect_multiple_values(self) -> dict:
            if hasattr(self.page_builder, "_prepare_multiple_samples_for_generation"):
                self.page_builder._prepare_multiple_samples_for_generation()
            elif hasattr(self.page_builder, "_store_selected_multiple_sample"):
                self.page_builder._store_selected_multiple_sample()
            return {
                MULTIPLE_SAMPLE_VALUES_KEY: list(getattr(self, "multiple_samples", []) or []),
                MULTIPLE_SAMPLE_SPACING_KEY: self.get_val(MULTIPLE_SPACING_INPUT_KEY),
                MULTIPLE_GRID_X_KEY: int(getattr(self, "multiple_grid_x", 1)),
                MULTIPLE_GRID_Y_KEY: int(getattr(self, "multiple_grid_y", 1)),
                MULTIPLE_GRID_Z_KEY: int(getattr(self, "multiple_grid_z", 1)),
                MULTIPLE_SELECTED_INDEX_KEY: int(getattr(self, "multiple_selected_index", 0)),
            }

        def _collect_cad_structure_values(self, mode: str) -> dict:
            definition = cad_structure_mode_definition(mode)
            return self._with_density_thickness_control(mode, {
                "cell": self.get_val(f"{mode}_cell"),
                "density": self.get_val(f"{mode}_dens"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "tpms": self.inputs[f"{mode}_type"].currentText(),
                "lattice_family": definition.family,
            }, f"{mode}_dens")

        def _prepare_cad_region_generation(self, mode: str) -> None:
            if mode not in CAD_STRUCTURE_MODE_DEFINITIONS:
                return
            self._apply_cad_structure_mode_to_regions(mode)

        def _apply_cad_structure_mode_to_regions(self, mode: str) -> None:
            values = self._collect_cad_structure_values(mode)
            regions = list(getattr(getattr(self, "region_studio_project", None), "regions", []) or [])
            for recipe in regions:
                recipe.family = str(values["lattice_family"])
                recipe.structure = str(values["tpms"])
                recipe.cell = float(values["cell"])
                recipe.density = float(values["density"])
                recipe.mesh = normalized_mesh_spacing(values["mesh"])
                recipe.thickness_control_mode = str(values.get(THICKNESS_CONTROL_MODE_KEY, "density"))
                recipe.field_thickness = float(values.get(FIELD_THICKNESS_KEY, DEFAULT_FIELD_THICKNESS_MM))
