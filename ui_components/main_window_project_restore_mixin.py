"""Project-state restoration for the main application window."""

from __future__ import annotations

import numpy as np
from modules.printing.catalog import FDM_MAIN_TAB, TAB_BY_MODE as PRINTING_TAB_BY_MODE
from services.workspace_objects import OBJECTS_STATE_KEY
from PySide6.QtGui import QColor

from constants import DEFAULT_SECTION_CAP_ENABLED, SECTION_CAP_COLOR, SECTION_POSITION_MAX, SECTION_POSITION_MIN
from mode_catalog import FUSION_METHOD_DEFAULTS
from services.gradient_coordinate_system_constants import (
    GRADIENT_COORDINATE_SYSTEM_KEY,
    GRADIENT_COORDINATE_SYSTEMS,
    GRADIENT_DEFAULT_COORDINATE_SYSTEM,
)
from services.mesh_spacing import mesh_spacing_text, normalized_mesh_spacing
from services.model_service_constants import (
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYERS_MODE,
)
from ui_components.core_layer_volume_controls import core_volume_widget_keys
from ui_components.density_thickness_state_migration import migrate_density_thickness_inputs
from ui_components.fusion_structure_size_controls import fusion_structure_size_widget_keys
from ui_components.render_style_constants import (
    MATERIAL_OPACITY_DEFAULT,
    MATERIAL_OPACITY_MAX,
    MATERIAL_OPACITY_MIN,
    SURFACE_MESH_EDGE_COLOR,
)


class MainWindowProjectRestoreMixin:
    """Restore serialized project state without owning geometry operations."""

    def apply_project_state(self, state: dict) -> list[str]:
        """Apply a serialized project and return non-fatal restore warnings."""
        warnings: list[str] = []
        self._advance_workspace_project_revision()
        if OBJECTS_STATE_KEY in state:
            result = self.workspace_objects.merge_legacy(state[OBJECTS_STATE_KEY])
            if not result.is_success:
                warnings.append(result.error)
            self._refresh_workspace_object_list()
        self._reset_texture_history()
        version = int(state.get("version", 1) or 1)
        if state.get("weave") or getattr(self, "weave_editor", None):
            self._ensure_mode_page("Weave")
            self.weave_editor.restore(state.get("weave"), warnings)
        self._restore_project_values(state, version, warnings)
        self.apply_language()
        return warnings

    def apply_project_state_steps(self, state, library_result):
        """Restore controls between event turns after importing legacy objects."""
        warnings = []
        self._advance_workspace_project_revision()
        if not library_result.is_success:
            warnings.append(library_result.error)
        if OBJECTS_STATE_KEY in state:
            self._refresh_workspace_object_list()
        self._reset_texture_history()
        version = int(state.get("version", 1) or 1)
        yield
        language = state.get("language", "EN")
        if language in {"EN", "TR"}:
            self.current_language = language
            yield from self.apply_language_steps()
        hybrid = {
            "regions": state.get("hybrid_regions", []),
            "merge_regions": state.get("hybrid_merge_regions", []),
            "region_count": state.get("hybrid_region_count", len(state.get("hybrid_regions", [])) or 3),
        }
        yield from self._restore_sequential_steps("Hybrid", hybrid, "S")
        yield from self._ensure_mode_page_steps("Gradient")
        gradient = state.get("gradient_mode", "density")
        self._set_gradient_mode(gradient if gradient in {"density", "cell_pitch"} else "density")
        yield
        for tree in getattr(self, "family_trees", {}).values():
            for mode in (state.get(tree.state_key) or {}).get("features", {}):
                if mode in tree.modes:
                    yield from self._ensure_mode_page_steps(mode)
        yield from self._restore_project_inputs_steps(state, version)
        self._restore_coordinate_systems(state)
        self._restore_imported_geometry(state, warnings)
        yield
        fusion = state.get("fusion_sequential_states", {})
        for mode in self.all_modes:
            if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                yield from self._restore_sequential_steps(mode, fusion.get(mode, {}), "Structure ")
        if state.get("weave") or getattr(self, "weave_editor", None):
            yield from self._ensure_mode_page_steps("Weave")
            self.weave_editor.restore(state.get("weave"), warnings)
        for tree in getattr(self, "family_trees", {}).values():
            tree.restore(state)
        yield from self._restore_project_navigation_steps(state)
        yield
        self._restore_project_appearance(state, version)
        yield
        self._restore_boundary_controls()
        yield from self.apply_language_steps()
        return warnings

    def _advance_workspace_project_revision(self):
        self._workspace_project_revision = getattr(self, "_workspace_project_revision", 0) + 1
        slicer = getattr(self, "orca_slicer_controls", None)
        if slicer is not None:
            slicer.sync_layer_preview()

    def _restore_sequential_steps(self, mode, state, prefix):
        from ui_components.fusion_pages import rebuild_sequential_regions_steps

        yield from self._ensure_mode_page_steps(mode)
        regions = state.get("regions", [])
        merges = state.get("merge_regions", [])
        count = max(2, state.get("region_count", len(regions) or 3))
        attributes = self.sequential_pages[mode]
        if len(attributes.structures) != count:
            yield from rebuild_sequential_regions_steps(self.page_builder, mode, count)
        if attributes.count_input is not None:
            attributes.count_input.setText(str(count))
        for index, (widget, values) in enumerate(zip(attributes.structures, regions)):
            self._restore_structure_state(widget, values, f"{prefix}{index + 1}")
            yield
        for widget, values in zip(attributes.merges, merges):
            self._restore_merge_state(widget, values)
            yield

    def _restore_project_inputs_steps(self, state, version):
        has_texture_inputs = any(key.startswith("Texture Studio_") for key in state.get("inputs", {}))
        if has_texture_inputs or "Texture Studio" in self._created_mode_pages:
            yield from self._ensure_mode_page_steps("Texture Studio")
            self._restore_texture_operation_state(state)
        elif "texture_operation" in state:
            from services.texture.surface_style_catalog import TEXTURE_OPERATIONS

            if state["texture_operation"] in TEXTURE_OPERATIONS:
                self.texture_operation = state["texture_operation"]
                self.custom_img_path = state.get("texture_image_path")
        values = migrate_density_thickness_inputs(state.get("inputs", {}))
        for mode in self.sequential_pages:
            if any(key.startswith(f"{mode}_") for key in values):
                yield from self._ensure_mode_page_steps(mode)
        self._apply_mesh_unit_state(state.get("mesh_units", {}))
        for key, value in values.items():
            if not any(key.startswith(f"{mode}_coating_") for mode in ("Pattern", "Texture Studio")):
                widget = self.inputs.get(key)
                if widget is not None:
                    self._apply_widget_value(widget, self._restored_input_value(key, value, version))
            yield
        from ui_components.texture_coating_controls import restore_coating_inputs
        from ui_components.sandwich_dimension_controls import restore_sandwich_dimensions
        restore_coating_inputs(self, values)
        restore_sandwich_dimensions(self, values)

    def _restore_project_values(self, state: dict, version: int, warnings: list[str]) -> None:
        self._restore_project_language(state)
        self._restore_hybrid_state(state)
        self._ensure_mode_page("Gradient")
        gradient_mode = state.get("gradient_mode", "density")
        self._set_gradient_mode(gradient_mode if gradient_mode in {"density", "cell_pitch"} else "density")
        for tree in getattr(self, "family_trees", {}).values():
            for mode in (state.get(tree.state_key) or {}).get("features", {}):
                if mode in tree.modes:
                    self._ensure_mode_page(mode)
        self._restore_project_inputs(state, version)
        self._restore_coordinate_systems(state)
        self._restore_imported_geometry(state, warnings)
        self._restore_fusion_states(state)
        for tree in getattr(self, "family_trees", {}).values():
            tree.restore(state)
        self._restore_project_navigation(state)
        self._restore_project_appearance(state, version)
        self._restore_boundary_controls()

    def _restore_project_language(self, state: dict) -> None:
        language = state.get("language", "EN")
        if language in {"EN", "TR"}:
            self.set_language(language)

    def _restore_hybrid_state(self, state: dict) -> None:
        self._ensure_mode_page("Hybrid")
        regions = state.get("hybrid_regions", [])
        merges = state.get("hybrid_merge_regions", [])
        count = max(2, state.get("hybrid_region_count", len(regions) or 3))
        self.page_builder._rebuild_hybrid_regions(count)
        if self.sequential_pages["Hybrid"].count_input is not None:
            self.sequential_pages["Hybrid"].count_input.setText(str(count))
        self._restore_structure_states(self.sequential_pages["Hybrid"].structures, regions, "S")
        self._restore_merge_states(self.sequential_pages["Hybrid"].merges, merges)

    def _restore_project_inputs(self, state: dict, version: int) -> None:
        self._restore_texture_operation_state(state)
        values = migrate_density_thickness_inputs(state.get("inputs", {}))
        for mode in self.sequential_pages:
            if any(key.startswith(f"{mode}_") for key in values):
                self._ensure_mode_page(mode)
        self._apply_mesh_unit_state(state.get("mesh_units", {}))
        for key, value in values.items():
            if any(key.startswith(f"{mode}_coating_") for mode in ("Pattern", "Texture Studio")):
                continue
            widget = self.inputs.get(key)
            if widget is not None:
                self._apply_widget_value(widget, self._restored_input_value(key, value, version))
        from ui_components.texture_coating_controls import restore_coating_inputs
        restore_coating_inputs(self, values)
        from ui_components.sandwich_dimension_controls import restore_sandwich_dimensions
        restore_sandwich_dimensions(self, values)

    def _restore_texture_operation_state(self, state: dict) -> None:
        """Select the correct effect catalog before restoring saved controls."""
        if "texture_operation" not in state:
            return
        from services.texture.surface_style_catalog import TEXTURE_OPERATIONS
        operation = state["texture_operation"]
        if operation not in TEXTURE_OPERATIONS:
            return
        self._ensure_mode_page("Texture Studio")
        self.custom_img_path = state.get("texture_image_path")
        self.page_builder._activate_texture_operation(operation, self.texture_operation_buttons, self.texture_operation_groups)

    def _restored_input_value(self, key: str, value, version: int):
        if not self._is_mesh_input_key(key):
            return value
        value = self._restore_legacy_mesh_value(value, version)
        value = normalized_mesh_spacing(value)
        return mesh_spacing_text(value, self._mesh_unit_for_project_key(key))

    def _restore_legacy_mesh_value(self, value, version: int):
        try:
            if version == 2:
                return self._mesh_percent_to_points_v2(float(value))
            if version == 3:
                return self.mesh_percent_to_points(float(value))
        except (TypeError, ValueError):
            return value
        return value

    def _restore_coordinate_systems(self, state: dict) -> None:
        supported = {"cartesian", "cylindrical", "spherical"}
        self.coordinate_systems = {
            str(mode): str(system)
            for mode, system in state.get("coordinate_systems", {}).items()
            if system in supported
        }
        legacy = self.coordinate_systems.pop("Gradient", None)
        restored = state.get(
            GRADIENT_COORDINATE_SYSTEM_KEY,
            legacy or GRADIENT_DEFAULT_COORDINATE_SYSTEM,
        )
        self._restore_gradient_coordinate_system(restored)

    def _restore_gradient_coordinate_system(self, system: object) -> None:
        candidate = str(system).strip().lower()
        restored = (
            candidate
            if candidate in GRADIENT_COORDINATE_SYSTEMS
            else GRADIENT_DEFAULT_COORDINATE_SYSTEM
        )
        self._gradient_coord_system = restored
        builder = getattr(self, "page_builder", None)
        setter = getattr(builder, "_set_gradient_coordinate_system", None)
        if callable(setter):
            setter(restored)

    def _restore_imported_geometry(self, state: dict, warnings: list[str]) -> None:
        path = state.get("imported_geometry_path")
        if not path:
            self._clear_imported_geometry_state()
            return
        try:
            self._load_imported_geometry_from_path(path)
        except Exception as exc:
            self._clear_imported_geometry_state()
            warnings.append(f"Imported boundary could not be restored: {exc}")

    def _restore_structure_states(self, widgets: list, states: list, prefix: str) -> None:
        for index, region_state in enumerate(states):
            if index >= len(widgets):
                break
            self._restore_structure_state(widgets[index], region_state, f"{prefix}{index + 1}")

    def _restore_structure_state(self, region: dict, state: dict, fallback_name: str) -> None:
        region["name"].setText(str(state.get("name", fallback_name)))
        self._apply_widget_value(region["family"], state.get("family"))
        self._apply_widget_value(region["tpms"], state.get("tpms"))
        region["eq"].setPlainText(str(state.get("custom_equation", "")))
        region["density"].setText(str(state.get("density", "30")))
        self._apply_structure_parameter_state(region, state)
        self._restore_core_geometry_state(region, state)

    def _restore_core_geometry_state(self, region: dict, state: dict) -> None:
        keys = (
            *core_volume_widget_keys(), *fusion_structure_size_widget_keys(),
            CORE_LAYER_RANGE_FROM_KEY, CORE_LAYER_RANGE_TO_KEY, CORE_LAYER_HEIGHT_Z_KEY,
        )
        for key in keys:
            if key in state:
                self._apply_widget_value(region.get(key), state[key])

    def _restore_merge_states(self, widgets: list, states: list) -> None:
        for index, merge_state in enumerate(states):
            if index >= len(widgets):
                break
            self._restore_merge_state(widgets[index], merge_state)

    def _restore_merge_state(self, region: dict, state: dict) -> None:
        self._apply_widget_value(region["method"], state.get("method"))
        for key in self._merge_control_keys():
            self._apply_widget_value(region.get(key), state.get(key))
        for key, value in state.get("parameters", {}).items():
            widget = region.get("param_widgets", {}).get(key)
            if widget is not None:
                self._apply_widget_value(widget, value)

    @staticmethod
    def _merge_control_keys() -> tuple[str, ...]:
        return (
            "boundary_position", "interphase_enabled", "interphase_thickness",
            "interphase_family", "interphase_structure", "interphase_cell",
            "interphase_density",
        )

    def _restore_fusion_states(self, state: dict) -> None:
        fusion_states = state.get("fusion_sequential_states", {})
        for mode in self.all_modes:
            if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                self._restore_fusion_state(mode, fusion_states.get(mode, {}))

    def _restore_fusion_state(self, mode: str, state: dict) -> None:
        self._ensure_mode_page(mode)
        regions = state.get("regions", [])
        merges = state.get("merge_regions", [])
        count = max(2, state.get("region_count", len(regions) or 3))
        self.page_builder._rebuild_sequential_regions(mode, count)
        attributes = self.sequential_pages[mode]
        count_input = attributes.count_input
        if count_input is not None:
            count_input.setText(str(count))
        widgets = attributes.structures
        self._restore_structure_states(widgets, regions, "Structure ")
        self._restore_merge_states(attributes.merges, merges)

    def _restore_project_navigation(self, state: dict) -> None:
        main_tab, sub_tab = self._project_navigation_target(state)
        self.switch_main_tab(main_tab)
        self.switch_sub_tab(sub_tab)

    def _restore_project_navigation_steps(self, state):
        main_tab, mode = self._project_navigation_target(state)
        if main_tab == "tpms" and self.current_main_tab != main_tab:
            self._tpms_default_pending_modes = set(self.sub_tabs_by_main[main_tab])
        self._leave_current_mode(mode)
        self.current_main_tab = main_tab
        if main_tab in getattr(self, "family_trees", {}):
            from .family_feature_state import apply_pages
            apply_pages(self.family_trees[main_tab])
        self.current_mode = self.live_preview_mode = mode
        self.navigation_builder.refresh_sub_tabs()
        yield
        yield from self._ensure_mode_page_steps(mode)
        self.stacked_widget.setCurrentIndex(self.page_index_by_mode[mode])
        yield
        yield from self._finish_navigation_steps(mode)

    def _project_navigation_target(self, state: dict):
        main_tab = state.get("main_tab_id", "lattice")
        if main_tab == "printing":
            main_tab = PRINTING_TAB_BY_MODE.get(state.get("sub_tab_id"), FDM_MAIN_TAB[0])
        fallback = self.sub_tabs_by_main.get(main_tab, ["Normal"])[0]
        sub_tab = state.get("sub_tab_id", fallback)
        if main_tab == "fusion" and (sub_tab == "Fusion Studio" or sub_tab in FUSION_METHOD_DEFAULTS):
            sub_tab = "Fusion"
        if main_tab not in self.sub_tabs_by_main:
            main_tab = "tpms"
        if sub_tab not in self.sub_tabs_by_main.get(main_tab, []):
            sub_tab = self.sub_tabs_by_main[main_tab][0]
        return main_tab, sub_tab

    def _restore_project_appearance(self, state: dict, version: int) -> None:
        appearance = state.get("appearance", {})
        if not appearance:
            return
        if not hasattr(self, "roughness_slider"):
            self._build_appearance_dialog()
        self._restore_material_appearance(appearance)
        self._restore_visualization_modes(appearance)
        self._restore_section_appearance(appearance, version)
        self._restore_mesh_appearance(appearance)
        self._restore_lighting_appearance(appearance)
        self._restore_camera_views(appearance.get("custom_camera_views"))
        self._refresh_section_controls()

    def _restore_material_appearance(self, appearance: dict) -> None:
        self.current_color = appearance.get("color", self.current_color)
        self.current_tone = int(appearance.get("tone", self.current_tone))
        self.current_lighting = int(appearance.get("lighting", self.current_lighting))
        self.designer_render_enabled = bool(appearance.get("designer_render_enabled", self.designer_render_enabled))
        self._sync_material_color_controls()
        self.tone_slider.setValue(self.current_tone)
        self.lighting_slider.setValue(self.current_lighting)
        self._refresh_designer_render_controls()

    def _restore_visualization_modes(self, appearance: dict) -> None:
        self.gradient_enabled = bool(appearance.get("gradient_enabled", self.gradient_enabled))
        self.csa_enabled = bool(appearance.get("csa_enabled", self.csa_enabled))
        self.field_view_enabled = bool(appearance.get("field_view_enabled", self.field_view_enabled))
        if self.gradient_enabled:
            self.csa_enabled = False
            self.field_view_enabled = False
        elif self.csa_enabled:
            self.field_view_enabled = False

    def _restore_section_appearance(self, appearance: dict, version: int) -> None:
        self.section_enabled = bool(appearance.get("section_enabled", self.section_enabled))
        self.section_cap_enabled = bool(appearance.get("section_cap_enabled", DEFAULT_SECTION_CAP_ENABLED))
        cap_color = str(appearance.get("section_cap_color") or SECTION_CAP_COLOR)
        self.section_cap_color = cap_color if QColor(cap_color).isValid() else SECTION_CAP_COLOR
        self.section_axis = str(appearance.get("section_axis", self.section_axis))
        position = int(appearance.get("section_position", self.section_position))
        self.section_position = _restored_section_position(position, version)

    def _restore_mesh_appearance(self, appearance: dict) -> None:
        self.material_opacity = _material_opacity_from_project(appearance.get("material_opacity"))
        self.surface_mesh_edges_enabled = bool(appearance.get("surface_mesh_edges_enabled", False))
        self.surface_mesh_edge_color = _mesh_edge_color_from_project(appearance.get("surface_mesh_edge_color"), self.surface_mesh_edge_color)
        self.surface_mesh_edge_opacity = _mesh_edge_opacity_from_project(appearance.get("surface_mesh_edge_opacity"), self.surface_mesh_edge_opacity)
        self._set_surface_mesh_edge_buttons_state(self.surface_mesh_edges_enabled)
        self._sync_display_opacity_controls()

    def _restore_lighting_appearance(self, appearance: dict) -> None:
        sliders = (
            (self.roughness_slider, "roughness"), (self.metallic_slider, "metallic"),
            (self.light_az_slider, "light_az"), (self.light_el_slider, "light_el"),
        )
        for slider, key in sliders:
            slider.setValue(int(appearance.get(key, slider.value())))

    def _restore_camera_views(self, camera_views) -> None:
        if not isinstance(camera_views, dict):
            return
        restored = {}
        for name, data in camera_views.items():
            vectors = _restored_camera_vectors(data)
            if vectors is not None:
                restored[str(name)] = vectors
        self.custom_camera_views = restored

    def _restore_boundary_controls(self) -> None:
        for mode in self.all_modes:
            if f"{mode}_bound" in self.inputs:
                self.update_radius_state(mode)


def _mesh_edge_color_from_project(value, fallback: str) -> str:
    color = str(value or fallback)
    return color if QColor(color).isValid() else SURFACE_MESH_EDGE_COLOR


def _mesh_edge_opacity_from_project(value, fallback: int) -> int:
    opacity = int(value or fallback)
    return max(0, min(100, opacity))


def _material_opacity_from_project(value) -> int:
    text = str(MATERIAL_OPACITY_DEFAULT if value is None else value).strip()
    opacity = int(text) if text.lstrip("-").isdigit() else MATERIAL_OPACITY_DEFAULT
    return max(MATERIAL_OPACITY_MIN, min(MATERIAL_OPACITY_MAX, opacity))


def _restored_section_position(position: int, version: int) -> int:
    migrated = position * 10 if version < 5 else position
    return int(max(SECTION_POSITION_MIN, min(SECTION_POSITION_MAX, migrated)))


def _restored_camera_vectors(data) -> tuple[np.ndarray, np.ndarray] | None:
    if not isinstance(data, dict):
        return None
    normal, up = data.get("normal"), data.get("up")
    if not (isinstance(normal, list) and isinstance(up, list)):
        return None
    if len(normal) != 3 or len(up) != 3:
        return None
    return np.asarray(normal, dtype=float), np.asarray(up, dtype=float)
