from __future__ import annotations

from services.serial_settings_writer import settings_writer
from constants import STREAMED_GENERATION_STATE_KEY

from .command_bar_constants import INSPECTOR_DEFAULT_WIDTH, INSPECTOR_WIDTH_STATE_KEY
from .collapsible_group_box import CollapsibleGroupBox
from .conical_support_controls import SUPPORT_ENABLED_KEY

from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
)

from constants import TRUSS_LATTICE_LABEL
from services.app_data_paths import app_data_file
from ui_components.feature_workbench_constants import FEATURE_ROUTES_STATE_KEY
from ui_components.density_thickness_state_migration import migrate_density_thickness_inputs
from services.advanced_porous_spinodal_state_migration import migrate_spinodal_saved_inputs
from services.mesh_spacing import mesh_spacing_text, normalized_mesh_spacing
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYERS_MODE,
)
from services.multiple_design_constants import (
    MULTIPLE_DEFAULT_SPACING_MM,
    MULTIPLE_GRID_X_KEY,
    MULTIPLE_GRID_Y_KEY,
    MULTIPLE_GRID_Z_KEY,
    MULTIPLE_MODE,
    MULTIPLE_SELECTION_HIGHLIGHT_ENABLED_KEY,
    MULTIPLE_SHARED_GEOMETRY_KEY,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_VALUES_KEY,
    MULTIPLE_SELECTED_INDEX_KEY,
    MULTIPLE_SPACING_INPUT_KEY,
)
from ui_components import _NoScrollComboBox
from services.structure_item_catalog import canonical_structure_item
from ui_components.scalar_bar_state import (
    SCALAR_BAR_STATE_KEY,
    apply_scalar_bar_state,
    collect_scalar_bar_state,
)

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 9
VIEWPORT_PERSPECTIVE_STATE_KEY = "viewport_perspective"
LEFT_PANEL_MODE_OPTIONS_KEY = "mode_options"
LEFT_PANEL_MULTIPLE_STATE_KEY = "multiple_state"
LEFT_PANEL_SEQUENTIAL_STATES_KEY = "sequential_states"
LAST_GENERATED_PRODUCT_KEY = "last_generated_product"
LAST_GENERATED_MAIN_TAB_KEY = "main_tab_id"
LAST_GENERATED_MODE_KEY = "mode_id"
LEFT_PANEL_BOUND_WIDGETS_ATTR = "_left_panel_state_bound_widget_ids"
LEFT_PANEL_RESTORED_INPUTS_ATTR = "_left_panel_restored_inputs"
LEFT_PANEL_RESTORED_MODE_OPTIONS_ATTR = "_left_panel_restored_mode_options"
LEFT_PANEL_RESTORED_MULTIPLE_ATTR = "_left_panel_restored_multiple_state"
LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR = "_left_panel_restored_sequential_states"
LEFT_PANEL_RESTORING_ATTR = "_left_panel_restoring"
LEFT_PANEL_STATE_SAVE_DELAY_MS = 250
CORE_LAYER_VOLUME_STATE_KEYS = (
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
)
HYBRID_LOCAL_ONLY_INPUT_KEYS = frozenset({"Hybrid_type", "Hybrid_custom_eq"})
ASSEMBLY_SESSION_FEATURES = ("Hybrid", "Gradient")


def _set_combo_value(widget, text: str) -> None:
    index = widget.findData(text)
    if index < 0:
        index = widget.findText(text)
    if index < 0:
        legacy_text = canonical_structure_item(text)
        index = widget.findData(legacy_text)
    if index < 0:
        index = widget.findText(canonical_structure_item(text))
    if index >= 0:
        widget.setCurrentIndex(index)


def _should_skip_left_panel_input_key(key: str) -> bool:
    if key.startswith("Multiple_"):
        return True
    return key.startswith("Hybrid_") and key in HYBRID_LOCAL_ONLY_INPUT_KEYS


class LeftPanelStateMixin:
    """Owns left-panel persistence and pending per-mode state restoration."""

    def _serialize_widget_value(self, widget):
        if hasattr(widget, "currentText"):
            return widget.currentText()
        text_value = self._serialize_text_widget_value(widget)
        if text_value is not None:
            return text_value
        return self._serialize_scalar_widget_value(widget)

    @staticmethod
    def _serialize_text_widget_value(widget):
        if isinstance(widget, QLineEdit) and hasattr(widget, "value"):
            return widget.value()
        if isinstance(widget, QLineEdit):
            return widget.text()
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText()
        return None

    @staticmethod
    def _serialize_scalar_widget_value(widget):
        if isinstance(widget, (QDoubleSpinBox, QSpinBox, QSlider)):
            return widget.value()
        if isinstance(widget, (QCheckBox, CollapsibleGroupBox)):
            return widget.isChecked()
        if isinstance(widget, QPushButton) and widget.isCheckable():
            return widget.isChecked()
        return None

    def _apply_widget_value(self, widget, value) -> None:
        if value is None:
            return
        if self._apply_line_widget_value(widget, value):
            return
        if self._apply_numeric_widget_value(widget, value):
            return
        if self._apply_text_or_toggle_widget_value(widget, value):
            return
        self._apply_choice_widget_value(widget, value)

    @staticmethod
    def _apply_line_widget_value(widget, value) -> bool:
        if isinstance(widget, QLineEdit) and hasattr(widget, "setValue"):
            try:
                widget.setValue(float(value))
            except (TypeError, ValueError):
                return True
            return True
        if isinstance(widget, QLineEdit):
            widget.setText(str(value))
            return True
        return False

    @staticmethod
    def _apply_numeric_widget_value(widget, value) -> bool:
        if isinstance(widget, QDoubleSpinBox):
            try:
                widget.setValue(float(value))
            except (TypeError, ValueError):
                return True
            return True
        if isinstance(widget, (QSpinBox, QSlider)):
            try:
                widget.setValue(int(float(value)))
            except (TypeError, ValueError):
                return True
            return True
        return False

    @staticmethod
    def _apply_text_or_toggle_widget_value(widget, value) -> bool:
        if isinstance(widget, QPlainTextEdit):
            widget.setPlainText(str(value))
            return True
        if isinstance(widget, (QCheckBox, CollapsibleGroupBox)):
            widget.setChecked(bool(value))
            return True
        if isinstance(widget, QPushButton) and widget.isCheckable():
            widget.setChecked(bool(value))
            return True
        return False

    @staticmethod
    def _apply_choice_widget_value(widget, value) -> None:
        if isinstance(widget, (QComboBox, _NoScrollComboBox)):
            _set_combo_value(widget, str(value))
        elif hasattr(widget, "setCurrentText"):
            widget.setCurrentText(str(value))

    def _left_panel_state_path(self) -> Path:
        return app_data_file(LEFT_PANEL_STATE_FILE)

    def _collect_left_panel_state(self) -> dict:
        from services.generation_format import GENERATION_SETTINGS_KEY, GENERATION_FORMAT_KEY, normalized_generation_format
        from services.cad_surface_constants import CAD_SURFACE_TOLERANCE_KEY

        return {
            GENERATION_SETTINGS_KEY: {
                GENERATION_FORMAT_KEY: normalized_generation_format(getattr(self, GENERATION_FORMAT_KEY, None)),
                CAD_SURFACE_TOLERANCE_KEY: getattr(self, CAD_SURFACE_TOLERANCE_KEY, None),
            },
            STREAMED_GENERATION_STATE_KEY: bool(getattr(getattr(self, "chunked_generation", None), "button", None) and self.chunked_generation.button.isChecked()),
            VIEWPORT_PERSPECTIVE_STATE_KEY: getattr(self, "_viewport_perspective", False),
            "version": LEFT_PANEL_STATE_VERSION,
            "inputs": self._collect_left_panel_inputs(),
            FEATURE_ROUTES_STATE_KEY: self._collect_feature_workbench_routes(),
            INSPECTOR_WIDTH_STATE_KEY: getattr(self, "inspector_width", INSPECTOR_DEFAULT_WIDTH),
            LEFT_PANEL_MODE_OPTIONS_KEY: self._collect_left_panel_mode_options(),
            LEFT_PANEL_MULTIPLE_STATE_KEY: self._collect_left_panel_multiple_state(),
            LEFT_PANEL_SEQUENTIAL_STATES_KEY: self._collect_left_panel_sequential_states(),
            LAST_GENERATED_PRODUCT_KEY: self._last_generated_product_state(),
            SCALAR_BAR_STATE_KEY: collect_scalar_bar_state(self),
        }

    def _last_generated_product_state(self) -> dict[str, str]:
        """Return the most recently completed full-generation target."""
        state = getattr(self, "_last_generated_product", {})
        return dict(state) if isinstance(state, dict) else {}

    def record_last_generated_product(self, mode: str) -> None:
        """Remember a successfully generated product without recording previews."""
        self._last_generated_product = {
            LAST_GENERATED_MAIN_TAB_KEY: str(getattr(self, "current_main_tab", "")),
            LAST_GENERATED_MODE_KEY: str(mode),
        }
        self._schedule_left_panel_state_save()

    def _collect_left_panel_inputs(self) -> dict[str, object]:
        inputs: dict[str, object] = self._saved_left_panel_inputs()
        for key, widget in self.inputs.items():
            if _should_skip_left_panel_input_key(str(key)):
                continue
            value = (widget.currentIndex() + 1 if key == "morph_phase_target"
                     else self._serialize_widget_value(widget))
            if value is not None:
                inputs[key] = value
        return inputs

    def _collect_feature_workbench_routes(self) -> list[str]:
        workbench = getattr(self, "feature_workbench", None)
        return workbench.workspace_state() if workbench is not None else []

    def _saved_left_panel_inputs(self) -> dict[str, object]:
        saved = getattr(self, LEFT_PANEL_RESTORED_INPUTS_ATTR, {})
        return dict(saved) if isinstance(saved, dict) else {}

    def _collect_left_panel_multiple_state(self) -> dict[str, object]:
        self._store_left_panel_multiple_sample()
        samples = getattr(self, "multiple_samples", None)
        if not isinstance(samples, list):
            return {}
        return {
            MULTIPLE_SAMPLE_VALUES_KEY: [dict(sample) for sample in samples if isinstance(sample, dict)],
            MULTIPLE_GRID_X_KEY: int(getattr(self, "multiple_grid_x", 1)),
            MULTIPLE_GRID_Y_KEY: int(getattr(self, "multiple_grid_y", 1)),
            MULTIPLE_GRID_Z_KEY: int(getattr(self, "multiple_grid_z", 1)),
            MULTIPLE_SELECTED_INDEX_KEY: int(getattr(self, "multiple_selected_index", 0)),
            MULTIPLE_SHARED_GEOMETRY_KEY: bool(getattr(self, "multiple_shared_geometry_enabled", False)),
            MULTIPLE_SELECTION_HIGHLIGHT_ENABLED_KEY: bool(getattr(self, "multiple_selection_highlight_enabled", True)),
            MULTIPLE_SAMPLE_SPACING_KEY: self._left_panel_multiple_spacing_value(),
        }

    def _left_panel_multiple_spacing_value(self) -> float:
        if MULTIPLE_SPACING_INPUT_KEY not in getattr(self, "inputs", {}):
            return self._left_panel_current_multiple_spacing()
        try:
            return float(self.get_val(MULTIPLE_SPACING_INPUT_KEY))
        except (TypeError, ValueError):
            return self._left_panel_current_multiple_spacing()

    def _left_panel_current_multiple_spacing(self) -> float:
        try:
            return float(getattr(self, "multiple_sample_spacing", MULTIPLE_DEFAULT_SPACING_MM))
        except (TypeError, ValueError):
            return float(MULTIPLE_DEFAULT_SPACING_MM)

    def _store_left_panel_multiple_sample(self) -> None:
        if getattr(self, "current_mode", "") != MULTIPLE_MODE:
            return
        store = getattr(getattr(self, "page_builder", None), "store_selected_multiple_sample", None)
        if store is not None:
            store()

    def _collect_left_panel_mode_options(self) -> dict[str, object]:
        return {
            "coordinate_systems": {
                str(mode): str(system)
                for mode, system in getattr(self, "coordinate_systems", {}).items()
            },
            "gradient_coord_system": str(getattr(self, "_gradient_coord_system", "cartesian")),
            "gradient_mode": str(getattr(self, "_gradient_mode", "density")),
            "graded_mode": str(getattr(self, "graded_mode_value", "mm")),
            "mesh_units": self._collect_mesh_unit_state(),
        }

    def _collect_mesh_unit_state(self) -> dict[str, str]:
        units: dict[str, str] = {}
        for key, meta in self.input_meta.items():
            unit_widget = meta.get("unit") if isinstance(meta, dict) else None
            if self._is_mesh_input_key(str(key)) and unit_widget is not None and hasattr(unit_widget, "currentText"):
                units[str(key)] = str(unit_widget.currentText())
        return units

    def _collect_left_panel_sequential_states(self) -> dict[str, dict]:
        states = self._saved_left_panel_sequential_states()
        for mode in getattr(self, "all_modes", []):
            if self._should_collect_left_panel_sequential_mode(mode):
                states[str(mode)] = self._collect_left_panel_sequential_mode_state(mode)
        return states

    def _saved_left_panel_sequential_states(self) -> dict[str, dict]:
        saved = getattr(self, LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR, {})
        if not isinstance(saved, dict):
            return {}
        return {str(mode): dict(state) for mode, state in saved.items() if isinstance(state, dict)}

    def _should_collect_left_panel_sequential_mode(self, mode: str) -> bool:
        if not self._is_left_panel_sequential_mode(mode):
            return False
        return self._is_left_panel_mode_created(mode) and hasattr(self, "page_builder")

    def _collect_left_panel_sequential_mode_state(self, mode: str) -> dict:
        structures, merges = self.page_builder._capture_sequential_state(mode)
        return {
            "region_count": len(structures),
            "regions": structures,
            "merge_regions": merges,
        }

    def _is_left_panel_sequential_mode(self, mode: str) -> bool:
        return mode in {"Hybrid", "Advanced", "Architecture Regions"} or mode == CORE_LAYERS_MODE or self._is_fusion_mode(mode)

    def _is_left_panel_mode_created(self, mode: str) -> bool:
        created = getattr(self, "_created_mode_pages", None)
        return created is None or mode in created

    def _restore_input_panel_widths(self, state: dict) -> None:
        width = state.get(INSPECTOR_WIDTH_STATE_KEY, INSPECTOR_DEFAULT_WIDTH)
        if not isinstance(width, (int, float)) or isinstance(width, bool):
            width = INSPECTOR_DEFAULT_WIDTH
        self.inspector_width = self._clamp_input_panel_width(width)

    def _apply_left_panel_state(self, state: dict) -> None:
        self._remember_left_panel_state(state)
        was_restoring = bool(getattr(self, LEFT_PANEL_RESTORING_ATTR, False))
        setattr(self, LEFT_PANEL_RESTORING_ATTR, True)
        try:
            self._apply_left_panel_state_values(state)
        finally:
            setattr(self, LEFT_PANEL_RESTORING_ATTR, was_restoring)

    def _remember_left_panel_state(self, state: dict) -> None:
        inputs = state.get("inputs", {})
        version = int(state.get("version", 1) or 1)
        mode_options = state.get(LEFT_PANEL_MODE_OPTIONS_KEY, {})
        multiple = state.get(LEFT_PANEL_MULTIPLE_STATE_KEY, {})
        sequential = state.get(LEFT_PANEL_SEQUENTIAL_STATES_KEY, {})
        self._left_panel_restored_version = version
        spinodal_inputs = migrate_spinodal_saved_inputs(inputs, version) if isinstance(inputs, dict) else {}
        restored_inputs = migrate_density_thickness_inputs(spinodal_inputs)
        setattr(self, LEFT_PANEL_RESTORED_INPUTS_ATTR, restored_inputs)
        setattr(self, LEFT_PANEL_RESTORED_MODE_OPTIONS_ATTR, dict(mode_options) if isinstance(mode_options, dict) else {})
        setattr(self, LEFT_PANEL_RESTORED_MULTIPLE_ATTR, dict(multiple) if isinstance(multiple, dict) else {})
        setattr(self, LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR, dict(sequential) if isinstance(sequential, dict) else {})
        last_generated = state.get(LAST_GENERATED_PRODUCT_KEY, {})
        self._last_generated_product = dict(last_generated) if isinstance(last_generated, dict) else {}

    def _apply_left_panel_state_values(self, state: dict) -> None:
        from ui_components.production_model_button import restore_generation_settings

        restore_generation_settings(self, state)
        perspective_button = getattr(self, "perspective_button", None)
        if perspective_button is not None:
            perspective_button.setChecked(state.get(VIEWPORT_PERSPECTIVE_STATE_KEY) is True)
        controller = getattr(self, "chunked_generation", None)
        if controller is not None:
            controller.button.setChecked(bool(state.get(STREAMED_GENERATION_STATE_KEY, False)))
        version = int(state.get("version", 1) or 1)
        self._apply_left_panel_mode_options()
        self._apply_left_panel_saved_values(state, version)
        self._refresh_left_panel_radius_modes()

    def _apply_left_panel_saved_values(self, state: dict, version: int) -> None:
        inputs = getattr(self, LEFT_PANEL_RESTORED_INPUTS_ATTR, {})
        self._apply_left_panel_input_values(inputs, version)
        self._restore_feature_workbench_routes(state)
        self._restore_input_panel_widths(state)
        apply_scalar_bar_state(self, state.get(SCALAR_BAR_STATE_KEY))

    def _restore_feature_workbench_routes(self, state: dict) -> None:
        workbench = getattr(self, "feature_workbench", None)
        if workbench is not None:
            workbench.restore_route_keys(state.get(FEATURE_ROUTES_STATE_KEY))

    def _refresh_left_panel_radius_modes(self) -> None:
        for mode in self.all_modes:
            if f"{mode}_bound" in self.inputs:
                self.update_radius_state(mode)

    def _apply_left_panel_input_values(
        self,
        input_values: dict,
        version: int,
        allowed_keys: set[str] | None = None,
    ) -> None:
        if not isinstance(input_values, dict):
            return
        self._apply_regular_input_values(input_values, version, allowed_keys)

    def _apply_regular_input_values(
        self,
        input_values: dict,
        version: int,
        allowed_keys: set[str] | None,
    ) -> None:
        # Restore dynamic Morph selectors after the structures that name their choices.
        priority = {"morph_material_1": 1, "morph_material_2": 1,
                    "morph_phase_target": 2, "morph_mesh_auto": 2, "morph_extent": 3,
                    "morph_start": 4, "morph_end": 4}
        for key, value in sorted(input_values.items(), key=lambda item: priority.get(item[0], 0)):
            if allowed_keys is not None and key not in allowed_keys:
                continue
            if _should_skip_left_panel_input_key(str(key)):
                continue
            if any(str(key).startswith(f"{mode}_coating_") for mode in ("Pattern", "Texture Studio")):
                continue
            self._apply_regular_input_value(str(key), value, version)
        from ui_components.texture_coating_controls import restore_coating_inputs
        restore_coating_inputs(self, input_values, allowed_keys)
        from ui_components.sandwich_dimension_controls import restore_sandwich_dimensions
        restore_sandwich_dimensions(self, input_values, allowed_keys)

    def _apply_regular_input_value(self, key: str, value: object, version: int) -> None:
        widget = self.inputs.get(key)
        if widget is None:
            return
        if key == "morph_phase_target" and isinstance(value, int) and value in (1, 2):
            widget.setCurrentIndex(value - 1)
            return
        migrated = self._migrated_left_panel_input_value(key, value, version)
        if self._is_mesh_input_key(key):
            migrated = mesh_spacing_text(migrated, self._mesh_unit_for_project_key(key))
        self._apply_widget_value(widget, migrated)

    def _mesh_unit_for_project_key(self, key: str) -> str:
        unit_widget = self.input_meta.get(key, {}).get("unit")
        if unit_widget is not None and hasattr(unit_widget, "currentText"):
            return str(unit_widget.currentText())
        return "mm"

    def _migrated_left_panel_input_value(self, key: str, value: object, version: int) -> object:
        if version == 2 and self._is_mesh_input_key(key):
            return self._migrate_mesh_percent_value(value, self._mesh_percent_to_points_v2)
        if version == 3 and self._is_mesh_input_key(key):
            return self._migrate_mesh_percent_value(value, self.mesh_percent_to_points)
        if self._is_mesh_input_key(key):
            return normalized_mesh_spacing(value)
        return value

    def _migrate_mesh_percent_value(self, value: object, converter) -> object:
        try:
            return converter(float(value))
        except (TypeError, ValueError):
            return value

    def _apply_left_panel_mode_options(self, mode: str | None = None) -> None:
        options = getattr(self, LEFT_PANEL_RESTORED_MODE_OPTIONS_ATTR, {})
        if not isinstance(options, dict):
            return
        self._apply_left_panel_coordinate_options(options, mode)
        self._apply_left_panel_gradient_mode(options, mode)
        self._apply_left_panel_graded_mode(options, mode)

    def _apply_left_panel_coordinate_options(self, options: dict, mode: str | None) -> None:
        systems = options.get("coordinate_systems", {})
        if isinstance(systems, dict):
            self.coordinate_systems = {
                str(key): str(value)
                for key, value in systems.items()
                if value in {"cartesian", "cylindrical", "spherical"}
            }
        gradient_system = str(options.get("gradient_coord_system", getattr(self, "_gradient_coord_system", "cartesian")))
        self._gradient_coord_system = gradient_system if gradient_system in {"cartesian", "cylindrical", "spherical"} else "cartesian"
        if mode == "Gradient" and hasattr(getattr(self, "page_builder", None), "_set_gradient_coordinate_system"):
            self.page_builder._set_gradient_coordinate_system(self._gradient_coord_system)
        self._apply_mesh_unit_state(options.get("mesh_units", {}), mode)

    def _apply_mesh_unit_state(self, units: object, mode: str | None = None) -> None:
        if not isinstance(units, dict):
            return
        for key, unit in units.items():
            if mode is not None and not str(key).startswith(f"{mode}_"):
                continue
            unit_widget = self.input_meta.get(str(key), {}).get("unit")
            if unit_widget is not None and hasattr(unit_widget, "setCurrentText"):
                unit_widget.setCurrentText(str(unit))

    def _apply_left_panel_gradient_mode(self, options: dict, mode: str | None) -> None:
        gradient_mode = str(options.get("gradient_mode", getattr(self, "_gradient_mode", "density")))
        if gradient_mode not in {"density", "cell_pitch"}:
            gradient_mode = "density"
        self._gradient_mode = gradient_mode
        if mode in {None, "Gradient"} and hasattr(self, "_set_gradient_mode"):
            self._set_gradient_mode(gradient_mode)

    def _apply_left_panel_graded_mode(self, options: dict, mode: str | None) -> None:
        graded_mode = str(options.get("graded_mode", getattr(self, "graded_mode_value", "mm")))
        self.graded_mode_value = "count" if graded_mode == "count" else "mm"
        if mode not in {None, "Graded"}:
            return
        page_builder = getattr(self, "page_builder", None)
        if hasattr(page_builder, "_on_graded_mode_changed"):
            page_builder._on_graded_mode_changed(self.graded_mode_value)
        if hasattr(page_builder, "_refresh_graded_mode_buttons"):
            self._sync_left_panel_graded_buttons()

    def _sync_left_panel_graded_buttons(self) -> None:
        buttons = getattr(self, "graded_mode_buttons", {})
        for key, button in buttons.items():
            button.blockSignals(True)
            button.setChecked(key == getattr(self, "graded_mode_value", "mm"))
            button.blockSignals(False)
        self.page_builder._refresh_graded_mode_buttons()

    def _apply_pending_left_panel_state_for_mode(self, mode: str, input_keys: set[str] | None) -> None:
        version = int(getattr(self, "_left_panel_restored_version", LEFT_PANEL_STATE_VERSION) or LEFT_PANEL_STATE_VERSION)
        input_values = getattr(self, LEFT_PANEL_RESTORED_INPUTS_ATTR, {})
        was_restoring = bool(getattr(self, LEFT_PANEL_RESTORING_ATTR, False))
        setattr(self, LEFT_PANEL_RESTORING_ATTR, True)
        try:
            self._apply_left_panel_mode_options(mode)
            self._apply_pending_left_panel_multiple_state(mode)
            self._apply_left_panel_input_values(input_values, version, input_keys)
            self._apply_pending_left_panel_sequential_state(mode, reuse_cards=True)
        finally:
            setattr(self, LEFT_PANEL_RESTORING_ATTR, was_restoring)

    def _apply_pending_left_panel_multiple_state(self, mode: str) -> None:
        if mode != MULTIPLE_MODE:
            return
        state = getattr(self, LEFT_PANEL_RESTORED_MULTIPLE_ATTR, {})
        if isinstance(state, dict):
            self._apply_left_panel_multiple_state(state)

    def _apply_left_panel_multiple_state(self, state: dict) -> None:
        samples = state.get(MULTIPLE_SAMPLE_VALUES_KEY, [])
        if isinstance(samples, list) and samples:
            self.multiple_samples = [dict(sample) for sample in samples if isinstance(sample, dict)]
        self.multiple_grid_x = self._left_panel_multiple_int(state, MULTIPLE_GRID_X_KEY, "multiple_grid_x")
        self.multiple_grid_y = self._left_panel_multiple_int(state, MULTIPLE_GRID_Y_KEY, "multiple_grid_y")
        self.multiple_grid_z = self._left_panel_multiple_int(state, MULTIPLE_GRID_Z_KEY, "multiple_grid_z")
        self.multiple_selected_index = self._left_panel_multiple_selected_index(state)
        self.multiple_shared_geometry_enabled = bool(state.get(MULTIPLE_SHARED_GEOMETRY_KEY, False))
        self.multiple_selection_highlight_enabled = bool(state.get(MULTIPLE_SELECTION_HIGHLIGHT_ENABLED_KEY, True))
        self.multiple_sample_spacing = self._left_panel_multiple_spacing(state)
        self._sync_left_panel_multiple_widgets()

    def _left_panel_multiple_spacing(self, state: dict) -> float:
        try:
            return float(state.get(MULTIPLE_SAMPLE_SPACING_KEY, getattr(self, "multiple_sample_spacing", MULTIPLE_DEFAULT_SPACING_MM)))
        except (TypeError, ValueError):
            return float(MULTIPLE_DEFAULT_SPACING_MM)

    def _left_panel_multiple_int(self, state: dict, key: str, attr: str) -> int:
        try:
            return max(1, int(state.get(key, getattr(self, attr, 1))))
        except (TypeError, ValueError):
            return max(1, int(getattr(self, attr, 1)))

    def _left_panel_multiple_selected_index(self, state: dict) -> int:
        count = max(len(getattr(self, "multiple_samples", []) or []), 1)
        try:
            return max(0, min(int(state.get(MULTIPLE_SELECTED_INDEX_KEY, 0)), count - 1))
        except (TypeError, ValueError):
            return 0

    def _sync_left_panel_multiple_widgets(self) -> None:
        builder = getattr(self, "page_builder", None)
        if hasattr(builder, "_load_multiple_sample"):
            builder._load_multiple_sample(getattr(self, "multiple_selected_index", 0))
        for attr, value in (
            ("multiple_grid_x_spin", self.multiple_grid_x),
            ("multiple_grid_y_spin", self.multiple_grid_y),
            ("multiple_grid_z_spin", self.multiple_grid_z),
        ):
            spin = getattr(self, attr, None)
            if spin is not None and hasattr(spin, "setValue"):
                spin.setValue(value)
        check = getattr(self, "multiple_shared_geometry_check", None)
        if check is not None and hasattr(check, "setChecked"):
            check.setChecked(bool(getattr(self, "multiple_shared_geometry_enabled", False)))
        highlight = getattr(self, "multiple_selection_highlight_check", None)
        if highlight is not None and hasattr(highlight, "setChecked"):
            highlight.setChecked(bool(getattr(self, "multiple_selection_highlight_enabled", True)))
        spacing = self.inputs.get(MULTIPLE_SPACING_INPUT_KEY)
        if spacing is not None and hasattr(spacing, "setText"):
            spacing.setText(str(getattr(self, "multiple_sample_spacing", MULTIPLE_DEFAULT_SPACING_MM)))

    def _pending_left_panel_sequential_state(self, mode: str) -> dict | None:
        # Embedded Multiple editors have their own controls and saved samples.
        states = vars(self).get(LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR, {})
        mode_state = states.get(mode) if isinstance(states, dict) else None
        if not isinstance(mode_state, dict) or not self._is_left_panel_sequential_mode(mode):
            return None
        return mode_state

    def _left_panel_sequential_region_count(self, mode: str, default: int) -> int:
        mode_state = self._pending_left_panel_sequential_state(mode)
        if mode_state is None:
            return default
        regions = mode_state.get("regions", [])
        minimum = 1 if mode == "Advanced" else 2
        return max(minimum, int(mode_state.get("region_count", len(regions) or 3)))

    def _apply_pending_left_panel_sequential_state(self, mode: str, *, reuse_cards: bool = False) -> None:
        mode_state = self._pending_left_panel_sequential_state(mode)
        if mode_state is None:
            return
        region_count = self._left_panel_sequential_region_count(mode, 3)
        state = self.sequential_pages[mode]
        with self.page_builder._defer_sequential_refresh(mode):
            if not reuse_cards or len(state.structures) != region_count:
                self.page_builder._rebuild_sequential_regions(mode, region_count)
            if state.count_input is not None:
                state.count_input.setText(str(region_count))
            self._apply_left_panel_sequential_widgets(mode, mode_state)

    def _apply_left_panel_sequential_widgets(self, mode: str, mode_state: dict) -> None:
        state = self.sequential_pages[mode]
        structures = state.structures
        merges = state.merges
        for index, region_state in enumerate(mode_state.get("regions", [])):
            if index < len(structures):
                self._apply_left_panel_structure_state(structures[index], region_state, index)
        for index, merge_state in enumerate(mode_state.get("merge_regions", [])):
            if index < len(merges):
                self._apply_left_panel_merge_state(merges[index], merge_state)

    def _apply_left_panel_structure_state(self, region: dict, state: dict, index: int) -> None:
        region["name"].setText(str(state.get("name", f"Structure {index + 1}")))
        self._apply_widget_value(region["family"], self._left_panel_family_display(state.get("family")))
        self._apply_widget_value(region["tpms"], state.get("tpms"))
        region["eq"].setPlainText(str(state.get("custom_equation", "")))
        region["density"].setText(str(state.get("density", "30")))
        self._apply_structure_parameter_state(region, state)
        self._apply_left_panel_core_volume_state(region, state)
        self._apply_left_panel_structure_color(region, state)

    def _apply_left_panel_core_volume_state(self, region: dict, state: dict) -> None:
        for key in CORE_LAYER_VOLUME_STATE_KEYS:
            if key in state:
                self._apply_widget_value(region.get(key), state.get(key))

    def _left_panel_family_display(self, value: object) -> str:
        family = str(value or "").strip().lower()
        labels = {"tpms": "TPMS", "lattice": TRUSS_LATTICE_LABEL, "porous": "Porous"}
        return labels.get(family, str(value or "TPMS"))

    def _apply_left_panel_structure_color(self, region: dict, state: dict) -> None:
        color = state.get("color")
        chip = region.get("color_chip")
        styler = region.get("color_chip_style")
        if not isinstance(color, str) or chip is None or styler is None:
            return
        chip.setProperty("structure_color", color)
        chip.setStyleSheet(styler(color))

    def _apply_left_panel_merge_state(self, region: dict, state: dict) -> None:
        self._apply_widget_value(region["method"], state.get("method_display", state.get("method")))
        self._apply_widget_value(region.get("boundary_position"), state.get("boundary_position"))
        self._apply_widget_value(region.get("interphase_enabled"), state.get("interphase_enabled"))
        self._apply_widget_value(region.get("interphase_thickness"), state.get("interphase_thickness"))
        self._apply_widget_value(region.get("interphase_family"), state.get("interphase_family"))
        self._apply_widget_value(region.get("interphase_structure"), state.get("interphase_structure"))
        self._apply_widget_value(region.get("interphase_cell"), state.get("interphase_cell"))
        self._apply_widget_value(region.get("interphase_density"), state.get("interphase_density"))
        for key, value in state.get("parameters", {}).items():
            self._apply_widget_value(region.get("param_widgets", {}).get(key), value)

    def _bind_left_panel_state_save_for_inputs(self, input_keys: set[str] | None = None) -> None:
        keys = input_keys if input_keys is not None else set(self.inputs)
        for key in keys:
            self._bind_left_panel_state_save_widget(self.inputs.get(key))

    def _bind_left_panel_state_save_for_mode(self, mode: str, input_keys: set[str] | None = None) -> None:
        self._bind_left_panel_state_save_for_inputs(input_keys)
        for widget in self._left_panel_sequential_widgets(mode):
            self._bind_left_panel_state_save_widget(widget)

    def _left_panel_sequential_widgets(self, mode: str) -> list:
        if not self._is_left_panel_sequential_mode(mode):
            return []
        state = self.sequential_pages[mode]
        widgets = [state.count_input]
        for region in state.structures:
            widgets.extend(self._left_panel_structure_widgets(region))
        for merge in state.merges:
            widgets.extend(self._left_panel_merge_widgets(merge))
        return [widget for widget in widgets if widget is not None]

    @staticmethod
    def _left_panel_structure_widgets(region: dict) -> list:
        keys = (
            "name", "family", "tpms", "cell", "density_mode", "density", "custom", "eq",
            *CORE_LAYER_VOLUME_STATE_KEYS,
        )
        return [region.get(key) for key in keys]

    @staticmethod
    def _left_panel_merge_widgets(merge: dict) -> list:
        widgets = [
            merge.get(key)
            for key in (
                "method", "boundary_position", "interphase_enabled",
                "interphase_thickness", "interphase_family", "interphase_structure",
                "interphase_cell", "interphase_density",
            )
        ]
        widgets.extend(merge.get("param_widgets", {}).values())
        return widgets

    def _bind_left_panel_state_save_widget(self, widget) -> None:
        if widget is None:
            return
        bound = getattr(self, LEFT_PANEL_BOUND_WIDGETS_ATTR, set())
        if id(widget) in bound:
            return
        self._connect_left_panel_state_save_widget(widget)
        bound.add(id(widget))
        setattr(self, LEFT_PANEL_BOUND_WIDGETS_ATTR, bound)

    def _connect_left_panel_state_save_widget(self, widget) -> None:
        if self._connect_left_panel_text_save_widget(widget):
            return
        if self._connect_left_panel_toggle_save_widget(widget):
            return
        if self._connect_left_panel_numeric_save_widget(widget):
            return
        self._connect_left_panel_combo_save_widget(widget)

    def _connect_left_panel_text_save_widget(self, widget) -> bool:
        if isinstance(widget, QLineEdit):
            widget.textChanged.connect(lambda _text: self._schedule_left_panel_state_save())
            return True
        if isinstance(widget, QPlainTextEdit):
            widget.textChanged.connect(self._schedule_left_panel_state_save)
            return True
        return False

    def _connect_left_panel_toggle_save_widget(self, widget) -> bool:
        if isinstance(widget, (QCheckBox, CollapsibleGroupBox)):
            widget.toggled.connect(lambda _checked: self._schedule_left_panel_state_save())
            return True
        if isinstance(widget, QPushButton) and widget.isCheckable():
            widget.toggled.connect(lambda _checked: self._schedule_left_panel_state_save())
            return True
        return False

    def _connect_left_panel_numeric_save_widget(self, widget) -> bool:
        if isinstance(widget, QSlider):
            widget.valueChanged.connect(lambda _value: self._schedule_left_panel_state_save())
            return True
        if isinstance(widget, (QDoubleSpinBox, QSpinBox)):
            widget.valueChanged.connect(lambda _value: self._schedule_left_panel_state_save())
            return True
        return False

    def _connect_left_panel_combo_save_widget(self, widget) -> None:
        if hasattr(widget, "currentTextChanged"):
            widget.currentTextChanged.connect(lambda _text: self._schedule_left_panel_state_save())

    def _schedule_left_panel_state_save(self) -> None:
        if bool(getattr(self, LEFT_PANEL_RESTORING_ATTR, False)):
            return
        timer = getattr(self, "_left_panel_state_save_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._save_left_panel_state)
            self._left_panel_state_save_timer = timer
        timer.start(LEFT_PANEL_STATE_SAVE_DELAY_MS)

    def _restore_left_panel_state(self) -> None:
        state = self._load_left_panel_state()
        if state is None:
            return
        # Startup preferences retain parameters; features require an explicit addition.
        inputs = dict(state.get("inputs", {}))
        inputs[SUPPORT_ENABLED_KEY] = False
        for feature in ASSEMBLY_SESSION_FEATURES:
            inputs[f"Advanced_{feature.lower()}_enabled"] = False
        inputs["Advanced_feature_order"] = ",".join(
            name for name in str(inputs.get("Advanced_feature_order", "")).split(",")
            if name and name not in ASSEMBLY_SESSION_FEATURES
        )
        state = {**state, "inputs": inputs}
        self._apply_left_panel_state(state)

    def _load_left_panel_state(self) -> dict | None:
        pending = settings_writer.pending_snapshot(str(self._left_panel_state_path()))
        if pending is not None:
            return pending
        result = self.left_panel_state_repository.load(self._left_panel_state_path())
        if result.is_success:
            return result.value
        self._last_left_panel_state_error = result.error
        return None

    def _save_left_panel_state(self) -> None:
        path = self._left_panel_state_path()
        repository = self.left_panel_state_repository
        settings_writer.submit(
            str(path), self._collect_left_panel_state(),
            lambda state: repository.save(path, state),
        )
        if str(path) in settings_writer.errors:
            self._last_left_panel_state_error = settings_writer.errors[str(path)]
