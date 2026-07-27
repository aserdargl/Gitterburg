"""Mode-specific value collection for the main window."""

from __future__ import annotations

from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.cad_structure_modes import CAD_STRUCTURE_MODE_DEFINITIONS, cad_structure_mode_definition
from services.core_layer_cell_size import core_layer_grid_cell_size
from services.mesh_spacing import normalized_mesh_spacing
from services.model_service_constants import (
    CENTER_GAP_ENABLED_KEY,
    CENTER_GAP_INPUT_SUFFIX,
    CENTER_GAP_MM_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_COORDINATES_ENABLED_KEY,
    CORE_LAYERS_MODE,
    DEFAULT_FIELD_THICKNESS_MM,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from services.fusion_mode_constants import (
    FUSION_ARRANGEMENT_KEY,
    FUSION_ARRANGEMENT_NESTED,
    FUSION_ARRANGEMENT_STACKED,
    FUSION_NESTED_MERGE_AXIS,
    FUSION_NESTED_MODE,
)
from services.multiple_design_constants import (
    MULTIPLE_GRID_X_KEY,
    MULTIPLE_GRID_Y_KEY,
    MULTIPLE_GRID_Z_KEY,
    MULTIPLE_MODE,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_VALUES_KEY,
    MULTIPLE_SPACING_INPUT_KEY,
    MULTIPLE_SELECTED_INDEX_KEY,
)
from services.tpms_morphology import TPMS_MORPHOLOGY_KEY, TPMS_SOLID_PHASE_KEY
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
from ui_components.mode_value_collection_constants import (
    FAMILY_MODE_COLLECTOR_METHODS,
    FAMILY_MODES,
    SPECIAL_MODE_COLLECTOR_METHODS,
    WEIERSTRASS_IMPLICIT_MODE,
)
from ui_components.unit_cell_geometry_controls import collect_unit_cell_metric


class MainWindowModeValueMixin:
    """Collect generation values from mode-owned UI controls."""

    def _collect_mode_values(self, mode: str) -> dict:
        if mode == MULTIPLE_MODE:
            return self._collect_multiple_values()
        if mode in CAD_STRUCTURE_MODE_DEFINITIONS:
            return self._collect_cad_structure_values(mode)
        collector_name = SPECIAL_MODE_COLLECTOR_METHODS.get(mode)
        if collector_name is not None:
            values = getattr(self, collector_name)(mode)
            return self._with_tpms_morphology(values)
        if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
            return self._with_tpms_morphology(self._collect_fusion_values(mode))
        if mode in ADVANCED_POROUS_MODES:
            return self._collect_advanced_porous_values(mode)
        return self._with_tpms_morphology(self._collect_family_mode_values(mode))

    def _with_tpms_morphology(self, values: dict) -> dict:
        """Attach the shared morphology only to TPMS-tab generation."""
        if self.current_main_tab != "tpms":
            return values
        values[TPMS_MORPHOLOGY_KEY] = self.tpms_morphology
        values[TPMS_SOLID_PHASE_KEY] = self.tpms_solid_phase
        for structure in values.get("structures", []):
            structure.update({TPMS_MORPHOLOGY_KEY: self.tpms_morphology, TPMS_SOLID_PHASE_KEY: self.tpms_solid_phase})
        return values

    def _collect_equation_values(self, mode: str) -> dict:
        values = collect_boundary_base_values(mode, self.get_val, self.inputs)
        values.update({
            "cell": 1.0, "density": 30.0, "tpms": "Custom Equation",
            "lattice_family": "tpms", "custom_enabled": True,
            "equation_type": self.inputs["Equation_type"].currentText(),
            "custom_equation": self.inputs["Equation_custom_eq"].toPlainText().strip(),
        })
        return self._apply_boundary_dimensions(values)

    def _collect_weierstrass_values(self, mode: str) -> dict:
        values = self._weierstrass_base_values(mode)
        if mode == WEIERSTRASS_IMPLICIT_MODE:
            values["custom_equation"] = self.inputs[f"{mode}_custom_eq"].toPlainText().strip()
            values["custom_parameters"] = f"a={self.get_val(f'{mode}_a')}"
        else:
            values.update(self._weierstrass_parametric_values(mode))
        return self._apply_boundary_dimensions(values)

    def _weierstrass_base_values(self, mode: str) -> dict:
        values = collect_boundary_base_values(mode, self.get_val, self.inputs)
        values.update({
            "cell": 1.0, "density": 30.0, "tpms": mode, "lattice_family": "tpms",
            "weierstrass_surface": self.inputs[f"{mode}_surface"].currentText(),
            "surface_thickness": self.get_val(f"{mode}_thickness"),
            "repeat_count_x": int(self.get_val(f"{mode}_repeat_count_x")),
            "repeat_count_y": int(self.get_val(f"{mode}_repeat_count_y")),
            "repeat_count_z": int(self.get_val(f"{mode}_repeat_count_z")),
        })
        return values

    def _weierstrass_parametric_values(self, mode: str) -> dict:
        return {
            "parameter_min": self.get_val(f"{mode}_umin"),
            "parameter_max": self.get_val(f"{mode}_umax"),
            "parameter_samples": int(self.get_val(f"{mode}_samples")),
            "surface_scale": self.get_val(f"{mode}_scale"),
        }

    def _collect_waffle_values(self, mode: str) -> dict:
        values = collect_cuboid_base_values(mode, self.get_val)
        values.update({
            "plate_thickness": self.get_val("waffle_top_thickness"),
            "rib_width": self.get_val("waffle_rib_width"),
            "rib_depth": self.get_val("waffle_rib_depth"),
            "spacing_x": self.get_val("waffle_spacing_x"),
            "spacing_y": self.get_val("waffle_spacing_y"),
            "edge_margin": self.get_val("waffle_edge_margin"),
            **self._plate_repeat_values(mode), "tpms": mode, "lattice_family": "plate",
        })
        return self._with_sandwich(mode, values)

    def _collect_folded_plate_values(self, mode: str) -> dict:
        values = collect_cuboid_base_values(mode, self.get_val)
        values.update({
            "plate_thickness": self.get_val("folded_thickness"),
            "fold_count": self.get_val("folded_count"),
            "fold_amplitude": self.get_val("folded_amplitude"),
            **self._plate_repeat_values(mode), "tpms": mode, "lattice_family": "plate",
        })
        return self._with_sandwich(mode, values)

    def _collect_shell_values(self, mode: str) -> dict:
        values = collect_cuboid_base_values(mode, self.get_val)
        values.update({
            "plate_thickness": self.get_val("shell_thickness"),
            "shell_type": self.inputs["shell_type"].currentText(),
            "shell_rise": self.get_val("shell_rise"),
            **self._plate_repeat_values(mode), "tpms": mode, "lattice_family": "plate",
        })
        return self._with_sandwich(mode, values)

    def _plate_repeat_values(self, mode: str) -> dict:
        return {
            "pattern_repeat_x": self.get_val(f"{mode}_pattern_repeat_x"),
            "pattern_repeat_y": self.get_val(f"{mode}_pattern_repeat_y"),
        }

    def _collect_custom_field_values(self, mode: str) -> dict:
        values = collect_boundary_base_values(mode, self.get_val, self.inputs)
        values.update({
            "cell": self.get_val("cf_cell"), "density": self.get_val("cf_density"),
            "tpms": mode, "custom_name": self.inputs["cf_name"].text().strip() or mode,
            "custom_enabled": True,
            "custom_equation": self.inputs["Custom Field_custom_eq"].toPlainText().strip(),
            "custom_parameters": self.inputs["cf_params"].toPlainText(),
        })
        values = self._with_density_thickness_control(mode, values, "cf_density")
        return self._with_generation_layers(mode, values)

    def _collect_wall_layer_values(self, mode: str) -> dict:
        values = collect_boundary_base_values(mode, self.get_val, self.inputs)
        values.update({
            "cell": self.get_val("Wall Layers_cell"), "density": self.get_val("Wall Layers_dens"),
            "tpms": self.inputs["Wall Layers_type"].currentText(),
            "lattice_family": "lattice" if self.current_main_tab == "lattice" else "tpms",
            "custom_enabled": bool(self.inputs["Wall Layers_custom_enabled"].isChecked()),
            "custom_equation": self.inputs["Wall Layers_custom_eq"].toPlainText().strip(),
        })
        values = self._with_sandwich(mode, self._with_density_thickness_control(mode, values, "Wall Layers_dens"))
        values.update({CENTER_GAP_ENABLED_KEY: True, CENTER_GAP_MM_KEY: self.get_val(f"{mode}{CENTER_GAP_INPUT_SUFFIX}"), "wall_layers_enabled": False})
        return self._apply_boundary_dimensions(self._with_boundary_layers(mode, values))

    def _collect_voronoi_values(self, mode: str) -> dict:
        values = self._porous_base_values(mode)
        values.update({
            "cell": self.get_val(f"{mode}_cell"),
            "seed_count": self.get_val("Voronoi_seed_count"),
            "random_seed": self.get_val("Voronoi_random_seed"),
        })
        return self._with_generation_layers(mode, values)

    def _collect_advanced_voronoi_values(self, mode: str) -> dict:
        values = self._porous_base_values(mode)
        values.update({
            "cell": self.get_val(f"{mode}_cell"),
            "seed_count": self.get_val("Advanced Voronoi_seed_count"),
            "random_seed": self.get_val("Advanced Voronoi_random_seed"),
            "weight_scale": self.get_val("Advanced Voronoi_weight_scale"),
            "centroidal_iterations": self.get_val("Advanced Voronoi_centroidal_iterations"),
            "weighted_voronoi": self.inputs["Advanced Voronoi_weighted"].isChecked(),
            "centroidal_voronoi": self.inputs["Advanced Voronoi_centroidal"].isChecked(),
        })
        return self._with_generation_layers(mode, values)

    def _collect_stochastic_foam_values(self, mode: str) -> dict:
        values = self._porous_base_values(mode)
        values.update({
            "cell": self.get_val(f"{mode}_cell"),
            "foam_sigma": self.get_val("Stochastic_sigma"),
            "random_seed": self.get_val("Stochastic_random_seed"),
        })
        return self._with_generation_layers(mode, values)

    def _porous_base_values(self, mode: str) -> dict:
        values = collect_density_boundary_base_values(mode, self.get_val, self.inputs)
        values.update({"tpms": mode, "lattice_family": "porous"})
        return values

    def _with_generation_layers(self, mode: str, values: dict) -> dict:
        values = self._with_sandwich(mode, values)
        values = self._with_boundary_layers(mode, values)
        return self._apply_boundary_dimensions(values)

    def _collect_fusion_values(self, mode: str) -> dict:
        structures, merges = self._collect_fusion_regions(mode)
        core_enabled = mode == CORE_LAYERS_MODE or self._is_fusion_mode(mode)
        values = self._fusion_base_values(mode)
        values.update({
            "cell": self._fusion_cell(mode, structures, core_enabled),
            "density": sum(item["density"] for item in structures) / max(len(structures), 1),
            CORE_LAYER_ENABLED_KEY: core_enabled,
            CORE_LAYER_COORDINATES_ENABLED_KEY: mode == CORE_LAYERS_MODE,
            FUSION_ARRANGEMENT_KEY: self._fusion_arrangement(mode),
            "merge_axis": self._fusion_merge_axis(mode),
            "structures": structures, "merge_regions": merges,
            "tpms": mode, "lattice_family": "fusion",
        })
        return self._with_generation_layers(mode, values)

    def _fusion_arrangement(self, mode: str) -> str:
        return FUSION_ARRANGEMENT_NESTED if mode == FUSION_NESTED_MODE else FUSION_ARRANGEMENT_STACKED

    def _fusion_merge_axis(self, mode: str) -> str:
        if mode == FUSION_NESTED_MODE:
            return FUSION_NESTED_MERGE_AXIS
        axis = self.inputs.get(f"{mode}_axis")
        return axis.currentText() if axis is not None else "Z"

    def _collect_fusion_regions(self, mode: str) -> tuple[list, list]:
        state = self._sequential_mode_state(mode)
        widgets = getattr(self, state["structure_widgets_attr"], [])
        structures = collect_structure_values(
            widgets, lambda region: normalize_family_text(region["family"].currentText()),
            self._sequential_structure_color, structure_density_value,
        )
        merges = getattr(self, state["merge_widgets_attr"], [])
        return structures, collect_merge_region_values(merges, self._collect_merge_parameter_value)

    def _fusion_cell(self, mode: str, structures: list, core_enabled: bool) -> float:
        if mode == CORE_LAYERS_MODE or core_enabled:
            return core_layer_grid_cell_size(structures)
        return self.get_val(f"{mode}_cell")

    def _fusion_base_values(self, mode: str) -> dict:
        if mode == CORE_LAYERS_MODE:
            return collect_core_layer_boundary_base_values(mode, self.get_val, self.inputs)
        if self._is_fusion_mode(mode):
            return {
                "length": 1.0, "width": 1.0, "height": 1.0,
                "mesh": normalized_mesh_spacing(self.get_val(f"{mode}_mesh")),
                "boundary": "Cuboid", "radius": 0.0,
            }
        return collect_boundary_base_values(mode, self.get_val, self.inputs)

    def _collect_advanced_porous_values(self, mode: str) -> dict:
        values = self._with_generation_layers(mode, self._porous_base_values(mode))
        for parameter in get_advanced_porous_generator(mode).parameter_definitions():
            widget = self.inputs[f"{mode}_{parameter.key}"]
            values[parameter.key] = self._advanced_porous_parameter_value(widget, parameter, mode)
            values[f"advanced_param_{parameter.key}"] = values[parameter.key]
        return values

    def _advanced_porous_parameter_value(self, widget, parameter, mode: str):
        if parameter.choices:
            data = widget.currentData()
            return data if data is not None else widget.currentText()
        return self.get_val(f"{mode}_{parameter.key}")

    def _collect_family_mode_values(self, mode: str) -> dict:
        values = collect_boundary_base_values(mode, self.get_val, self.inputs)
        family = self._family_for_mode(mode)
        values["lattice_family"] = family
        self._add_family_type_values(values, mode, family)
        self._add_custom_equation_values(values, mode)
        self._add_twist_values(values, mode)
        collector_name = FAMILY_MODE_COLLECTOR_METHODS.get(mode, "_collect_normal_values")
        values.update(getattr(self, collector_name)(mode))
        values = self._with_sandwich(mode, values)
        values = self._with_wall_layers(mode, values)
        values = self._with_boundary_layers(mode, values)
        return self._apply_boundary_dimensions(values)

    def _family_for_mode(self, mode: str) -> str:
        if self.current_main_tab == "auxetic" and mode in FAMILY_MODES:
            return "auxetic"
        if self.current_main_tab == "lattice" and mode in FAMILY_MODES:
            return "lattice"
        return "tpms"

    def _add_family_type_values(self, values: dict, mode: str, family: str) -> None:
        type_widget = self.inputs.get(f"{mode}_type")
        if type_widget is not None:
            values["tpms"] = type_widget.currentText()
        if family == "lattice":
            variant = self.inputs.get(f"{mode}_{LATTICE_VARIANT_KEY}")
            values[LATTICE_VARIANT_KEY] = variant.currentText() if variant is not None else "Strut"
            values.update(collect_unit_cell_metric(self, mode))

    def _add_custom_equation_values(self, values: dict, mode: str) -> None:
        enabled = self.inputs.get(f"{mode}_custom_enabled")
        equation = self.inputs.get(f"{mode}_custom_eq")
        if enabled is None or equation is None:
            return
        values["custom_enabled"] = enabled.isChecked()
        values["custom_equation"] = equation.toPlainText().strip()

    def _add_twist_values(self, values: dict, mode: str) -> None:
        enabled = self.inputs.get(f"{mode}_twist_enabled")
        after = self.inputs.get(f"{mode}_twist_after_generated")
        active = self._is_twist_parameter_menu_active(mode)
        twist_enabled = bool(active and enabled is not None and enabled.isChecked())
        after_enabled = bool(active and after is not None and after.isChecked())
        if not (twist_enabled or after_enabled):
            return
        system = self.page_builder._coordinate_system_for_mode(mode)
        values.update(self._twist_values(mode, system, twist_enabled, after_enabled))

    def _twist_values(self, mode: str, system: str, enabled: bool, after: bool) -> dict:
        axes = self.page_builder._twist_axes_for_system(system)
        return {
            "twist_enabled": enabled, "twist_system": system,
            "twist_after_generated": after,
            "twist_components": {
                key: self.get_val(f"{mode}_twist_{index}")
                for index, (key, _label) in enumerate(axes)
            },
        }

    def _collect_anisotropic_values(self, _mode: str) -> dict:
        return {
            "cell_x": self.get_val("aniso_cx"), "cell_y": self.get_val("aniso_cy"),
            "cell_z": self.get_val("aniso_cz"), "density": self.get_val("aniso_dens"),
        }

    def _collect_gradient_values(self, _mode: str) -> dict:
        active = self._is_gradient_parameter_menu_active()
        gradient_mode = getattr(self, "_gradient_mode", "density") if active else "density"
        values = {
            "cell": self.get_val("g_cell"), "gradient_mode": gradient_mode,
            "gradient_coord_system": getattr(self, "_gradient_coord_system", "cartesian"),
            "gradient_helical_enabled": active and self.inputs["g_helical_en"].isChecked(),
            "gradient_helical_turns": self.get_val("g_helical_turns"),
            "gradient_helical_soft": active and self.inputs["g_helical_soft"].isChecked(),
            "gradient_helical_softness": self.get_val("g_helical_softness"),
            "cp_density": self.get_val("g_cp_dens") if gradient_mode == "cell_pitch" else 30.0,
        }
        values.update(self._gradient_axis_values(active))
        return values

    def _gradient_axis_values(self, active: bool) -> dict:
        values = {}
        for axis in ("x", "y", "z"):
            values[f"grad_{axis}"] = active and self.inputs[f"g_{axis}_en"].isChecked()
            values[f"{axis}_start"] = self.get_val(f"g_{axis}_s")
            values[f"{axis}_end"] = self.get_val(f"g_{axis}_e")
        return values

    def _collect_graded_values(self, _mode: str) -> dict:
        return {
            "density": self.get_val("gr_dens"), "grade_mode": getattr(self, "graded_mode_value", "mm"),
            "gr_xs": self.get_val("gr_xs"), "gr_xe": self.get_val("gr_xe"),
            "gr_ys": self.get_val("gr_ys"), "gr_ye": self.get_val("gr_ye"),
            "gr_zs": self.get_val("gr_zs"), "gr_ze": self.get_val("gr_ze"),
        }

    def _collect_hybrid_values(self, _mode: str) -> dict:
        structures = collect_structure_values(
            getattr(self, "hybrid_region_widgets", []),
            lambda _region: family_from_main_tab(self.current_main_tab),
            self._sequential_structure_color, structure_density_value,
        )
        merges = collect_merge_region_values(
            getattr(self, "hybrid_merge_widgets", []), self._collect_merge_parameter_value,
        )
        return {"cell": self.get_val("hy_cell"), "merge_axis": self.inputs["hy_axis"].currentText(), "structures": structures, "merge_regions": merges}

    def _collect_hierarchic_values(self, _mode: str) -> dict:
        family = self.inputs["hi_family2"].currentText().strip().lower()
        return {
            "cell": self.get_val("hi_c1"), "density": self.get_val("hi_dens"),
            "primary_cell": self.get_val("hi_c1"), "secondary_cell": self.get_val("hi_c2"),
            "blend_ratio": self.get_val("hi_blend"),
            "secondary_family": _normalized_secondary_family(family),
            "tpms_secondary": self.inputs["hi_type2"].currentText(),
        }

    def _collect_shift_values(self, mode: str) -> dict:
        values = {
            "cell": self.get_val("Shift_cell"), "shift_angle": self.get_val("shift_angle"),
            "shift_axis": self.inputs["shift_axis"].currentText(), "density": self.get_val("Shift_dens"),
        }
        return self._with_density_thickness_control(mode, values, "Shift_dens")

    def _collect_auxetic_values(self, mode: str) -> dict:
        values = {
            "cell": self.get_val("Auxetic_cell"), "density": self.get_val("Auxetic_dens"),
            "auxetic_angle": self.get_val("Auxetic_angle"),
            "tpms": self.inputs[f"{mode}_type"].currentText(),
        }
        return self._with_density_thickness_control(mode, values, "Auxetic_dens")

    def _collect_normal_values(self, mode: str) -> dict:
        values = {"cell": self.get_val("Normal_cell"), "density": self.get_val("Normal_dens")}
        return self._with_density_thickness_control(mode, values, "Normal_dens")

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


def _normalized_secondary_family(family: str) -> str:
    return family if family in {"porous", "auxetic", "lattice"} else "tpms"
