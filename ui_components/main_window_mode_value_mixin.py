"""Mode-specific value collection for the main window."""

from __future__ import annotations

from services.advanced_porous_registry import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.core_layer_cell_size import core_layer_grid_cell_size
from services.mesh_spacing import normalized_mesh_spacing
from services.model_service_constants import (
    CENTER_GAP_ENABLED_KEY,
    CENTER_GAP_INPUT_SUFFIX,
    CENTER_GAP_MM_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_COORDINATES_ENABLED_KEY,
    CORE_LAYERS_MODE,
)
from ui_components.node_sphere_controls import collect_node_sphere_control
from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from services.structure_equation_choice import is_equation_structure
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
from services.z_origin import normalized_z_origin, z_origin_input_key
from services.z_origin_constants import Z_ORIGIN_MODE_KEY
from services.gradient_spatial_profile_constants import (
    GRADIENT_PROFILE_AXIS_KEY,
    GRADIENT_PROFILE_ENABLED_KEY,
    GRADIENT_PROFILE_POINTS_KEY,
)
from services.advanced_assembly_constants import (
    ADVANCED_GRADIENT_CONFIG_KEY,
    ASSEMBLY_GRADIENT_ENABLED_KEY,
    ASSEMBLY_FEATURE_ORDER_KEY,
    ASSEMBLY_HYBRID_ENABLED_KEY,
    ASSEMBLY_PARTS_KEY,
)
from services.advanced_assembly_geometry import apply_attached_assembly_parts
from services.core_layer_geometry import apply_core_layer_dimensions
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
from services.production_model_constants import MESH_PRODUCTION, PRODUCTION_MODEL_KEY
from services.generation_format import GENERATION_FORMAT_KEY, generation_backend, normalized_generation_format
from services.cad_surface_constants import CAD_SURFACE_TOLERANCE_KEY


class MainWindowModeValueMixin:
    """Collect generation values from mode-owned UI controls."""

    def _collect_mode_values(self, mode: str) -> dict:
        values = self._mode_values_before_z_origin(mode)
        values[PRODUCTION_MODEL_KEY] = getattr(self, PRODUCTION_MODEL_KEY, MESH_PRODUCTION)
        if hasattr(self, GENERATION_FORMAT_KEY):
            values[GENERATION_FORMAT_KEY] = normalized_generation_format(self.generation_format)
            values[PRODUCTION_MODEL_KEY] = generation_backend(self.generation_format)
        values[CAD_SURFACE_TOLERANCE_KEY] = getattr(self, CAD_SURFACE_TOLERANCE_KEY, None)
        return self._with_z_origin(mode, values)

    def _mode_values_before_z_origin(self, mode: str) -> dict:
        if mode == MULTIPLE_MODE:
            return self._collect_multiple_values()
        collector_name = SPECIAL_MODE_COLLECTOR_METHODS.get(mode)
        if collector_name is not None:
            values = getattr(self, collector_name)(mode)
            return self._with_tpms_morphology(values)
        if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE:
            return self._with_tpms_morphology(self._collect_fusion_values(mode))
        if mode in ADVANCED_POROUS_MODES:
            return self._collect_advanced_porous_values(mode)
        return self._with_tpms_morphology(self._collect_family_mode_values(mode))

    def _with_z_origin(self, mode: str, values: dict) -> dict:
        """Attach the selected Z range to every supported generation path."""
        inputs = getattr(self, "inputs", {})
        widget = inputs.get(z_origin_input_key(mode))
        if mode == "Architecture Regions" and widget is None and Z_ORIGIN_MODE_KEY in values:
            return values
        selected = widget.currentText() if widget is not None else None
        values[Z_ORIGIN_MODE_KEY] = normalized_z_origin(selected)
        return values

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
        family = self._family_for_mode(mode)
        values.update({
            "cell": self.get_val("Wall Layers_cell"), "density": self.get_val("Wall Layers_dens"),
            "lattice_family": family,
        })
        self._add_family_type_values(values, mode, family)
        self._add_custom_equation_values(values, mode)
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
            values.update(collect_node_sphere_control(self, mode))

    def _add_custom_equation_values(self, values: dict, mode: str) -> None:
        structure = self.inputs.get(f"{mode}_type")
        equation = self.inputs.get(f"{mode}_custom_eq")
        if structure is None or equation is None:
            return
        values["custom_enabled"] = is_equation_structure(structure.currentText())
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
        values.update(self._gradient_profile_values(active, gradient_mode))
        return values

    def _gradient_profile_values(self, active: bool, gradient_mode: str) -> dict:
        editor = getattr(self, "_gradient_profile_editor", None)
        enabled = bool(editor and editor.enabled.isChecked())
        applicable = active and gradient_mode == "density"
        return {
            GRADIENT_PROFILE_ENABLED_KEY: enabled and applicable,
            GRADIENT_PROFILE_AXIS_KEY: editor.axis.currentData() if editor else "z",
            GRADIENT_PROFILE_POINTS_KEY: editor.profile_points() if editor else [],
        }

    def _gradient_axis_values(self, active: bool) -> dict:
        values = {}
        for axis in ("x", "y", "z"):
            values[f"grad_{axis}"] = active and self.inputs[f"g_{axis}_en"].isChecked()
            values[f"{axis}_start"] = self.get_val(f"g_{axis}_s")
            values[f"{axis}_end"] = self.get_val(f"g_{axis}_e")
            middle_widget = self.inputs.get(f"g_{axis}_m")
            middle = middle_widget.text().strip() if middle_widget is not None else ""
            if middle:
                values[f"{axis}_middle"] = float(middle)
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

    def _collect_advanced_assembly_values(self, mode: str) -> dict:
        """Collect one fixed sample with optional gradient and hybrid regions."""
        cards = getattr(self, "advanced_region_widgets", [])
        hybrid = self.inputs["Advanced_hybrid_enabled"].isChecked()
        gradient = self.inputs["Advanced_gradient_enabled"].isChecked()
        parts = self.assembly_part_controls.values()
        feature_order = self.assembly_feature_stack.order()
        structures = collect_structure_values(
            cards if hybrid else cards[:1],
            lambda _region: family_from_main_tab(self.current_main_tab),
            self._sequential_structure_color, structure_density_value,
        )
        base = structures[0]
        values = collect_boundary_base_values(mode, self.get_val, self.inputs)
        values.update({
            "cell": self.get_val(f"{mode}_cell"), "density": base["density"],
            "tpms": base["tpms"], "lattice_family": base["family"],
            "custom_equation": base.get("custom_equation", ""),
            "custom_enabled": is_equation_structure(base["tpms"]),
            "thickness_control_mode": base.get("thickness_control_mode", "density"),
            "field_thickness": base.get("field_thickness", 1.0),
            ASSEMBLY_HYBRID_ENABLED_KEY: hybrid or bool(parts), ASSEMBLY_GRADIENT_ENABLED_KEY: gradient,
            ASSEMBLY_FEATURE_ORDER_KEY: feature_order,
        })
        self._add_twist_values(values, mode)
        if self.current_main_tab == "lattice":
            values[LATTICE_VARIANT_KEY] = base.get(LATTICE_VARIANT_KEY, "Strut")
        if gradient:
            values.update(self.assembly_gradient_controls.values())
        if hybrid or parts:
            values["structures"] = structures
            values["merge_regions"] = collect_merge_region_values(
                getattr(self, "advanced_merge_widgets", []), self._collect_merge_parameter_value,
            ) if hybrid else []
            values["merge_axis"] = self.inputs[f"{mode}_axis"].currentText()
            if gradient:
                config = {**self.assembly_gradient_controls.values(), **{
                    key: values[key] for key in ("length", "width", "height")
                }}
                targets = structures if hybrid and feature_order.index("Hybrid") < feature_order.index("Gradient") else structures[:1]
                for structure in targets:
                    structure[ADVANCED_GRADIENT_CONFIG_KEY] = dict(config)
        if parts:
            values[ASSEMBLY_PARTS_KEY] = parts
            values = apply_core_layer_dimensions(apply_attached_assembly_parts(values))
        return values

    def _collect_architecture_regions_values(self, mode: str) -> dict:
        """Partition the last generated Normal sample without editing its envelope."""
        family = self.current_main_tab
        source = getattr(self, "architecture_regions_sources", {}).get(family)
        active = getattr(self, "architecture_regions_active", {}).get(family, False)
        if source is None or not active:
            raise ValueError("Generate a Normal sample, then choose Divide Generated Sample.")
        structures = collect_structure_values(
            getattr(self, "architecture_regions_region_widgets", []),
            lambda _region: family_from_main_tab(family),
            self._sequential_structure_color, structure_density_value,
        )
        merges = collect_merge_region_values(
            getattr(self, "architecture_regions_merge_widgets", []),
            self._collect_merge_parameter_value,
        )
        return {**source, "structures": structures, "merge_regions": merges,
                "merge_axis": self.inputs[f"{mode}_axis"].currentText()}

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

    def _collect_normal_values(self, mode: str) -> dict:
        values = {"cell": self.get_val("Normal_cell"), "density": self.get_val("Normal_dens")}
        return self._with_density_thickness_control(mode, values, "Normal_dens")

    def _collect_multiple_values(self) -> dict:
        if hasattr(self.page_builder, "_prepare_multiple_samples_for_generation"):
            self.page_builder._prepare_multiple_samples_for_generation()
        elif hasattr(self.page_builder, "_store_selected_multiple_sample"):
            self.page_builder._store_selected_multiple_sample()
        return {
            MULTIPLE_SAMPLE_VALUES_KEY: self._multiple_samples_for_generation(),
            MULTIPLE_SAMPLE_SPACING_KEY: self.get_val(MULTIPLE_SPACING_INPUT_KEY),
            MULTIPLE_GRID_X_KEY: int(getattr(self, "multiple_grid_x", 1)),
            MULTIPLE_GRID_Y_KEY: int(getattr(self, "multiple_grid_y", 1)),
            MULTIPLE_GRID_Z_KEY: int(getattr(self, "multiple_grid_z", 1)),
            MULTIPLE_SELECTED_INDEX_KEY: int(getattr(self, "multiple_selected_index", 0)),
        }

    def _multiple_samples_for_generation(self) -> list[dict]:
        """Return every sample in workspace order for sequential generation."""
        return list(getattr(self, "multiple_samples", []) or [])

def _normalized_secondary_family(family: str) -> str:
    return family if family in {"porous", "lattice"} else "tpms"
