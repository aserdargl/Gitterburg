"""Non-blocking orchestration for large Texture previews."""

from __future__ import annotations

from PySide6.QtCore import QTimer

from services.texture.processing_constants import TEXTURE_PREVIEW_MAX_FACES, TEXTURE_PREVIEW_TASK_ID
from services.texture.preview_task import build_texture_preview_task
from ui_components.texture_studio_constants import TEXTURE_LIVE_INPUT_KEY


TEXTURE_PREVIEW_DEBOUNCE_MS = 100


class TexturePreviewAsyncMixin:
    """Keep expensive preview proxy generation outside the UI thread."""

    def preview_texture_operation(self, *_args) -> None:
        """Preview the active Texture purpose without committing geometry."""
        timer = getattr(self, "_texture_preview_debounce", None)
        if timer is not None:
            timer.stop()
        self._preview_texture_displacement()

    def set_texture_live_preview_enabled(self, enabled: bool) -> None:
        """Render immediately when automatic Texture preview is enabled."""
        if enabled:
            timer = getattr(self, "_texture_preview_debounce", None)
            if timer is not None:
                timer.stop()
            self._preview_texture_displacement()
        else:
            timer = getattr(self, "_texture_preview_debounce", None)
            if timer is not None:
                timer.stop()
            self.cancel_background_key(TEXTURE_PREVIEW_TASK_ID)

    def schedule_texture_preview(self, *_args) -> None:
        """Render a Texture control change when Live preview is enabled."""
        if self.current_mode != "Texture Studio":
            return
        toggle = self.inputs.get(TEXTURE_LIVE_INPUT_KEY)
        if toggle is not None and not toggle.isChecked():
            return
        self.cancel_background_key(TEXTURE_PREVIEW_TASK_ID)
        timer = getattr(self, "_texture_preview_debounce", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(TEXTURE_PREVIEW_DEBOUNCE_MS)
            timer.timeout.connect(self._preview_texture_displacement)
            self._texture_preview_debounce = timer
        timer.start()

    def _capture_texture_preview_source(self, selected_indices) -> None:
        """Keep a cheap immutable-by-contract source for reversible previews."""
        self.texture_preview_source_mesh = self.current_mesh.copy(deep=False)
        self._texture_apply_selected_faces = set(selected_indices)

    def _start_async_texture_preview(self, selected_faces) -> None:
        """Start or coalesce one large-mesh preview request."""
        self._texture_preview_pending = False
        key = id(self.texture_preview_source_mesh), tuple(sorted(selected_faces))
        task = self._build_texture_preview_task(selected_faces, key)
        self._texture_preview_running_key = key
        self.submit_background(
            TEXTURE_PREVIEW_TASK_ID, task, self._finish_async_texture_preview,
            status="Preparing texture preview...",
        )

    def _build_texture_preview_task(self, selected_faces, key):
        """Snapshot inputs and return one worker callable."""
        cached = getattr(self, "_texture_async_proxy_cache", None)
        proxy_payload, proxy_faces = (cached[1], cached[2]) if cached is not None and cached[0] == key else (None, None)
        source = None if proxy_payload is not None else self.texture_preview_source_mesh.copy(deep=False)
        payload_builder = self._texture_mesh_payload
        operation = self._selected_texture_operation()
        options = self._texture_preview_options(operation)
        def prepare():
            payload = None if source is None else payload_builder(source)
            return build_texture_preview_task(
                payload, selected_faces, operation, options, TEXTURE_PREVIEW_MAX_FACES, proxy_payload, proxy_faces,
            )
        return prepare

    def _texture_preview_options(self, operation: str) -> dict:
        """Snapshot the latest UI values before entering the worker."""
        return self._texture_equation_options() if operation == "equation" else self._texture_displacement_options()

    def _finish_async_texture_preview(self, result) -> None:
        """Render only the latest requested effect and coalesce stale work."""
        if not self._texture_preview_task_is_current():
            return
        if result.is_success:
            value = result.value
            self._cache_texture_preview_proxy(value)
        if result.is_success and not getattr(self, "_texture_preview_pending", False):
            mesh = self._texture_mesh_from_payload(value.preview_payload)
            self._show_texture_preview_overlay(
                mesh,
                set(value.selected_faces),
                highlight_processed_surface=True,
            )
        if getattr(self, "_texture_preview_pending", False):
            self._texture_preview_pending = False
            faces = set(self._texture_preview_pending_faces)
            QTimer.singleShot(0, lambda: self._start_async_texture_preview(faces))
        elif not result.is_success:
            self.status.setText(f"Texture preview failed: {result.error}")

    def _cache_texture_preview_proxy(self, value) -> None:
        """Reuse the worker-built proxy for later effect clicks."""
        self._texture_async_proxy_cache = (
            self._texture_preview_running_key, value.proxy_payload, value.proxy_selected_faces
        )

    def _texture_preview_task_is_current(self) -> bool:
        """Reject a worker result after its reversible source was discarded."""
        source = self.texture_preview_source_mesh
        selected = tuple(sorted(getattr(self, "_texture_apply_selected_faces", set())))
        return source is not None and self._texture_preview_running_key == (id(source), selected)
