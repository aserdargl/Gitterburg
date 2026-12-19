"""Collect Porous parameters without changing persisted input names."""

from services.advanced_porous_registry import get_advanced_porous_generator
from ui_components.mode_value_collectors import collect_density_boundary_base_values


class PorousValueMixin:
    """Use the host's shared boundary, sandwich and numeric input helpers."""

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
        self._add_twist_values(values, mode)
        return values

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

