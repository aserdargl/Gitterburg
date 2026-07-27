from __future__ import annotations

from services.mesh_spacing import normalized_mesh_spacing
from ui_components.cad_region_mesh_constants import (
    CAD_MESH_BUTTON_TEXT,
    CAD_MESH_DISABLED_STATUS,
    CAD_MESH_DISABLED_STYLE,
    CAD_MESH_DISABLED_TOOLTIP,
    CAD_MESH_EMPTY_STATUS,
    CAD_MESH_ENABLED_STYLE,
    CAD_MESH_ENABLED_TOOLTIP,
)


CAD_REGION_MODES = frozenset({"Region Studio", "Contacts"})


class CadRegionMeshMixin:
    """Own the shared CAD-region mesh toggle and spacing application."""

    def _style_sticky_cad_mesh_button(self, active: bool) -> None:
        button = getattr(self, "sticky_cad_mesh_btn", None)
        if button is None:
            return
        button.setText(CAD_MESH_BUTTON_TEXT)
        tooltip = CAD_MESH_ENABLED_TOOLTIP if active else CAD_MESH_DISABLED_TOOLTIP
        button.setToolTip(tooltip)
        button.setStyleSheet(CAD_MESH_ENABLED_STYLE if active else CAD_MESH_DISABLED_STYLE)

    def apply_sticky_mesh_to_cad_regions(self) -> None:
        """Apply the shared mesh spacing to every active CAD region."""
        if self.current_mode not in CAD_REGION_MODES:
            return
        self._sync_general_cad_mesh_state()
        if not bool(getattr(self, "general_cad_mesh_enabled", False)):
            self.status.setText(CAD_MESH_DISABLED_STATUS)
            return
        regions = self._cad_regions()
        if not regions:
            self.status.setText(CAD_MESH_EMPTY_STATUS)
            return
        mesh_value = self._sticky_cad_mesh_value()
        self._apply_cad_control_mesh(mesh_value)
        self._apply_cad_recipe_mesh(regions, mesh_value)
        self._sync_cad_region_project()
        self._show_cad_mesh_status(mesh_value, len(regions))

    def _sync_general_cad_mesh_state(self) -> None:
        button = getattr(self, "sticky_cad_mesh_btn", None)
        if button is None:
            return
        self.general_cad_mesh_enabled = bool(button.isChecked())
        self._style_sticky_cad_mesh_button(self.general_cad_mesh_enabled)

    def _cad_regions(self) -> list:
        project = getattr(self, "region_studio_project", None)
        return list(getattr(project, "regions", []) or [])

    def _sticky_cad_mesh_value(self) -> float:
        return normalized_mesh_spacing(
            self.sticky_mesh_input.value(),
            self._sticky_mesh_unit(),
        )

    def _apply_cad_control_mesh(self, mesh_value: float) -> None:
        for control in getattr(self, "region_studio_controls", []) or []:
            mesh_input = control.get("mesh") if isinstance(control, dict) else None
            if mesh_input is not None:
                self._set_cad_mesh_input(mesh_input, mesh_value)

    def _set_cad_mesh_input(self, mesh_input, mesh_value: float) -> None:
        mesh_input.blockSignals(True)
        mesh_input.setValue(mesh_value)
        mesh_input.blockSignals(False)

    def _apply_cad_recipe_mesh(self, regions: list, mesh_value: float) -> None:
        for recipe in regions:
            recipe.mesh = mesh_value

    def _sync_cad_region_project(self) -> None:
        sync_project = getattr(self.page_builder, "_region_studio_sync_project", None)
        if callable(sync_project):
            sync_project()

    def _show_cad_mesh_status(self, mesh_value: float, region_count: int) -> None:
        message = (
            f"CAD mesh spacing: {mesh_value:.4g} mm applied to "
            f"{region_count} region(s)."
        )
        self.status.setText(message)

