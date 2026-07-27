"""GPU preview orchestration for Texture Studio."""

from __future__ import annotations

from functools import partial

from services.texture.gpu_preview_constants import GPU_PREVIEW_MAX_FACES, GPU_PREVIEW_STATUS, GPU_PREVIEW_TASK_ID
from services.texture.gpu_preview_service import configure_gpu_texture_actor, prepare_gpu_texture_mesh, supports_gpu_texture_preview, update_gpu_texture_mask
from services.texture.gpu_preview_task import build_texture_gpu_preview_task


class TextureGpuPreviewMixin:
    """Prepare geometry once and update texture displacement on the GPU."""

    def _clear_gpu_texture_preview_state(self) -> None:
        """Discard actor-specific GPU preview state."""
        self._texture_gpu_preview_key = None
        self._texture_gpu_preview_faces = set()
        self._texture_gpu_preview_mask_rings = None

    def _try_gpu_texture_preview(self, selected_faces) -> bool:
        """Use GPU displacement when the active operation has shader support."""
        if getattr(self, "current_mesh_actor", None) is None:
            return False
        operation = self._selected_texture_operation()
        options = self._texture_displacement_options()
        if not supports_gpu_texture_preview(operation, options):
            return False
        key = self._gpu_texture_source_key(selected_faces)
        if self._update_active_gpu_preview(key, options):
            return True
        self._activate_immediate_gpu_preview(selected_faces, key, options)
        self._start_gpu_preview_task(selected_faces, key)
        return True

    def _activate_immediate_gpu_preview(self, selected_faces, key: tuple, options: dict) -> bool:
        """Show shader displacement now while a refined proxy builds."""
        result = update_gpu_texture_mask(self.current_mesh_actor, self.current_mesh, selected_faces, int(options.get("mask_smoothing", 1)))
        if not result.is_success:
            return False
        result = configure_gpu_texture_actor(self.current_mesh_actor, options, self.current_mesh.bounds)
        if not result.is_success:
            return False
        self._texture_gpu_preview_key = key
        self._texture_gpu_preview_faces = set(selected_faces)
        self._texture_gpu_preview_mask_rings = int(options.get("mask_smoothing", 1))
        self.plotter.render()
        return True

    def _gpu_texture_source_key(self, selected_faces) -> tuple:
        """Identify reusable topology independently from live shader values."""
        resolution = round(self._texture_input_value("mesh_size", 1.0), 3)
        return id(self.texture_preview_source_mesh), tuple(sorted(selected_faces)), resolution

    def _update_active_gpu_preview(self, key: tuple, options: dict) -> bool:
        actor = getattr(self, "current_mesh_actor", None)
        if getattr(self, "_texture_gpu_preview_key", None) != key or actor is None:
            return False
        self._refresh_gpu_mask_if_needed(options)
        result = configure_gpu_texture_actor(actor, options, self.current_mesh.bounds)
        if not result.is_success:
            return False
        self.plotter.render()
        return True

    def _refresh_gpu_mask_if_needed(self, options: dict) -> None:
        rings = int(options.get("mask_smoothing", 1))
        if getattr(self, "_texture_gpu_preview_mask_rings", None) == rings:
            return
        selected = getattr(self, "_texture_gpu_preview_faces", set())
        result = update_gpu_texture_mask(self.current_mesh_actor, self.current_mesh, selected, rings)
        if result.is_success:
            self._texture_gpu_preview_mask_rings = rings

    def _start_gpu_preview_task(self, selected_faces, key: tuple) -> None:
        """Build only the reusable preview proxy outside the UI thread."""
        self._texture_gpu_preview_pending_faces = set(selected_faces)
        if GPU_PREVIEW_TASK_ID in self._background_tasks:
            return
        payload = self._gpu_texture_mesh_payload()
        resolution = key[2]
        task = partial(build_texture_gpu_preview_task, payload, selected_faces, GPU_PREVIEW_MAX_FACES, resolution)
        self._texture_gpu_preview_running_key = key
        self._start_background_task(GPU_PREVIEW_TASK_ID, GPU_PREVIEW_STATUS, task, self._finish_gpu_preview_task)

    def _gpu_texture_mesh_payload(self):
        """Copy source arrays without depending on another UI mixin."""
        import numpy as np

        source = self.texture_preview_source_mesh
        return np.asarray(source.points).copy(), np.asarray(source.faces).copy()

    def _finish_gpu_preview_task(self, result) -> None:
        """Install a current worker proxy and discard stale topology."""
        selected = set(getattr(self, "_texture_gpu_preview_pending_faces", set()))
        key = self._gpu_texture_source_key(selected)
        if key != getattr(self, "_texture_gpu_preview_running_key", None):
            self._start_gpu_preview_task(selected, key)
            return
        if not result.is_success:
            self.status.setText(f"GPU preview failed: {result.error}")
            return
        value = result.value
        mesh = self._texture_mesh_from_payload(value.preview_payload)
        self._activate_gpu_texture_preview(mesh, set(value.selected_faces), key, self._texture_displacement_options())

    def _activate_gpu_texture_preview(self, mesh, selected_faces, key, options) -> None:
        """Render one proxy and attach its reusable vertex shader."""
        rings = int(options.get("mask_smoothing", 1))
        prepared = prepare_gpu_texture_mesh(mesh, selected_faces, rings)
        if not prepared.is_success:
            self.status.setText(f"GPU preview failed: {prepared.error}")
            return
        self._replace_texture_preview_mesh(prepared.value, selected_faces, show_selection=False)
        configured = configure_gpu_texture_actor(self.current_mesh_actor, options, prepared.value.bounds)
        if not configured.is_success:
            self._recover_failed_gpu_preview(configured.error)
            return
        self.selection_controller.selected_face_indices = set(self._texture_apply_selected_faces)
        self._texture_gpu_preview_key = key
        self._texture_gpu_preview_faces = set(selected_faces)
        self._texture_gpu_preview_mask_rings = rings
        self.plotter.render()

    def _recover_failed_gpu_preview(self, error: str) -> None:
        """Restore source geometry and continue through the safe CPU preview path."""
        selected = set(getattr(self, "_texture_apply_selected_faces", set()))
        source = self.texture_preview_source_mesh.copy(deep=True)
        self._replace_texture_preview_mesh(source, selected, show_selection=False)
        self.status.setText(f"GPU preview unavailable; using CPU preview: {error}")
        self._start_async_texture_preview(selected)
