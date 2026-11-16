"""Truss-specific variant, metric and node-sphere parameters."""

from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from ui_components.node_sphere_controls import collect_node_sphere_control
from ui_components.unit_cell_geometry_controls import collect_unit_cell_metric


class TrussValueMixin:
    def _add_truss_type_values(self, values: dict, mode: str) -> None:
        variant = self.inputs.get(f"{mode}_{LATTICE_VARIANT_KEY}")
        values[LATTICE_VARIANT_KEY] = variant.currentText() if variant is not None else "Strut"
        values.update(collect_unit_cell_metric(self, mode))
        values.update(collect_node_sphere_control(self, mode))
