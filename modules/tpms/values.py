"""TPMS morphology and Custom Field generation values."""

from services.tpms_morphology import TPMS_MORPHOLOGY_KEY, TPMS_SOLID_PHASE_KEY
from ui_components.mode_value_collectors import collect_boundary_base_values


class TPMSValueMixin:
    def _collect_morph_values(self, mode: str) -> dict:
        from modules.tpms.morph_page import collect_morph_values
        return collect_morph_values(self)

    def _with_tpms_morphology(self, values: dict) -> dict:
        """Attach the shared morphology only to TPMS-tab generation."""
        if self.current_main_tab != "tpms":
            return values
        values[TPMS_MORPHOLOGY_KEY] = self.tpms_morphology
        values[TPMS_SOLID_PHASE_KEY] = self.tpms_solid_phase
        for structure in values.get("structures", []):
            structure.update({TPMS_MORPHOLOGY_KEY: self.tpms_morphology, TPMS_SOLID_PHASE_KEY: self.tpms_solid_phase})
        return values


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


