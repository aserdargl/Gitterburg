"""Worker payload and UI callback helpers for geometry operations."""

from __future__ import annotations

import numpy as np

from services.model_mesh_parts import materialize_model_mesh
from services.step_export_progress import ignore_step_progress
from services.task_cancellation import raise_if_task_cancelled


class GeometryBackgroundCallbacksMixin:
    """Own non-blocking geometry payloads and completion callbacks."""

    @staticmethod
    def _read_imported_geometry(path: str, brep_deflection: float | None = None):
        """Read and clean imported geometry in a worker thread."""
        from services.import_geometry import load_imported_geometry

        return load_imported_geometry(path, brep_deflection)

    def _commit_imported_geometry(self, geometry) -> None:
        """Publish worker-loaded geometry from the UI thread."""
        self.imported_geometry = geometry
        self.model_cache.clear()
        self._sync_imported_geometry_boundary_options(auto_select=True)
        self.imported_geometry_label.setText(geometry.name)
        self.imported_geometry_label.show()
        self._show_imported_mesh(geometry.mesh, reset_camera=True, native_source=getattr(geometry, "step_native_source", None))
        self.status.setText(f"Custom geometry loaded and selected as boundary: {geometry.name}")

    def _show_imported_mesh(self, mesh, *, reset_camera: bool, overlay_info: dict | None = None, native_source=None) -> None:
        """Display imported geometry immediately through the shared viewport path."""
        self._prepare_imported_mesh_preview()
        self.current_mesh = mesh
        self.current_step_native_source = native_source
        self.current_import_overlay_info = overlay_info
        self.apply_render_settings(reset_camera=reset_camera)

    def _prepare_imported_mesh_preview(self) -> None:
        """Clear generated-model state that could obscure an imported surface."""
        self.current_model = None
        self.current_model_is_visual_preview = False
        self.current_import_overlay_info = None
        self.current_solid_mesh = None
        self.current_mesh_parts = []
        self.gradient_enabled = False
        self.csa_enabled = False
        self.field_view_enabled = False
        self._update_gradient_button_state()

    def _handle_imported_geometry_failed(self, reason: str) -> None:
        """Report an imported-boundary worker failure."""
        if self.current_language == "TR":
            self._report_error("Geometri yuklenemedi: {reason}", "Ice Aktarma Hatasi", "Ozel geometri yuklenemedi.", reason)
            return
        self._report_error("Geometry import failed: {reason}", "Import Error", "Custom geometry could not be loaded.", reason)

    def _export_current_mesh_files(self, filename: str, model, mesh, mesh_format: str) -> list[str]:
        """Materialize and write a surface entirely in the worker."""
        from services.disk_mesh_chunks import DiskMeshChunks
        from services.export_stl import export_model_stl
        from services.mesh_export_constants import MESH_EXPORT_FORMAT_STL
        from services.mesh_exporter import export_mesh_path

        if mesh_format == MESH_EXPORT_FORMAT_STL and isinstance(getattr(model, "mesh_chunks", None), DiskMeshChunks):
            path = export_mesh_path(filename, mesh_format)
            export_model_stl(path, model)
            return [path]
        vertices, faces = self._export_mesh_arrays(model, mesh)
        wall_parts = getattr(model, "wall_layer_parts", None) or {}
        return self._export_mesh_files(filename, vertices, faces, wall_parts, mesh_format)

    @classmethod
    def _export_current_step_solid(cls, filename: str, model, mesh, cancel_check=None, progress=ignore_step_progress, native_source=None, require_native=False):
        """Materialize and write STEP geometry entirely in the worker."""
        raise_if_task_cancelled(cancel_check)
        vertices, faces = cls._export_mesh_arrays(model, mesh)
        source = getattr(model, "step_native_source", None) if model is not None else native_source
        if require_native:
            return cls._export_step_solid_file(filename, vertices, faces, cancel_check, progress, source, require_native=True)
        return cls._export_step_solid_file(filename, vertices, faces, cancel_check, progress, source)

    @staticmethod
    def _export_mesh_arrays(model, mesh) -> tuple[np.ndarray, np.ndarray]:
        """Return exact export arrays from worker-owned source references."""
        if model is not None:
            return materialize_model_mesh(model)
        faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:]
        return np.asarray(mesh.points), faces

    @classmethod
    def _subdivide_texture_payload(cls, payload, selected):
        """Subdivide worker-owned mesh arrays."""
        from services.texture import subdivide_selected_faces

        mesh = cls._texture_mesh_from_payload(payload)
        subdivided, new_selected = subdivide_selected_faces(mesh, selected)
        return cls._texture_mesh_payload(subdivided), new_selected

    def _commit_subdivision(self, result, source, selected) -> None:
        """Commit completed subdivision and refresh the viewport."""
        payload, new_selected = result
        self._record_texture_history(source, selected)
        self.current_mesh = self._texture_mesh_from_payload(payload)
        self.apply_render_settings(reset_camera=False)
        self.selection_controller.set_mesh(self.current_mesh)
        self.selection_controller.selected_face_indices = new_selected
        self.selection_controller.update_selection_visual()
        self.status.setText(self._subdivision_status(self.current_mesh.n_cells - source.n_cells))

    def _subdivision_status(self, added_faces: int) -> str:
        """Return localized subdivision completion text."""
        if self.current_language == "TR":
            return f"Geometri bolundu. +{added_faces} yeni poligon eklendi!"
        return f"Geometry subdivided. +{added_faces} new polygons added!"

    def _handle_subdivision_failed(self, reason: str) -> None:
        """Report a background subdivision failure."""
        self._report_error("Alt bolumleme hatasi: {reason}", "Subdivision Error", "Subdivision failed.", reason)

    @classmethod
    def _build_advanced_brick_preview(cls, payload, selected, pattern, alignment):
        """Build brick preview patches from worker-owned mesh arrays."""
        from services.texture.advanced_brick_visual_preview import build_advanced_brick_visual_patches

        mesh = cls._texture_mesh_from_payload(payload)
        return build_advanced_brick_visual_patches(mesh, selected, pattern, alignment)

    def _commit_advanced_brick_preview(self, patches) -> None:
        """Publish worker-built brick patches from the UI thread."""
        from services.advanced_brick_apply_log import log_advanced_brick_apply

        face_count = sum(patch.surface.n_cells for patch in patches)
        log_advanced_brick_apply("UI visual preview prepared: source_faces=%s", face_count)
        self._show_brick_pattern_preview(patches)
        self.status.setText("Visual texture preview ready. Apply creates printable geometry.")

    def _handle_advanced_brick_preview_failed(self, reason: str) -> None:
        """Report a failed procedural brick preview."""
        from services.advanced_brick_apply_log import log_advanced_brick_apply

        log_advanced_brick_apply("UI visual preview failed: %s", reason)
        self.status.setText(reason)
