"""Background task helpers for FDM and G-Code preparation."""

from __future__ import annotations

from services.fdm_surface_effect import apply_fdm_surface_effect
from services.gcode_fdm_importer import import_gcode_as_fdm_model
from services.gcode_layer_solidifier import solidify_gcode_layers
from services.responsiveness_constants import (
    FDM_APPLY_STATUS,
    FDM_APPLY_TASK_ID,
    GCODE_IMPORT_STATUS,
    GCODE_IMPORT_TASK_ID,
    GCODE_SOLIDIFY_STATUS,
    GCODE_SOLIDIFY_TASK_ID,
)


class FdmBackgroundOperationsMixin:
    """Own worker payloads and UI callbacks for FDM operations."""

    def _start_fdm_surface_task(self, target_model, profile: dict) -> bool:
        """Generate FDM deposition geometry outside the UI thread."""
        return self._start_background_task(
            FDM_APPLY_TASK_ID,
            FDM_APPLY_STATUS,
            lambda is_cancelled=None: apply_fdm_surface_effect(target_model, profile, is_cancelled),
            lambda result: self._commit_fdm_surface_result(result, profile),
            self._handle_fdm_background_failure,
            cancellable=True,
        )

    def _commit_fdm_surface_result(self, effect_result, profile: dict) -> None:
        """Commit prepared FDM geometry from the UI thread."""
        layer_metrics = effect_result.metrics
        self._set_fdm_apply_progress(70)
        self.printing_target_fdm_profile = profile
        self.current_model = effect_result.model
        self.current_model_is_visual_preview = False
        self._store_fdm_layer_metrics(self.current_model, profile, layer_metrics)
        self._refresh_fdm_target_summary()
        self._render_current_model("FDM", preview=False)
        self._finish_fdm_apply_feedback()
        self.status.setText(self._fdm_apply_status(layer_metrics, profile))

    def _start_gcode_import_task(self, filename: str, profile: dict) -> bool:
        """Parse G-Code outside the UI thread."""
        return self._start_background_task(
            GCODE_IMPORT_TASK_ID,
            GCODE_IMPORT_STATUS,
            lambda: self._read_gcode_model(filename, profile),
            lambda result: self._commit_gcode_import(result, filename),
            self._handle_fdm_background_failure,
        )

    @staticmethod
    def _read_gcode_model(filename: str, profile: dict):
        """Parse G-Code geometry outside the UI thread."""
        return import_gcode_as_fdm_model(
            filename,
            float(profile.get("layer_thickness", 0.0) or 0.0),
            float(profile.get("nozzle_diameter", 0.0) or 0.0),
        )

    def _commit_gcode_import(self, result, filename: str) -> None:
        """Publish G-Code metadata before starting background solidification."""
        if result.model.vertices.size == 0:
            self._finish_fdm_apply_feedback()
            self.status.setText("No extruding G-code moves found.")
            return
        self._set_fdm_apply_progress(70)
        self._apply_gcode_metadata_to_fdm_inputs(result.metrics)
        self.printing_target_model = result.model
        self._refresh_fdm_auto_mesh_value()
        self._store_gcode_import_state(result, filename)
        self._solidify_gcode_layers_for_fdm()

    def _store_gcode_import_state(self, result, filename: str) -> None:
        """Store worker-read G-Code state before solidification."""
        profile = self._collect_fdm_printing_profile()
        self.printing_target_source_mode = "G-Code"
        self.printing_gcode_source_path = filename
        self.printing_gcode_metrics = result.metrics
        self.printing_target_fdm_profile = profile
        self._refresh_fdm_target_summary()

    def _start_gcode_solidify_task(self, filename: str, profile: dict) -> bool:
        """Solidify G-Code layers outside the UI thread."""
        return self._start_background_task(
            GCODE_SOLIDIFY_TASK_ID,
            GCODE_SOLIDIFY_STATUS,
            lambda: self._build_gcode_solid_result(filename, profile),
            lambda result: self._commit_gcode_solid_result(result, profile),
            self._handle_fdm_background_failure,
        )

    @staticmethod
    def _build_gcode_solid_result(filename: str, profile: dict):
        """Solidify G-Code or build its toolpath fallback in a worker."""
        result = solidify_gcode_layers(
            filename,
            float(profile.get("layer_thickness", 0.0) or 0.0),
            float(profile.get("mesh_size", 0.0) or 0.0),
        )
        if result.model.vertices.size:
            return result, False
        return FdmBackgroundOperationsMixin._gcode_fallback(filename, profile), True

    @staticmethod
    def _gcode_fallback(filename: str, profile: dict):
        """Build a visible G-Code toolpath when solidification is empty."""
        return import_gcode_as_fdm_model(
            filename,
            float(profile.get("layer_thickness", 0.0) or 0.0),
            float(profile.get("nozzle_diameter", 0.0) or 0.0),
            mesh_size=float(profile.get("mesh_size", 0.0) or 0.0),
        )

    def _commit_gcode_solid_result(self, outcome, profile: dict) -> None:
        """Commit solidified G-Code or its worker-built fallback."""
        result, is_fallback = outcome
        if result.model.vertices.size == 0:
            self._finish_fdm_apply_feedback()
            self.status.setText("No closed contours or extrusion moves found.")
            return
        if is_fallback:
            self._commit_gcode_fallback(result, profile)
            return
        self._commit_solidified_gcode(result, profile)

    def _commit_gcode_fallback(self, result, profile: dict) -> None:
        """Publish the G-Code toolpath fallback from the UI thread."""
        self._show_gcode_result_model(
            result.model,
            profile,
            "G-Code Toolpath",
            self._gcode_toolpath_fallback_status(result.metrics),
            result.metrics,
        )

    def _commit_solidified_gcode(self, result, profile: dict) -> None:
        """Publish completed G-Code solidification from the UI thread."""
        self._set_fdm_apply_progress(70)
        self.current_model = result.model
        self.current_model_is_visual_preview = False
        self._store_fdm_layer_metrics(self.current_model, profile, result.metrics)
        self.printing_target_model = result.model
        self.printing_target_source_mode = "G-Code Solid"
        self.printing_target_fdm_profile = profile
        self._refresh_fdm_target_summary()
        self._render_current_model("FDM", preview=False)
        self._finish_fdm_apply_feedback()
        self.status.setText(self._gcode_solidify_status(result.metrics))

    def _handle_fdm_background_failure(self, reason: str) -> None:
        """Report a failed FDM worker and restore progress controls."""
        self._finish_fdm_apply_feedback()
        self.status.setText(f"FDM operation failed: {reason}")

