"""Project-state helpers for structure-specific widget values."""

from __future__ import annotations

from PySide6.QtWidgets import QDoubleSpinBox

from constants import SECTION_CAP_COLOR

from services.gradient_coordinate_system_constants import (
    GRADIENT_COORDINATE_SYSTEM_KEY,
    GRADIENT_DEFAULT_COORDINATE_SYSTEM,
)
from services.model_service_constants import CORE_LAYERS_MODE, FIELD_THICKNESS_KEY, THICKNESS_CONTROL_MODE, THICKNESS_CONTROL_MODE_KEY
from ui_components.mode_value_collectors import (
    STRUCTURE_DENSITY_PROPERTY,
    structure_cell_value,
    structure_density_value,
    structure_field_thickness,
    structure_thickness_control_mode,
)
from ui_components.main_window_project_restore_mixin import MainWindowProjectRestoreMixin
from ui_components.sequential_page_state import SequentialPageState


class MainWindowProjectStateMixin(MainWindowProjectRestoreMixin):
    """Own project serialization for structure parameter controls."""

    def collect_project_state(self) -> dict:
        """Serialize the active project without geometry-side behavior."""
        inputs = self._collect_project_input_values()
        hybrid_state = self._capture_sequential_project_state("Hybrid")
        fusion_states = self._collect_fusion_project_states()
        return self._project_state_payload(inputs, hybrid_state, fusion_states)

    def collect_project_state_steps(self):
        """Snapshot widgets a row at a time while allowing input events."""
        inputs = {}
        for key, widget in tuple(self.inputs.items()):
            if not (key.startswith("Hybrid_") and key in {"Hybrid_type", "Hybrid_custom_eq"}):
                value = self._serialize_widget_value(widget)
                if value is not None:
                    inputs[key] = value
            yield
        hybrid = yield from self._capture_sequential_project_steps("Hybrid")
        fusion = {}
        for mode in self.all_modes:
            if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
                fusion[mode] = yield from self._capture_sequential_project_steps(mode)
        return self._project_state_payload(inputs, hybrid, fusion)

    def _capture_sequential_project_steps(self, mode):
        state = self.sequential_pages[mode]
        regions, merges = [], []
        for index, region in enumerate(tuple(state.structures), start=1):
            regions.append(self._capture_project_region(region, index))
            yield
        for region in tuple(state.merges):
            merges.append(self._capture_project_merge_region(region))
            yield
        return {"region_count": len(regions), "regions": regions, "merge_regions": merges}

    def _collect_project_input_values(self) -> dict:
        return {
            key: value
            for key, widget in self.inputs.items()
            if not (key.startswith("Hybrid_") and key in {"Hybrid_type", "Hybrid_custom_eq"})
            if (value := self._serialize_widget_value(widget)) is not None
        }

    def _capture_sequential_project_state(self, mode: str) -> dict:
        state = self.sequential_pages[mode]
        return {
            "region_count": len(state.structures),
            "regions": self._capture_project_regions(state),
            "merge_regions": self._capture_project_merge_regions(state),
        }

    def _capture_project_regions(self, state: SequentialPageState) -> list[dict]:
        regions = state.structures
        return [self._capture_project_region(region, index) for index, region in enumerate(regions, start=1)]

    def _capture_project_region(self, region: dict, index: int) -> dict:
        result = {
            "name": region["name"].text().strip() or f"Structure {index}",
            "family": region["family"].currentText(),
            "tpms": region["tpms"].currentData() or region["tpms"].currentText(),
            "custom_equation": region["eq"].toPlainText(),
            "density": structure_density_value(region),
            "color": self._sequential_structure_color(region, index - 1),
        }
        if region.get("cell") is not None:
            result.update(self._collect_structure_parameter_state(region))
        return result

    def _capture_project_merge_regions(self, state: SequentialPageState) -> list[dict]:
        regions = state.merges
        return [self._capture_project_merge_region(region) for region in regions]

    def _capture_project_merge_region(self, region: dict) -> dict:
        return {
            "method": region["method"].currentData() or region["method"].currentText(),
            "boundary_position": self._project_control_value(region.get("boundary_position")),
            "interphase_enabled": bool(region.get("interphase_enabled").isChecked()) if region.get("interphase_enabled") is not None else False,
            "interphase_thickness": self._project_control_value(region.get("interphase_thickness"), 0.0),
            "interphase_family": self._project_text_value(region.get("interphase_family"), "Solid"),
            "interphase_structure": self._project_data_value(region.get("interphase_structure"), "Solid"),
            "interphase_cell": self._project_text_value(region.get("interphase_cell"), "1"),
            "interphase_density": self._project_text_value(region.get("interphase_density"), "30"),
            "parameters": {key: self._collect_merge_parameter_value(widget) for key, widget in region.get("param_widgets", {}).items()},
        }

    def _project_control_value(self, control, fallback=None):
        return control.value() if control is not None else fallback

    def _project_text_value(self, control, fallback: str) -> str:
        if control is None:
            return fallback
        value = control.currentText() if hasattr(control, "currentText") else control.text()
        return str(value).strip()

    def _project_data_value(self, control, fallback: str) -> str:
        return control.currentData() or control.currentText() if control is not None else fallback

    def _collect_fusion_project_states(self) -> dict:
        return {
            mode: self._capture_sequential_project_state(mode)
            for mode in self.all_modes
            if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE
        }

    def _project_state_payload(self, inputs: dict, hybrid_state: dict, fusion_states: dict) -> dict:
        return {
            "version": 5,
            "porous_features": self.porous_features.snapshot() if hasattr(self, "porous_features") else None,
            "tpms_features": self.tpms_features.snapshot() if hasattr(self, "tpms_features") else None,
            "truss_features": self.truss_features.snapshot() if hasattr(self, "truss_features") else None,
            "weave": self.weave_editor.snapshot() if getattr(self, "weave_editor", None) else None,
            "language": self.current_language,
            "main_tab_id": self.current_main_tab,
            "sub_tab_id": self.current_mode,
            "inputs": inputs,
            "gradient_mode": getattr(self, "_gradient_mode", "density"),
            "texture_operation": getattr(self, "texture_operation", "relief"),
            "texture_image_path": getattr(self, "custom_img_path", None),
            "mesh_units": self._collect_mesh_unit_state(),
            "coordinate_systems": {str(mode): str(system) for mode, system in getattr(self, "coordinate_systems", {}).items()},
            GRADIENT_COORDINATE_SYSTEM_KEY: str(
                getattr(self, "_gradient_coord_system", GRADIENT_DEFAULT_COORDINATE_SYSTEM),
            ),
            "imported_geometry_path": self.imported_geometry.path if self.imported_geometry else None,
            "hybrid_region_count": hybrid_state["region_count"],
            "hybrid_regions": hybrid_state["regions"],
            "hybrid_merge_regions": hybrid_state["merge_regions"],
            "fusion_sequential_states": fusion_states,
            "appearance": self._project_appearance_state(),
        }

    def _project_appearance_state(self) -> dict:
        if not hasattr(self, "roughness_slider"):
            self._build_appearance_dialog()
        return {
            "color": self.current_color, "tone": self.current_tone, "lighting": self.current_lighting,
            "designer_render_enabled": self.designer_render_enabled, "gradient_enabled": self.gradient_enabled,
            "csa_enabled": self.csa_enabled, "field_view_enabled": self.field_view_enabled,
            "section_enabled": self.section_enabled, "section_axis": self.section_axis,
            "section_position": self.section_position,
            "section_cap_enabled": getattr(self, "section_cap_enabled", False),
            "section_cap_color": getattr(self, "section_cap_color", SECTION_CAP_COLOR),
            "material_opacity": self.material_opacity,
            "surface_mesh_edges_enabled": self.surface_mesh_edges_enabled,
            "surface_mesh_edge_color": self.surface_mesh_edge_color,
            "surface_mesh_edge_opacity": self.surface_mesh_edge_opacity,
            "roughness": self.roughness_slider.value(), "metallic": self.metallic_slider.value(),
            "light_az": self.light_az_slider.value(), "light_el": self.light_el_slider.value(),
            "custom_camera_views": self._project_camera_views(),
        }

    def _project_camera_views(self) -> dict:
        return {
            name: {"normal": [float(value) for value in vectors[0]], "up": [float(value) for value in vectors[1]]}
            for name, vectors in getattr(self, "custom_camera_views", {}).items()
        }

    def _collect_merge_parameter_value(self, control):
        if isinstance(control, QDoubleSpinBox):
            return float(control.value())
        if hasattr(control, "currentText"):
            return control.currentText()
        try:
            return float((control.text() or "").strip())
        except (AttributeError, ValueError, TypeError):
            return getattr(control, "text", lambda: None)()

    def _collect_structure_parameter_state(self, region: dict) -> dict:
        return {
            "cell": structure_cell_value(region),
            THICKNESS_CONTROL_MODE_KEY: structure_thickness_control_mode(region),
            FIELD_THICKNESS_KEY: structure_field_thickness(region),
        }

    def _apply_structure_parameter_state(self, region: dict, state: dict) -> None:
        if region.get("cell") is None:
            return
        field = region.get("density")
        if field is not None:
            field.setProperty(STRUCTURE_DENSITY_PROPERTY, str(state.get("density", "30")))
            field.setProperty(FIELD_THICKNESS_KEY, str(state.get(FIELD_THICKNESS_KEY, "1")))
        self._apply_widget_value(region.get("cell"), state.get("cell"))
        use_density = str(state.get(THICKNESS_CONTROL_MODE_KEY, "density")) != THICKNESS_CONTROL_MODE
        self._apply_widget_value(region.get("density_mode"), use_density)
