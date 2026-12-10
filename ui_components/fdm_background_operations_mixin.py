"""FDM commands, worker preparation, and UI completion."""

from __future__ import annotations

from pathlib import Path
from weakref import ref

from PySide6.QtCore import QTimer

import numpy as np

from services.file_dialog_history import get_open_file_name
from services.mesh_auto_spacing import auto_mesh_spacing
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

FDM_MESH_EXTENSIONS = (".stl", ".obj", ".ply")
FDM_GCODE_EXTENSIONS = (".gcode", ".gco", ".gc", ".nc", ".txt")


class FdmBackgroundOperationsMixin:
    """Own FDM and G-Code commands and their background tasks."""

    def _sync_fdm_layer_preview(self) -> None:
        slicer = getattr(self, "orca_slicer_controls", None)
        if slicer is not None:
            slicer.sync_layer_preview()

    def apply_fdm_printing_settings(self) -> bool:
        if getattr(self, "printing_gcode_source_path", None):
            return self._solidify_gcode_layers_for_fdm()
        model = self.current_model
        mesh = self.current_mesh
        if self.current_model_is_visual_preview:
            model, mesh = None, None
        if model is None and mesh is None:
            self.status.setText("Generate or import a model before applying FDM settings.")
            return False
        self._begin_fdm_apply_feedback()
        self._refresh_fdm_auto_mesh_value()
        profile = self._collect_fdm_printing_profile()
        self._set_fdm_apply_progress(35)
        return self._start_fdm_surface_task(model, mesh, profile)

    def import_file_for_fdm(self) -> bool:
        """Open a printable mesh or an existing G-code toolpath."""
        mesh_patterns = " ".join(f"*{ext}" for ext in FDM_MESH_EXTENSIONS)
        gcode_patterns = " ".join(f"*{ext}" for ext in FDM_GCODE_EXTENSIONS)
        controls = getattr(self, "orca_slicer_controls", None)
        slicing = controls is not None and controls.gcode_workflow
        mesh_filter = f"Mesh Files ({mesh_patterns})"
        formats = mesh_filter if slicing else (
            f"Supported Files ({mesh_patterns} {gcode_patterns});;{mesh_filter};;G-Code Files ({gcode_patterns})"
        )
        filename = get_open_file_name(
            self,
            "Import into FDM",
            "",
            formats,
        )
        if not filename:
            return False
        suffix = Path(filename).suffix.lower()
        if suffix in FDM_GCODE_EXTENSIONS:
            if slicing:
                self.status.setText("Open existing G-code in the FDM Model tab to convert it to geometry.")
                return False
            return self._import_gcode_for_fdm_path(filename)
        if suffix in FDM_MESH_EXTENSIONS:
            return self._import_fdm_mesh(filename)
        self.status.setText("Choose an STL, OBJ, PLY or G-code file.")
        return False

    def _import_fdm_mesh(self, filename: str) -> bool:
        from services.sla_plate import capture_specimen

        context = self._printing_transfer_context()
        controls = self.orca_slicer_controls
        slicing = controls.gcode_workflow

        def prepare(cancel):
            geometry = self._read_imported_geometry(filename)
            specimen = capture_specimen(geometry.name, None, geometry.mesh, cancel) if slicing else None
            return geometry, specimen

        def complete(result):
            if context != self._printing_transfer_context():
                return
            geometry, specimen = result
            if self._reset_fdm_input():
                self._set_imported_mesh(geometry.mesh)
                self._refresh_fdm_auto_mesh_value()
                self._apply_current_render_settings(reset_camera=True)
                if specimen is not None:
                    controls.groups.add_specimen(specimen)
                    controls.show_plate()
                    self.status.setText(f"Model loaded for slicing: {geometry.name}")
                else:
                    controls.sync_layer_preview()
                    self.status.setText(f"Model loaded for FDM geometry: {geometry.name}")

        return self._start_background_task(
            "fdm-mesh-import",
            "Importing model for FDM...",
            prepare,
            complete,
            lambda reason: self._report_error(
                "FDM import failed: {reason}", "Import into FDM", "The model could not be loaded.", reason,
            ),
            (self.printing_import_button,), cancellable=True,
        )

    def _import_gcode_for_fdm_path(self, filename: str) -> bool:
        self._begin_fdm_apply_feedback()
        profile = self._collect_fdm_printing_profile()
        return self._start_gcode_import_task(filename, profile)

    def _apply_gcode_metadata_to_fdm_inputs(self, metrics: dict) -> None:
        gcode_keys = set(metrics.get("metadata_keys") or ())
        for name in ("layer_thickness", "nozzle_diameter"):
            from_gcode = name in gcode_keys
            if from_gcode:
                self._set_fdm_input_value(name, metrics.get(name))
            self._set_fdm_field_locked(name, from_gcode)

    def _set_fdm_input_value(self, name: str, value) -> None:
        if value is None:
            return
        widget = self.inputs.get(f"printing_fdm_{name}")
        if widget is not None and hasattr(widget, "setText"):
            widget.setText(f"{float(value):.4g}")

    def _set_fdm_field_locked(self, name: str, locked: bool) -> None:
        key = f"printing_fdm_{name}"
        widget = self.inputs.get(key)
        if widget is not None and hasattr(widget, "setReadOnly"):
            widget.setReadOnly(locked)
        button = self.input_meta.get(key, {}).get("override")
        if button is not None and hasattr(button, "setVisible"):
            button.setVisible(locked)

    def _on_fdm_override_clicked(self, name: str) -> None:
        self._set_fdm_field_locked(name, False)
        widget = self.inputs.get(f"printing_fdm_{name}")
        if widget is not None and hasattr(widget, "setFocus"):
            widget.setFocus()

    def _solidify_gcode_layers_for_fdm(self, dimensions=None) -> bool:
        filename = getattr(self, "printing_gcode_source_path", None)
        if not filename:
            self.status.setText("Import G-Code before solidifying layers.")
            return False
        self._begin_fdm_apply_feedback()
        profile = self._collect_fdm_printing_profile(dimensions)
        return self._start_gcode_solidify_task(filename, profile)

    def _show_gcode_result_model(self, model, profile: dict, status_text: str, metrics: dict) -> bool:
        self._set_fdm_apply_progress(70)
        self.current_model = model
        self.current_model_is_visual_preview = False
        self._store_fdm_layer_metrics(self.current_model, profile, metrics)
        self._sync_fdm_layer_preview()
        self._render_fdm_result()
        self._finish_fdm_apply_feedback()
        self.status.setText(status_text)
        return True

    def _render_fdm_result(self):
        controls = getattr(self, "orca_slicer_controls", None)
        if controls is not None and self.current_mode == "FDM":
            controls.show_model()
        self._render_current_model("FDM", preview=False)

    @staticmethod
    def _fdm_apply_status(layer_metrics: dict, profile: dict) -> str:
        if not layer_metrics.get("enabled"):
            return "No FDM extrusion paths were generated."
        count = int(layer_metrics.get("layer_count", 0) or 0)
        thickness = float(layer_metrics.get("layer_thickness", 0.0) or 0.0)
        settings = FdmBackgroundOperationsMixin._fdm_profile_status(profile)
        paths = int(layer_metrics.get("path_count", 0))
        return f"FDM generated {paths} paths in {count} layers at {thickness:.3g} mm, {settings}."

    @staticmethod
    def _fdm_profile_status(profile: dict) -> str:
        nozzle = float(profile.get("nozzle_diameter", 0.0) or 0.0)
        return f"nozzle {nozzle:.3g} mm"

    @staticmethod
    def _gcode_file_name(filename: str) -> str:
        return Path(filename).name

    @staticmethod
    def _gcode_solidify_status(metrics: dict) -> str:
        layers = int(metrics.get("layer_count", 0) or 0)
        loops = int(metrics.get("loop_count", 0) or 0)
        faces = int(metrics.get("face_count", 0) or 0)
        layer = float(metrics.get("layer_thickness", 0.0) or 0.0)
        return f"G-code layers solidified: {loops} contour loop(s), {layers} solid layer(s), {faces} face(s), layer {layer:.3g} mm."

    @staticmethod
    def _gcode_toolpath_fallback_status(metrics: dict) -> str:
        layers = int(metrics.get("layer_count", 0) or 0)
        paths = int(metrics.get("path_count", 0) or 0)
        nozzle = float(metrics.get("nozzle_diameter", 0.0) or 0.0)
        return f"No closed contours found; showing nozzle toolpath mesh: {paths} path(s), {layers} layer(s), nozzle {nozzle:.3g} mm."

    def stop_fdm_printing_operation(self) -> None:
        self.stop_active_operations()
        self.status.setText("FDM operation stopped.")

    @staticmethod
    def _store_fdm_layer_metrics(model, profile: dict, layer_metrics: dict) -> None:
        payload = dict(getattr(model, "profile", {}) or {})
        payload["fdm_printing"] = dict(profile)
        payload["fdm_layer_metrics"] = dict(layer_metrics)
        model.profile = payload

    def _collect_fdm_printing_profile(self, dimensions=None) -> dict:
        prefix = "printing_fdm_"
        profile = {}
        for key, widget in self.inputs.items():
            if not key.startswith(prefix):
                continue
            name = key.removeprefix(prefix)
            profile[name] = self._fdm_profile_value(name, widget, dimensions)
        return profile

    def _fdm_profile_value(self, name: str, widget, dimensions=None):
        if name == "mesh_size" and self._is_fdm_auto_mesh_enabled():
            return self._fdm_auto_mesh_spacing(dimensions)
        return self._fdm_widget_value(widget)

    def _on_fdm_mesh_auto_toggled(self, checked: bool) -> None:
        widget = self.inputs.get("printing_fdm_mesh_size")
        if widget is not None:
            widget.setEnabled(not checked)
        self._refresh_fdm_auto_mesh_value()

    def _refresh_fdm_auto_mesh_value(self, dimensions=None) -> None:
        if not self._is_fdm_auto_mesh_enabled():
            return
        widget = self.inputs.get("printing_fdm_mesh_size")
        if widget is not None and hasattr(widget, "setText"):
            widget.setText(f"{self._fdm_auto_mesh_spacing(dimensions):.4g}")

    def _is_fdm_auto_mesh_enabled(self) -> bool:
        button = self._fdm_mesh_auto_button()
        return bool(button is not None and button.isChecked())

    def _fdm_mesh_auto_button(self):
        return self.input_meta.get("printing_fdm_mesh_size", {}).get("auto")

    def _fdm_auto_mesh_spacing(self, dimensions=None) -> float:
        return auto_mesh_spacing(*(dimensions or self._fdm_workspace_dimensions()))

    def _fdm_workspace_dimensions(self) -> tuple[float, float, float]:
        model = self.current_model
        if model is None and self.current_mesh is not None:
            x0, x1, y0, y1, z0, z1 = self.current_mesh.bounds
            return tuple(float(max(value, 0.001)) for value in (x1 - x0, y1 - y0, z1 - z0))
        if model is None:
            return 1.0, 1.0, 1.0
        bounds = self._fdm_model_bounds(model)
        return tuple(float(max(value, 0.001)) for value in bounds)

    @staticmethod
    def _fdm_model_bounds(model) -> tuple[float, float, float]:
        mins = np.asarray(getattr(model, "grid_min", (0.0, 0.0, 0.0)), dtype=np.float32)
        maxs = np.asarray(getattr(model, "grid_max", (0.0, 0.0, 0.0)), dtype=np.float32)
        if np.any(maxs > mins):
            return tuple((maxs - mins).tolist())
        vertices = np.asarray(getattr(model, "vertices", []), dtype=np.float32)
        if vertices.size == 0:
            return 1.0, 1.0, 1.0
        return tuple((np.max(vertices, axis=0) - np.min(vertices, axis=0)).tolist())

    @staticmethod
    def _fdm_widget_value(widget):
        if hasattr(widget, "isChecked"):
            return bool(widget.isChecked())
        if hasattr(widget, "currentText"):
            return widget.currentText()
        if hasattr(widget, "text"):
            text = widget.text().strip()
            try:
                return float(text)
            except ValueError:
                return text
        return None

    def _start_fdm_surface_task(self, model, mesh, profile: dict) -> bool:
        """Generate FDM deposition geometry outside the UI thread."""
        from services.workspace_objects import workspace_object_fdm_model

        context = self._printing_transfer_context()
        previous = getattr(self, "_fdm_surface_source", None)
        source_model = model
        # Reapply the settings to the solid that produced the current deposition mesh.
        if previous is not None and model is not None and previous[0]() is model:
            source_model = previous[1]
        else:
            self._fdm_surface_source = None

        def generate(is_cancelled=None):
            source = source_model if source_model is not None else workspace_object_fdm_model(mesh, "Current Model")
            return apply_fdm_surface_effect(source, profile, is_cancelled), source

        def complete(outcome):
            if context == self._printing_transfer_context():
                result, source = outcome
                self._commit_fdm_surface_result(result, profile, source)
            else:
                self._finish_fdm_apply_feedback()

        return self._start_background_task(
            FDM_APPLY_TASK_ID,
            FDM_APPLY_STATUS,
            generate,
            complete,
            self._handle_fdm_background_failure,
            cancellable=True,
        )

    def _commit_fdm_surface_result(self, effect_result, profile: dict, source) -> None:
        """Commit prepared FDM geometry from the UI thread."""
        layer_metrics = effect_result.metrics
        self._set_fdm_apply_progress(70)
        self.current_model = effect_result.model
        self._fdm_surface_source = ref(self.current_model), source
        self.current_model_is_visual_preview = False
        self._store_fdm_layer_metrics(self.current_model, profile, layer_metrics)
        self._sync_fdm_layer_preview()
        self._render_fdm_result()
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
        dimensions = self._fdm_model_bounds(result.model)
        self._refresh_fdm_auto_mesh_value(dimensions)
        self._store_gcode_import_state(result, filename)
        self._solidify_gcode_layers_for_fdm(dimensions)

    def _store_gcode_import_state(self, result, filename: str) -> None:
        """Store worker-read G-Code state before solidification."""
        self.printing_gcode_source_path = filename
        self.printing_gcode_metrics = result.metrics
        self._sync_fdm_layer_preview()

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
            self._gcode_toolpath_fallback_status(result.metrics),
            result.metrics,
        )

    def _commit_solidified_gcode(self, result, profile: dict) -> None:
        """Publish completed G-Code solidification from the UI thread."""
        self._set_fdm_apply_progress(70)
        self.current_model = result.model
        self.current_model_is_visual_preview = False
        self._store_fdm_layer_metrics(self.current_model, profile, result.metrics)
        self._sync_fdm_layer_preview()
        self._render_fdm_result()
        self._finish_fdm_apply_feedback()
        self.status.setText(self._gcode_solidify_status(result.metrics))

    def _handle_fdm_background_failure(self, reason: str) -> None:
        """Report a failed FDM worker and restore progress controls."""
        self._finish_fdm_apply_feedback()
        self.status.setText(f"FDM operation failed: {reason}")

    def _begin_fdm_apply_feedback(self) -> None:
        self.status.setText("Applying FDM settings...")
        if hasattr(self, "_progress_timer"):
            self._progress_timer.stop()
        self._set_fdm_apply_progress(0)

    def _set_fdm_apply_progress(self, value: int) -> None:
        if not hasattr(self, "spinner"):
            return
        self.spinner.setValue(int(value))
        self.spinner.show()

    def _finish_fdm_apply_feedback(self) -> None:
        self._set_fdm_apply_progress(100)
        if hasattr(self, "spinner"):
            QTimer.singleShot(800, self.spinner.hide)
