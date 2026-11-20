from ui_components.main_window_navigation_async_mixin import MainWindowNavigationAsyncMixin
from services.sandwich_rounding_constants import SANDWICH_ROUNDING_KEY, SANDWICH_ROUNDING_SUFFIX
from .language_update_helpers import refresh_active_inspector_labels
from .command_bar_constants import INSPECTOR_DEFAULT_WIDTH
from .command_button import refresh_command_button
import numpy as np

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QWidget

from services.file_dialog_history import get_open_file_name
from services.application_edition_constants import (
    PUBLIC_RELEASE_CAD_MAIN_TAB_ID,
    PUBLIC_RELEASE_CAD_STUDIO_MODE,
)
from services.application_edition_policy import is_main_tab_available
from services.mesh_auto_spacing import auto_mesh_resolution, auto_mesh_spacing
from services.mesh_auto_spacing_constants import AUTO_MESH_DEFAULT_QUALITY
from services.mesh_spacing import (
    mesh_spacing_from_mm,
    mesh_spacing_text,
    mesh_spacing_unit_range,
    normalized_mesh_spacing,
)
from services.model_service_constants import (
    CORE_LAYERS_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
    WALL_LAYERS_COUNT_SUFFIX,
    WALL_LAYERS_GAP_SUFFIX,
    WALL_LAYERS_THICKNESS_SUFFIX,
)
from ui_components.auto_mesh_input_keys import (
    AUTO_MESH_CELL_INPUT_KEYS,
    AUTO_MESH_THICKNESS_INPUT_KEYS,
)
from ui_components.density_thickness_pair_constants import (
    DENSITY_SOURCE,
    DENSITY_THICKNESS_INPUT_SUFFIX,
    DENSITY_THICKNESS_SOURCE_PROPERTY,
    THICKNESS_SOURCE,
)
from services.multiple_design_constants import (
    MULTIPLE_EMPTY_PREVIEW_MESSAGE,
    MULTIPLE_MODE,
    MULTIPLE_SAMPLE_MESH_KEY,
)
from services.ui_performance_constants import (
    UI_ACTION_SUB_TAB_SWITCH,
    UI_STEP_ACTIVE_PAGE_SELECTED,
    UI_STEP_LEAVE_CURRENT_MODE,
    UI_STEP_MODE_CONTROLS_SYNCHRONIZED,
    UI_STEP_MODE_STATE_UPDATED,
    UI_STEP_NAVIGATION_FINALIZED,
    UI_STEP_TEXTURE_WORKSPACE_SYNCHRONIZED,
    UI_STEP_WORKSPACE_SYNCHRONIZED,
)
from services.ui_performance_log import (
    begin_ui_performance,
    finish_ui_performance,
    record_ui_performance_step,
)

from constants import (
    C_BTN_GREEN, C_BTN_RED,
    STICKY_AUTO_MESH_BUTTON_TEXT,
)
from localization import UI_LABELS
from mode_catalog import FUSION_METHOD_DEFAULTS, NON_GENERATIVE_MODES, TPMS_MAIN_TAB_ID
from services.mesh_workbench_constants import MESH_MODE
from services.fusion_mode_constants import is_fusion_mode
from ui_components import (
    _NoScrollComboBox,
)
from ui_components.button_styles import tight_action_button_style
from ui_components.cad_region_mesh_mixin import CadRegionMeshMixin
from ui_components.main_window_mode_value_mixin import MainWindowModeValueMixin
from ui_components.fdm_background_operations_mixin import FdmBackgroundOperationsMixin
from ui_components.sticky_actions_bar import set_status_action_buttons_visible

class MainWindowModeStateMixin(
    MainWindowNavigationAsyncMixin,
    CadRegionMeshMixin,
    FdmBackgroundOperationsMixin,
    MainWindowModeValueMixin,
):
        def open_region_studio(self) -> None:
            """Open Region Studio inside the shared application workbench."""
            if not is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID):
                return
            self.switch_main_tab(PUBLIC_RELEASE_CAD_MAIN_TAB_ID)
            self.switch_sub_tab(PUBLIC_RELEASE_CAD_STUDIO_MODE)

        def open_region_studio_project(self, project_path: str) -> None:
            """Load a Region Studio project inside the shared workbench."""
            from services.region_project_repository import load_region_project

            self.open_region_studio()
            self.submit_background(
                "region-studio-project-open", lambda: load_region_project(project_path),
                lambda project: self._apply_loaded_studio_project(project_path, project),
            )

        def _apply_loaded_studio_project(self, project_path, project) -> None:
            self.region_studio_project = project
            self.page_builder._region_studio_refresh_table()
            self.page_builder._region_contacts_refresh()
            self.page_builder._show_region_import_preview()
            self.status.setText(f"Region project loaded: {project_path}")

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
            return auto_mesh_resolution(
                self._auto_mesh_preview_values(key),
                self._auto_mesh_dimensions_for_key(key),
                self._auto_mesh_quality(),
            ).spacing_mm

        def _auto_mesh_quality(self) -> str:
            combo = getattr(self, "sticky_mesh_quality_combo", None)
            return combo.currentData() if combo is not None else AUTO_MESH_DEFAULT_QUALITY

        def _on_auto_mesh_quality_changed(self, _index: int) -> None:
            for key in self.input_meta:
                if key.endswith("_mesh") and self._is_auto_mesh_enabled(key):
                    self.page_builder._refresh_auto_mesh_value(key)
            self._sync_sticky_mesh_control()

        def _auto_mesh_dimensions_for_key(self, key: str) -> tuple[object, object, object]:
            return tuple(self._input_text(item) for item in self._auto_mesh_dimension_keys(key))

        def _auto_mesh_dependency_keys(self, key: str) -> tuple[str, ...]:
            mode = key[:-5]
            cell_keys = AUTO_MESH_CELL_INPUT_KEYS.get(mode, (f"{mode}_cell",))
            thickness_keys = AUTO_MESH_THICKNESS_INPUT_KEYS.get(mode, ())
            return (*self._auto_mesh_dimension_keys(key), *cell_keys, *thickness_keys)

        def _auto_mesh_preview_values(self, key: str) -> dict:
            mode = key[:-5]
            values = {"cell": self._auto_mesh_cell_preview(mode)}
            thickness = self._auto_mesh_feature_values(
                AUTO_MESH_THICKNESS_INPUT_KEYS.get(mode, ())
            )
            if thickness:
                values["field_thickness"] = min(thickness)
            return values

        def _auto_mesh_cell_preview(self, mode: str) -> float | None:
            keys = AUTO_MESH_CELL_INPUT_KEYS.get(mode, (f"{mode}_cell",))
            if mode == "Graded" and getattr(self, "graded_mode_value", "mm") != "mm":
                return None
            values = self._auto_mesh_feature_values(keys)
            return min(values) if values else (1.0 if mode == "Equation" else None)

        def _auto_mesh_feature_values(self, keys: tuple[str, ...]) -> list[float]:
            values = []
            for key in keys:
                try:
                    value = float(self._input_text(key))
                except (TypeError, ValueError):
                    continue
                if value > 0.0:
                    values.append(value)
            return values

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

        def _set_mesh_value_mm(self, key: str, spacing_mm: float) -> None:
            widget = self.inputs.get(key)
            if widget is None or not hasattr(widget, "setText"):
                return
            widget.setText(mesh_spacing_text(spacing_mm, self._mesh_unit_for_key(key)))
            if key == f"{getattr(self, 'current_mode', '')}_mesh":
                self._sync_sticky_mesh_control()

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
            combo = getattr(self, "sticky_mesh_quality_combo", None)
            if combo is not None:
                combo.setVisible(bool(visible))
                combo.setEnabled(bool(checked))

        def _style_sticky_mesh_auto_button(self, active: bool) -> None:
            button = getattr(self, "sticky_mesh_auto_btn", None)
            if button is None:
                return
            button.setText(STICKY_AUTO_MESH_BUTTON_TEXT)
            refresh_command_button(button)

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
                SANDWICH_ROUNDING_KEY: self.get_val(f"{mode}_{SANDWICH_ROUNDING_SUFFIX}") if f"{mode}_{SANDWICH_ROUNDING_SUFFIX}" in self.inputs else 0.0,
            }

        def _with_sandwich(self, mode: str, values: dict) -> dict:
            values.update(self._sandwich_values(mode))
            for axis in ("x", "y", "z"):
                key = f"sandwich_size_{axis}"
                if f"{mode}_{key}" in self.inputs:
                    values[key] = self.get_val(f"{mode}_{key}")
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
            return self._is_parameter_menu_active(controls.get("group"))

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
            density_input = self.inputs.get(input_key)
            source = self._density_thickness_generation_source(density_input)
            if source != THICKNESS_SOURCE:
                values[THICKNESS_CONTROL_MODE_KEY] = "density"
            else:
                values[THICKNESS_CONTROL_MODE_KEY] = THICKNESS_CONTROL_MODE
                values[FIELD_THICKNESS_KEY] = self.get_val(f"{mode}{DENSITY_THICKNESS_INPUT_SUFFIX}")
            return values

        @staticmethod
        def _density_thickness_generation_source(density_input) -> str:
            if density_input is None:
                return DENSITY_SOURCE
            source = density_input.property(DENSITY_THICKNESS_SOURCE_PROPERTY)
            return THICKNESS_SOURCE if source == THICKNESS_SOURCE else DENSITY_SOURCE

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
            return is_fusion_mode(mode)

        def switch_main_tab(self, main_tab_id: str) -> None:
            if main_tab_id not in self.sub_tabs_by_main:
                return
            if self.current_main_tab == "topology" and main_tab_id != "topology":
                self.topology_workspace.viewport.leave()
            available_modes = self.sub_tabs_by_main[main_tab_id]
            entering_tpms = main_tab_id == TPMS_MAIN_TAB_ID and self.current_main_tab != main_tab_id
            if entering_tpms:
                self._tpms_default_pending_modes = set(available_modes)
            self.current_main_tab = main_tab_id
            if self.current_mode not in available_modes:
                self.current_mode = available_modes[0]
            self.navigation_builder.refresh_sub_tabs()
            self.switch_sub_tab(self.current_mode)
            if not getattr(self, "_incremental_navigation_requested", False):
                self.page_builder.refresh_lattice_family_ui()
            self._sync_tpms_morphology_selector_visibility()

        def _set_tpms_morphology(self, morphology: str, phase: str) -> None:
            """Store and synchronize the TPMS morphology selection."""
            self.tpms_morphology = morphology
            self.tpms_solid_phase = phase
            for selector in self.tpms_morphology_selectors.values():
                selector.set_selection(morphology, phase)
            self.schedule_live_preview(self.current_mode)

        def _sync_tpms_morphology_selector_visibility(self) -> None:
            """Show morphology selectors only inside the TPMS main tab."""
            visible = self.current_main_tab == "tpms"
            for selector in self.tpms_morphology_selectors.values():
                selector.setVisible(visible)

        def switch_sub_tab(self, mode: str) -> None:
            if mode not in self.page_index_by_mode:
                return
            session = begin_ui_performance(UI_ACTION_SUB_TAB_SWITCH, mode)
            try:
                self._run_sub_tab_switch(mode)
                self._apply_pending_tpms_default(mode)
            except Exception as error:
                finish_ui_performance(session, error)
                raise
            finish_ui_performance(session)

        def _apply_pending_tpms_default(self, mode: str) -> None:
            """Apply Gyroid after a TPMS page has been created and restored."""
            pending = getattr(self, "_tpms_default_pending_modes", set())
            if (self.current_main_tab != TPMS_MAIN_TAB_ID or mode not in pending
                    or (getattr(self, "_navigation_page_building", False)
                        and mode not in getattr(self, "_created_mode_pages", set()))):
                return
            self.page_builder.reset_tpms_mode_selection(mode)
            pending.discard(mode)

        def _run_sub_tab_switch(self, mode: str) -> None:
            self._leave_current_mode(mode)
            record_ui_performance_step(UI_STEP_LEAVE_CURRENT_MODE)
            self.current_mode = mode
            self.live_preview_mode = mode
            record_ui_performance_step(UI_STEP_MODE_STATE_UPDATED)
            self.stacked_widget.setCurrentIndex(self.page_index_by_mode[mode])
            if getattr(self, "_incremental_navigation_requested", False):
                self._pending_navigation_mode = mode
                self._start_pending_navigation_page()
                return
            self._ensure_mode_page(mode)
            record_ui_performance_step(UI_STEP_ACTIVE_PAGE_SELECTED)
            self._sync_sub_tab_dependencies(mode)

        def _sync_sub_tab_dependencies(self, mode: str) -> None:
            self._sync_mode_controls(mode)
            record_ui_performance_step(UI_STEP_MODE_CONTROLS_SYNCHRONIZED)
            self._sync_mode_workspace(mode)
            record_ui_performance_step(UI_STEP_WORKSPACE_SYNCHRONIZED)
            self._sync_texture_workspace(mode)
            record_ui_performance_step(UI_STEP_TEXTURE_WORKSPACE_SYNCHRONIZED)
            self._finalize_mode_navigation(mode)
            record_ui_performance_step(UI_STEP_NAVIGATION_FINALIZED)

        def _leave_current_mode(self, mode: str) -> None:
            if self.current_mode == "Topology Optimization" and mode != self.current_mode:
                self.topology_workspace.viewport.leave()
            if self.current_mode == "Texture Studio" and mode != "Texture Studio":
                self._restore_texture_preview_mesh()
            from services.texture.surface_style_catalog import PATTERN_MODE
            if self.current_mode == PATTERN_MODE and mode != PATTERN_MODE:
                self._clear_brick_pattern_preview()
                self._restore_texture_preview_mesh()
            self._cleanup_multiple_viewport_selection_if_needed(mode)
            self._cleanup_texture_selection_if_needed(mode)
            if self.visual_preview_active:
                self._hide_visual_preview()
                if self.current_model is None:
                    self.preview_hint.show()

        def _cleanup_texture_selection_if_needed(self, mode: str) -> None:
            if getattr(self, "selection_controller", None) is not None:
                from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES
                if mode not in TEXTURE_WORKSPACE_MODES:
                    self.selection_controller.cleanup()
                    self.selection_controller = None

        def _sync_mode_controls(self, mode: str) -> None:
            self._sync_sticky_mesh_control()
            self._sync_empty_preview_hint(mode)
            if hasattr(self, "_sync_left_panel_stack_height"):
                self._sync_left_panel_stack_height()

        def _sync_mode_workspace(self, mode: str) -> None:
            self._sync_global_surface_interaction()
            if mode == MESH_MODE and getattr(getattr(self, "mesh_workbench", None), "result", None):
                self.apply_render_settings(reset_camera=True)
            elif getattr(self, "_mesh_workbench_preview_visible", False):
                self._mesh_workbench_preview_visible = False
                if self.current_mesh is None:
                    self._clear_render_scene()
                    self.preview_hint.show()
                    self._render_preview_without_camera_reset()
                elif mode != "Topology Optimization":
                    self.apply_render_settings(reset_camera=True)
            if mode == "Topology Optimization":
                self.topology_workspace.viewport.enter()
            if mode == "Region Studio":
                self.page_builder._region_studio_refresh_table()
            elif mode == "Contacts":
                self.page_builder._region_contacts_refresh()
            elif mode == MULTIPLE_MODE:
                self._ensure_multiple_viewport_selection_controller()

        def _sync_global_surface_interaction(self) -> None:
            controller = getattr(self, "surface_interaction_controller", None)
            enabled = getattr(self, "_surface_interaction_enabled", None)
            if controller is not None and callable(enabled):
                controller.set_enabled(enabled())

        def _sync_texture_workspace(self, mode: str) -> None:
            from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES
            if mode not in TEXTURE_WORKSPACE_MODES:
                return
            self._ensure_texture_selection_controller()
            self.page_builder.synchronize_texture_selection_controls()

        def _ensure_texture_selection_controller(self) -> None:
            if self.selection_controller is not None:
                return
            self.selection_controller = self.selection_controller_factory.create_texture(
                self.plotter,
                getattr(self, "preview_interactor", None),
                self.on_selection_changed,
                self.show_texture_selection_instruction,
            )
            if self.current_mesh is not None:
                self.selection_controller.set_mesh(self.current_mesh)
                self.selection_controller.set_pick_actor(self.current_mesh_actor)

        def _finalize_mode_navigation(self, mode: str) -> None:
            refresh_active_inspector_labels(self, mode)
            self.navigation_builder._apply_tab_styles()
            self._apply_mode_panel_width(mode)
            self._normalize_button_layout()
            self.status.setText(self.tr("ready"))
            if hasattr(self, "_schedule_left_panel_state_save"):
                self._schedule_left_panel_state_save()

        def _cleanup_multiple_viewport_selection_if_needed(self, mode: str) -> None:
            controller = getattr(self, "multiple_viewport_selection_controller", None)
            if controller is None or mode == MULTIPLE_MODE:
                return
            controller.cleanup()
            self.multiple_viewport_selection_controller = None

        def _ensure_multiple_viewport_selection_controller(self) -> None:
            if getattr(self, "multiple_viewport_selection_controller", None) is not None:
                return
            self.multiple_viewport_selection_controller = self.selection_controller_factory.create_multiple(
                self,
                getattr(self, "preview_interactor", None),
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
            text = MULTIPLE_EMPTY_PREVIEW_MESSAGE if mode == MULTIPLE_MODE else self._empty_preview_text(mode)
            self._stop_texture_selection_instruction()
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
            return getattr(self, "inspector_width", INSPECTOR_DEFAULT_WIDTH)

        def _sync_sticky_mesh_control(self) -> None:
            if hasattr(self, "sticky_actions_group"):
                from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES
                surface_workspace = self.current_mode in TEXTURE_WORKSPACE_MODES
                hidden = self.current_mode in NON_GENERATIVE_MODES and not surface_workspace
                shared_actions = not hidden or self.current_mode in {"FDM", "Topology Optimization"}
                self.sticky_actions_group.setMaximumHeight(0 if hidden or surface_workspace else 16777215)
                self.sticky_actions_group.setVisible(not hidden and not surface_workspace)
                self.production_model_btn.setEnabled(not surface_workspace)
                self.sticky_mesh_auto_btn.setVisible(not hidden)
                set_status_action_buttons_visible(self, shared_actions)
                self.generation_actions_group.setVisible(shared_actions)
                if not getattr(getattr(self, "workspace_commands", None), "busy", lambda: False)():
                    self.sticky_generate_btn.setEnabled(shared_actions)
                    topology_page = getattr(self, "topology_page", None)
                    if self.current_mode == "Topology Optimization" and topology_page is not None:
                        topology_page.sync_actions()
                self.sticky_preview_btn.setVisible(shared_actions and self.current_mode not in {"Topology Optimization", "FDM"})
                self.production_model_btn.setVisible(shared_actions and not surface_workspace and self.current_mode not in {"FDM", "Topology Optimization"})
                for button in (self.feature_workbench.history_button, self.feature_workbench.add_button,
                               self.surface_select_button, self.feature_workbench.remove_button):
                    button.setVisible(self.current_mode not in {"Topology Optimization", MESH_MODE})
                self.sticky_generate_btn.setText(("Uygula" if self.current_language == "TR" else "Apply") if surface_workspace else UI_LABELS[self.current_language]["generate"])
                self.sticky_preview_btn.setToolTip("Preview the active workspace" if surface_workspace else "Generate a parametric preview")
                from ui_components.texture_actions_dock import sync_workspace_preview_label
                sync_workspace_preview_label(self)
                if surface_workspace:
                    self.sticky_cad_mesh_btn.setVisible(False)
                fdm_actions = getattr(self, "fdm_actions_group", None)
                if fdm_actions is not None:
                    fdm_actions.setVisible(self.current_mode == "FDM")
                topology_actions = getattr(self, "topology_actions_group", None)
                if topology_actions is not None:
                    topology_actions.setVisible(self.current_mode == "Topology Optimization")
                mesh_actions = getattr(self, "mesh_workbench_actions", None)
                if mesh_actions is not None:
                    mesh_actions.setVisible(self.current_mode == MESH_MODE)
                if hasattr(self, "workspace_commands"):
                    self.workspace_commands.sync()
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
            return self._start_fdm_surface_task(target_model, profile)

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
            return self._start_gcode_import_task(filename, profile)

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
            return self._start_gcode_solidify_task(filename, profile)

        def _show_gcode_result_model(self, model, profile: dict, source_mode: str, status_text: str, metrics: dict) -> bool:
            self._set_fdm_apply_progress(70)
            self.current_model = model
            self.current_model_is_visual_preview = False
            self._store_fdm_layer_metrics(self.current_model, profile, metrics)
            self.printing_target_model = model
            self.printing_target_source_mode = source_mode
            self.printing_target_fdm_profile = profile
            self._refresh_fdm_target_summary()
            self._render_current_model("FDM", preview=False)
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
                return "No FDM extrusion paths were generated."
            count = int(layer_metrics.get("layer_count", 0) or 0)
            thickness = float(layer_metrics.get("layer_thickness", 0.0) or 0.0)
            settings = MainWindowModeStateMixin._fdm_profile_status(profile)
            paths = int(layer_metrics.get("path_count", 0))
            return f"FDM generated {paths} paths in {count} layers at {thickness:.3g} mm, {settings}."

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
            self.stop_active_operations()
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
            from ui_components.workbench_styles import command_button_style
            return command_button_style("neutral")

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
