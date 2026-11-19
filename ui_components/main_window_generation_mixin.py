import numpy as np
from time import perf_counter
from services.generation_display_timing import current_display_timing, display_step, observe_display_render
from ui_components.generation_display_profiling import profile_generation_display
from collections.abc import Callable
from PySide6.QtCore import QThread, QTimer, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from services.generation_request import GenerationRequest
from services.generation_request_builder import GenerationRequestBuildInput
from services.existing_hybrid_source_constants import (
    EXISTING_HYBRID_SOURCE_FINGERPRINT_KEY,
    EXISTING_HYBRID_SOURCE_KEY,
)
from services.generation_dispatcher import GenerationDispatchAction
from services.feature_render_memory import FeatureRenderSnapshot
from services.mesh_auto_policy import with_auto_mesh_resolution
from services.model_mesh_parts import (
    iter_model_mesh_parts,
    materialize_model_mesh,
    model_uses_mesh_chunks,
)
from services.mesh_auto_spacing_constants import (
    AUTO_MESH_ACTIVE_KEY,
    AUTO_MESH_ESTIMATED_POINTS_KEY,
    AUTO_MESH_WARNING_TEMPLATE,
)
from core.acceleration_warning_state import pop_rust_acceleration_warning
from services.performance_runtime import settings_for_profile
from services.render_result import RenderResult
from services.model_value_validator import validate_model_values
from services.mesh_representation import (
    MESH_REPRESENTATION_KEY,
    TETRAHEDRAL_VOLUME,
    normalized_mesh_representation,
)
from services.tetra_interior_policy import (
    ADAPTIVE_TETRA_INTERIOR_KEY,
    DEFAULT_ADAPTIVE_TETRA_INTERIOR,
)
from services.structure_equation_choice import is_equation_structure
from services.worker_messages import GENERATION_CANCELLED_MESSAGE
from ui_components.generation_status_formatter import GenerationStatusInput

from constants import (
    GENERATION_MESH_DISPLAY_FAILURE_PREFIX,
    MESH_EXPENSIVE_WARNING_POINT_THRESHOLD,
    PREVIEW_MODEL_CACHE_LIMIT_BYTES,
    GENERATION_VIEWPORT_RENDER_FAILURE_PREFIX,
    GENERATION_VIEWPORT_UNAVAILABLE_MESSAGE,
)
from localization import UI_LABELS
from mode_catalog import NON_GENERATIVE_MODES
from ui_components.live_preview_policy import (
    LivePreviewScheduleDecision,
    LivePreviewScheduleInput,
)
from ui_components.main_window_generation_constants import (
    GENERATION_ERROR_HEADLINE_TEMPLATE,
    GENERATION_ERROR_TITLE,
    GENERATION_PLACEHOLDER_STATUS_TEMPLATE,
    GENERATION_PREVIEW_SKIPPED_STATUS_TEMPLATE,
    GENERATION_PREVIEW_UPDATING_STATUS_TEMPLATE,
    GENERATION_STATUS_CANCELLING_TEMPLATE,
    GENERATION_PROGRESS_COMPLETE_TEXT,
    GENERATION_PROGRESS_FORMAT,
    GENERATION_PROGRESS_HIDE_DELAY_MS,
    GENERATION_PROGRESS_POLL_INTERVAL_MS,
    GENERATION_PROGRESS_START_TEXT,
    GENERATION_VIEWPORT_BUILD_STAGE,
    GENERATION_VIEWPORT_PREPARE_STAGE,
    GENERATION_VIEWPORT_RENDER_STAGE,
    REGION_GENERATION_ERROR_HEADLINE,
    REGION_GENERATION_ERROR_MODE,
    REGION_GENERATION_MODES,
    RUST_ACCELERATION_NOTIFICATION_TEMPLATE,
    TURKISH_GENERATION_ERROR_HEADLINE_TEMPLATE,
    TURKISH_GENERATION_ERROR_TITLE,
)
from ui_components.status_notification_model import StatusSeverity
from ui_components.scalar_overlay_policy import (
    ScalarButtonState,
    ScalarOverlayButtonInput,
    ScalarOverlayModeInput,
)
from ui_components.scalar_overlay_policy_constants import (
    SCALAR_OVERLAY_MODE_CSA,
    SCALAR_OVERLAY_MODE_FIELD,
    SCALAR_OVERLAY_MODE_GRADIENT,
)
from services.generation_progress_constants import (
    GENERATION_PROGRESS_COMPLETE_PERCENT,
    GENERATION_PROGRESS_RENDER_PERCENT,
    GENERATION_PROGRESS_START_PERCENT,
    GENERATION_PROGRESS_VIEWPORT_BUILD_PERCENT,
)
from services.product_action_queue import REGION_PRODUCT_CACHE_KEY
from services.responsiveness_constants import (
    SCALAR_OVERLAY_STATUS,
    SCALAR_OVERLAY_TASK_ID,
)
from services.ui_performance_constants import (
    UI_ACTION_SCALAR_OVERLAY,
    UI_STEP_RENDER_SCENE_REBUILT,
    UI_STEP_SCALAR_ACTORS_UPDATED,
    UI_STEP_SCALAR_PREPARATION_COMPLETED,
    UI_STEP_SCALAR_PREPARATION_STARTED,
    UI_STEP_SCALAR_STATE_UPDATED,
)
from services.ui_performance_log import begin_ui_performance, finish_ui_performance

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
from app_version_fallback import APP_VERSION

class MainWindowGenerationMixin:
        def register_live_preview_widget(self, widget, mode: str) -> None:
            """Connect one input to preview scheduling and contextual validation."""
            def schedule():
                self._track_live_preview_input(mode, widget)
                self.schedule_live_preview(mode)

            self.live_preview_signal_binder.connect(widget, schedule)
            if hasattr(self, "_bind_left_panel_state_save_widget"):
                self._bind_left_panel_state_save_widget(widget)

        def _track_live_preview_input(self, mode: str, widget) -> None:
            toggle = self.inputs.get(self.live_preview_policy.toggle_key(mode))
            if toggle is None or not toggle.isChecked():
                self.live_input_validation_controller.clear(mode)
                return
            if widget is not toggle:
                self.live_input_validation_controller.track(mode, widget)

        def schedule_slider_preview(self, mode: str) -> None:
            if self.current_mode != mode:
                return
            self.slider_preview_mode = mode
            self.slider_preview_timer.start()

        def _run_slider_preview(self) -> None:
            mode = self.slider_preview_mode
            if not mode:
                return
            self.run_generator(mode, preview=True)

        def schedule_live_preview(self, mode: str) -> None:
            toggle = self.inputs.get(self.live_preview_policy.toggle_key(mode))
            if toggle is None or not toggle.isChecked():
                self.live_input_validation_controller.clear(mode)
            decision = self.live_preview_policy.schedule(
                self._live_preview_schedule_input(mode, toggle)
            )
            self._apply_live_preview_decision(mode, decision)

        def _live_preview_schedule_input(self, mode: str, toggle) -> LivePreviewScheduleInput:
            return LivePreviewScheduleInput(
                mode=mode,
                current_mode=self.current_mode,
                live_preview_enabled=bool(toggle and toggle.isChecked()),
                sender_is_toggle=self.sender() is toggle,
                visual_preview_active=self.visual_preview_active,
                current_model_exists=self.current_model is not None,
            )

        def _apply_live_preview_decision(
            self, mode: str, decision: LivePreviewScheduleDecision
        ) -> None:
            if decision.should_discard_reset:
                self._live_preview_reset_pending.discard(mode)
            if decision.should_hide_visual_preview:
                self._hide_visual_preview()
            if decision.should_show_preview_hint:
                self.preview_hint.show()
            if decision.should_mark_reset_pending:
                self._live_preview_reset_pending.add(mode)
            if decision.next_live_preview_mode is not None:
                self.live_preview_mode = decision.next_live_preview_mode
            if decision.should_start_timer:
                self.live_preview_timer.start()

        def _run_live_preview(self) -> None:
            mode = self.live_preview_mode
            if not mode:
                return
            self._live_preview_lightweight_active = True
            try:
                self.run_generator(mode, preview=True)
            finally:
                self._live_preview_lightweight_active = False

        def _sequential_structure_color(self, widget: dict, index: int) -> str:
            default_colors = ["#E53935", "#1E88E5", "#43A047", "#FDD835", "#8E24AA", "#FB8C00", "#00ACC1", "#3949AB"]
            chip = widget.get("color_chip") if isinstance(widget, dict) else None
            if chip is not None:
                value = chip.property("structure_color")
                if isinstance(value, str) and value:
                    return value
            if isinstance(widget, dict):
                value = widget.get("color")
                if isinstance(value, str) and value:
                    return value
            return default_colors[index % len(default_colors)]

        def _mesh_points_for_run(self, values: dict, preview: bool, mode: str | None = None) -> int | None:
            return None

        def _point_budget_for_run(self, preview: bool, mode: str | None = None) -> int | None:
            if not preview:
                return None
            if self._live_preview_lightweight_active:
                return self.live_preview_point_budget
            return self.preview_point_budget

        def _hide_visual_preview(self) -> None:
            self.visual_preview_active = False
            if hasattr(self, "preview_image_label"):
                self.preview_image_label.clear()
                self.preview_image_label.hide()
            preview_widget = getattr(self, "preview_vtk_widget", None)
            if preview_widget is not None:
                preview_widget.show()
            self._update_gradient_button_state()

        def _show_visual_preview(self, pixmap: QPixmap, caption: str) -> None:
            if hasattr(self, "preview_image_label"):
                self.preview_image_label.setPixmap(pixmap)
                self.preview_image_label.show()
            preview_widget = getattr(self, "preview_vtk_widget", None)
            if preview_widget is not None:
                preview_widget.hide()
            self.visual_preview_active = True
            self.preview_hint.setText(caption)
            self.preview_hint.show()
            self._update_gradient_button_state()

        @display_step("display_mesh_build_seconds")
        def _build_pyvista_mesh(self, model, allow_periodic=True) -> None:
            import pyvista as pv
            from services.periodic_display_policy import periodic_render_allowed, periodic_display_for_model

            display = periodic_display_for_model(model)
            self._periodic_bounds_only = bool(allow_periodic and display is not None and periodic_render_allowed(self))
            if self._periodic_bounds_only:
                self.current_mesh_parts = []
                self.current_mesh = pv.Box(bounds=display.bounds)
                self.current_solid_mesh = None
                return

            from services.bounded_mesh_display import iter_display_mesh_parts

            display_parts = iter_display_mesh_parts(model)
            self.current_mesh_parts = [
                self._pyvista_mesh_part(part, pv)
                for part in display_parts
            ]
            self.current_mesh = self.current_mesh_parts[0] if self.current_mesh_parts else pv.PolyData()
            self.current_solid_mesh = getattr(model, "volume_mesh", None)

        @staticmethod
        def _pyvista_mesh_part(part, pyvista):
            return pyvista.PolyData.from_regular_faces(part.vertices, part.faces, deep=False)

        def _materialize_current_model_mesh(
            self,
            rebuild_viewport: bool = True,
        ) -> None:
            if not model_uses_mesh_chunks(self.current_model):
                return
            materialize_model_mesh(self.current_model)
            if not rebuild_viewport:
                return
            self._build_pyvista_mesh(self.current_model)

        def _on_mesh_representation_changed(self, index: int) -> None:
            combo = getattr(self, "mesh_representation_combo", None)
            if combo is None or index < 0:
                return
            self.mesh_representation = normalized_mesh_representation(
                {MESH_REPRESENTATION_KEY: combo.itemData(index)}
            )
            checkbox = getattr(self, "adaptive_tetra_interior_checkbox", None)
            if checkbox is not None:
                checkbox.setVisible(self.mesh_representation == TETRAHEDRAL_VOLUME)
            options = getattr(self, "mesh_options_button", None)
            if options is not None:
                options.setVisible(self.mesh_representation == TETRAHEDRAL_VOLUME)

        def _update_gradient_button_state(self) -> None:
            decision = self.scalar_overlay_policy.button_state(self._scalar_overlay_button_input())
            self.gradient_enabled = decision.gradient_enabled
            self.csa_enabled = decision.csa_enabled
            self.field_view_enabled = decision.field_view_enabled
            self._apply_scalar_button_state(getattr(self, "gradient_button", None), decision.gradient_button)
            self._apply_scalar_button_state(getattr(self, "csa_button", None), decision.csa_button)
            self._apply_scalar_button_state(getattr(self, "field_view_button", None), decision.field_button)

        def _scalar_overlay_button_input(self) -> ScalarOverlayButtonInput:
            return ScalarOverlayButtonInput(
                current_model_exists=self.current_model is not None,
                visual_preview_active=self.visual_preview_active,
                gradient_data_available=self._scalar_button_data_available(SCALAR_OVERLAY_MODE_GRADIENT),
                csa_data_available=self._scalar_button_data_available(SCALAR_OVERLAY_MODE_CSA),
                field_data_available=self._scalar_button_data_available(SCALAR_OVERLAY_MODE_FIELD),
                gradient_enabled=self.gradient_enabled,
                csa_enabled=self.csa_enabled,
                field_view_enabled=self.field_view_enabled,
            )

        def _scalar_button_data_available(self, mode: str) -> bool:
            model_ready = self.current_model is not None and not self.visual_preview_active
            return bool(model_ready and self._gradient_data_available(mode))

        def _apply_scalar_button_state(self, button, state: ScalarButtonState) -> None:
            if button is None:
                return
            button.blockSignals(True)
            button.setEnabled(state.is_enabled)
            button.setChecked(state.is_checked)
            tooltip = self.tr(state.tooltip) if state.translate_tooltip else state.tooltip
            button.setToolTip(tooltip)
            button.blockSignals(False)

        def toggle_gradient_overlay(self, checked: bool) -> None:
            self._set_scalar_overlay_mode(SCALAR_OVERLAY_MODE_GRADIENT if checked else None)

        def toggle_csa_overlay(self, checked: bool) -> None:
            self._set_scalar_overlay_mode(SCALAR_OVERLAY_MODE_CSA if checked else None)

        def toggle_field_view_overlay(self, checked: bool) -> None:
            self._set_scalar_overlay_mode(SCALAR_OVERLAY_MODE_FIELD if checked else None)

        def _set_scalar_overlay_mode(self, mode: str | None) -> None:
            self._begin_scalar_overlay_performance(mode)
            decision = self.scalar_overlay_policy.mode_state(self._scalar_overlay_mode_input(mode))
            self.gradient_enabled = decision.gradient_enabled
            self.csa_enabled = decision.csa_enabled
            self.field_view_enabled = decision.field_view_enabled
            self._apply_scalar_button_checked(
                getattr(self, "gradient_button", None), self.gradient_enabled, decision.gradient_button_enabled
            )
            self._apply_scalar_button_checked(
                getattr(self, "csa_button", None), self.csa_enabled, decision.csa_button_enabled
            )
            self._apply_scalar_button_checked(
                getattr(self, "field_view_button", None), self.field_view_enabled, decision.field_button_enabled
            )
            self._record_scalar_overlay_step(UI_STEP_SCALAR_STATE_UPDATED)
            if decision.should_render:
                self._schedule_scalar_overlay_render()
            else:
                self._finish_scalar_overlay_performance()

        def _begin_scalar_overlay_performance(self, mode: str | None) -> None:
            self._finish_scalar_overlay_performance()
            self._scalar_overlay_performance = begin_ui_performance(UI_ACTION_SCALAR_OVERLAY, mode or "off")

        def _record_scalar_overlay_step(self, step: str) -> None:
            session = getattr(self, "_scalar_overlay_performance", None)
            if session is not None:
                session.record_step(step)

        def _finish_scalar_overlay_performance(self, error: BaseException | None = None) -> None:
            session = getattr(self, "_scalar_overlay_performance", None)
            if session is not None:
                finish_ui_performance(session, error)
            self._scalar_overlay_performance = None

        def _scalar_overlay_mode_input(self, mode: str | None) -> ScalarOverlayModeInput:
            return ScalarOverlayModeInput(
                requested_mode=mode,
                current_model_exists=self.current_model is not None,
                gradient_data_available=self._scalar_mode_data_available(SCALAR_OVERLAY_MODE_GRADIENT),
                csa_data_available=self._scalar_mode_data_available(SCALAR_OVERLAY_MODE_CSA),
                field_data_available=self._scalar_mode_data_available(SCALAR_OVERLAY_MODE_FIELD),
            )

        def _scalar_mode_data_available(self, mode: str) -> bool:
            return bool(self.current_model is not None and self._gradient_data_available(mode))

        def _apply_scalar_button_checked(self, button, checked: bool, enabled: bool) -> None:
            if button is None:
                return
            button.blockSignals(True)
            button.setChecked(checked)
            button.setEnabled(enabled)
            button.blockSignals(False)

        def _schedule_scalar_overlay_render(self) -> None:
            mode = self._selected_scalar_overlay_mode()
            if mode and not self._scalar_overlay_cache_ready(mode):
                self._start_scalar_overlay_preparation(mode)
                return
            self._queue_scalar_overlay_render()

        def _selected_scalar_overlay_mode(self) -> str | None:
            if self.field_view_enabled:
                return SCALAR_OVERLAY_MODE_FIELD
            if self.csa_enabled:
                return SCALAR_OVERLAY_MODE_CSA
            if self.gradient_enabled:
                return SCALAR_OVERLAY_MODE_GRADIENT
            return None

        def _scalar_overlay_cache_ready(self, mode: str) -> bool:
            expected = self._scalar_overlay_batch_key(mode)
            cached = getattr(self, "_scalar_overlay_batch_cached_value", None)
            return cached is not None and getattr(self, "_scalar_overlay_batch_cached_key", None) == expected

        def _start_scalar_overlay_preparation(self, mode: str) -> None:
            model = self.current_model
            display_meshes = self._scalar_overlay_meshes()
            if model is None or not display_meshes:
                return
            self._pending_scalar_overlay_mode = mode
            self._record_scalar_overlay_step(UI_STEP_SCALAR_PREPARATION_STARTED)
            self._start_background_task(
                SCALAR_OVERLAY_TASK_ID,
                SCALAR_OVERLAY_STATUS,
                lambda: self._prepare_scalar_overlay(mode, model, display_meshes),
                self._commit_scalar_overlay_preparation,
                self._handle_scalar_overlay_preparation_failed,
            )

        def _scalar_overlay_meshes(self) -> tuple:
            parts = tuple(getattr(self, "current_mesh_parts", ()) or ())
            model = getattr(self, "current_model", None)
            if parts and getattr(model, "mesh_chunks", ()):
                return parts
            display_mesh = self._mesh_for_display()
            return (display_mesh,) if display_mesh is not None else ()

        def _scalar_overlay_batch_key(self, mode: str) -> tuple:
            return id(self.current_model), tuple(id(mesh) for mesh in self._scalar_overlay_meshes()), mode

        def _prepare_scalar_overlay(self, mode: str, model, display_meshes):
            values = self._scalar_values_for_meshes(display_meshes, mode)
            return mode, id(model), tuple(id(mesh) for mesh in display_meshes), values

        def _commit_scalar_overlay_preparation(self, result) -> None:
            mode, model_id, mesh_ids, values = result
            if (model_id, mesh_ids, mode) != self._scalar_overlay_batch_key(mode):
                self._finish_scalar_overlay_performance()
                return
            if mode != self._selected_scalar_overlay_mode():
                self._schedule_scalar_overlay_render()
                return
            self._record_scalar_overlay_step(UI_STEP_SCALAR_PREPARATION_COMPLETED)
            self._cache_scalar_overlay_batch(mode, values)
            self._queue_scalar_overlay_render()

        def _cache_scalar_overlay_batch(self, mode: str, values) -> None:
            self._scalar_overlay_batch_cached_key = self._scalar_overlay_batch_key(mode)
            self._scalar_overlay_batch_cached_value = values
            first_mesh = self._scalar_overlay_meshes()[0]
            first_values, vmin, vmax = values[0][0], values[1], values[2]
            self._scalar_field_cached_key = self._make_scalar_field_cache_key(first_mesh, mode)
            self._scalar_field_cached_value = first_values, vmin, vmax

        def _handle_scalar_overlay_preparation_failed(self, reason: str) -> None:
            self.status.setText(f"Scalar view failed: {reason}")
            self._finish_scalar_overlay_performance(RuntimeError(reason))

        def _queue_scalar_overlay_render(self) -> None:
            if getattr(self, "_scalar_overlay_render_pending", False):
                return
            self._scalar_overlay_render_pending = True
            self.status.setText("Preparing scalar view...")
            QApplication.processEvents()

            def render_later() -> None:
                self._scalar_overlay_render_pending = False
                actor_updated = self._try_update_scalar_overlay()
                if not actor_updated:
                    self.apply_render_settings(reset_camera=False)
                step = UI_STEP_SCALAR_ACTORS_UPDATED if actor_updated else UI_STEP_RENDER_SCENE_REBUILT
                self._record_scalar_overlay_step(step)
                self._set_scalar_overlay_status()
                self._finish_scalar_overlay_performance()

            QTimer.singleShot(0, render_later)

        def _set_scalar_overlay_status(self) -> None:
            if not (self.gradient_enabled or self.csa_enabled or self.field_view_enabled) or self.current_mesh is None:
                self.status.setText(self.tr("ready"))
                return
            try:
                values, vmin, vmax = self._cached_gradient_values_for_vertices(self.current_mesh)
                _field, label = self._active_scalar_field()
                label = label or "Scalar field"
                mode = self._active_scalar_overlay_label()
                if values.size and float(np.ptp(values)) <= 1e-9:
                    self.status.setText(f"{mode}: {label} is constant ({float(values[0]):.4g}); visible color change is limited.")
                else:
                    self.status.setText(f"{mode}: {label} [{float(vmin):.4g} - {float(vmax):.4g}]")
            except Exception:
                self.status.setText(self.tr("ready"))

        @display_step("viewport_pipeline_seconds")
        def _render_current_model(self, mode: str, preview: bool, *, preserve_camera: bool = False) -> None:
            timing = current_display_timing()
            if timing is not None:
                timing.phases.set("ui_result_preparation_seconds", perf_counter() - timing.ui_received_at)
            result = self._try_render_current_model(mode, preview, preserve_camera)
            if timing is not None:
                timing.viewport_available = result.viewport_available
                timing.error = result.error or ""
            self._stop_generation_progress_updates()
            self._set_generation_status_text(mode, preview, result.viewport_available)
            if not result.viewport_available and result.error:
                self.status.setToolTip(result.error)
            supports = getattr(self, "conical_supports", None)
            if supports is not None:
                supports.schedule()

        def remember_feature_render(self, route_key: str) -> None:
            """Remember the current generated render for one feature route."""
            if self.current_model is None:
                return
            snapshot = FeatureRenderSnapshot(
                model=self.current_model,
                mesh=self.current_mesh,
                mesh_parts=tuple(getattr(self, "current_mesh_parts", ()) or ()),
                solid_mesh=getattr(self, "current_solid_mesh", None),
                is_visual_preview=self.current_model_is_visual_preview,
                is_direct_geometry=self.current_model_is_direct_geometry,
                product_cache_key=self.current_product_cache_key,
            )
            self.feature_render_memory.remember(route_key, snapshot)

        def restore_feature_render(self, route_key: str, mode: str) -> bool:
            """Restore a feature's last generated render without regeneration."""
            snapshot = self.feature_render_memory.recall(route_key)
            if snapshot is None:
                return False
            self._apply_feature_render_snapshot(snapshot)
            result = self._restore_feature_viewport(mode)
            supports = getattr(self, "conical_supports", None)
            if supports is not None:
                supports.schedule()
            return result.viewport_available

        def _apply_feature_render_snapshot(self, snapshot: FeatureRenderSnapshot) -> None:
            self.current_model = snapshot.model
            self.current_mesh = snapshot.mesh
            self.current_mesh_parts = list(snapshot.mesh_parts)
            self.current_solid_mesh = snapshot.solid_mesh
            self.current_model_is_visual_preview = snapshot.is_visual_preview
            self.current_model_is_direct_geometry = snapshot.is_direct_geometry
            self.current_product_cache_key = snapshot.product_cache_key

        def _restore_feature_viewport(self, mode: str) -> RenderResult:
            result = self._prepare_viewport_for_current_model(mode)
            if result.viewport_available:
                result = self._apply_current_render_settings(reset_camera=False)
            if result.viewport_available:
                self._finish_successful_model_render(mode)
                self._set_generation_status_text(mode, self.current_model_is_visual_preview, True)
            return result

        def clear_feature_render(self) -> None:
            """Clear the shared viewport when a feature has no remembered model."""
            self.current_model = None
            self.current_mesh = None
            self.current_mesh_parts = []
            self.current_solid_mesh = None
            self.current_product_cache_key = None
            self._clear_render_scene()
            supports = getattr(self, "conical_supports", None)
            if supports is not None:
                supports.schedule()
            if hasattr(self, "preview_hint"):
                self.preview_hint.show()

        def _stop_generation_progress_updates(self) -> None:
            if hasattr(self, "_progress_timer"):
                self._progress_timer.stop()

        def _try_render_current_model(self, mode: str, preview: bool, preserve_camera: bool = False) -> RenderResult:
            had_existing_mesh = self._current_mesh_exists()
            mesh_result = self._prepare_render_mesh_with_progress()
            if not mesh_result.viewport_available:
                return mesh_result
            viewport_result = self._prepare_viewport_with_progress(mode)
            if not viewport_result.viewport_available:
                return viewport_result
            self._set_generation_ui_progress(
                GENERATION_VIEWPORT_RENDER_STAGE,
                GENERATION_PROGRESS_RENDER_PERCENT,
            )
            return self._apply_current_model_render(mode, preview, had_existing_mesh, preserve_camera)

        def _prepare_render_mesh_with_progress(self) -> RenderResult:
            self._set_generation_ui_progress(
                GENERATION_VIEWPORT_BUILD_STAGE,
                GENERATION_PROGRESS_VIEWPORT_BUILD_PERCENT,
            )
            return self._prepare_current_mesh_for_render()

        def _prepare_viewport_with_progress(self, mode: str) -> RenderResult:
            self._set_generation_ui_progress(
                GENERATION_VIEWPORT_PREPARE_STAGE,
                GENERATION_PROGRESS_VIEWPORT_BUILD_PERCENT + 1,
            )
            return self._prepare_viewport_for_current_model(mode)

        def _set_generation_ui_progress(self, stage: str, percent: int) -> None:
            if not hasattr(self, "spinner"):
                return
            self.spinner.setValue(percent)
            self.spinner.setFormat(
                GENERATION_PROGRESS_FORMAT.format(percent=percent, stage=stage)
            )
            self.status.setText(stage + "...")
            QApplication.processEvents()

        @display_step("viewport_prepare_seconds")
        def _prepare_viewport_for_current_model(self, mode: str) -> RenderResult:
            self._update_gradient_button_state()
            self._ensure_preview_viewport()
            if getattr(self, "plotter", None) is None:
                return RenderResult.unavailable(GENERATION_VIEWPORT_UNAVAILABLE_MESSAGE)
            self._sync_render_overlay_toggles(mode)
            self._hide_visual_preview()
            return RenderResult.available()

        def _ensure_preview_viewport(self) -> None:
            if getattr(self, "preview_vtk_widget", None) is None and hasattr(self, "_initialize_preview_viewport"):
                self._initialize_preview_viewport()

        def _apply_current_model_render(
            self, mode: str, preview: bool, had_existing_mesh: bool, preserve_camera: bool = False,
        ) -> RenderResult:
            if preserve_camera:
                return self._render_edited_model(mode)
            render_result = self._apply_current_render_settings(
                self._reset_camera_for_current_render(mode, preview, had_existing_mesh)
            )
            if not render_result.viewport_available:
                return render_result
            self._finish_successful_model_render(mode)
            return RenderResult.available()

        def _render_edited_model(self, mode: str) -> RenderResult:
            renderer = self.plotter.renderer
            camera = renderer.GetActiveCamera()
            saved = camera.NewInstance()
            saved.DeepCopy(camera)
            result = self._apply_current_render_settings(reset_camera=False)
            renderer.GetActiveCamera().DeepCopy(saved)
            renderer.ResetCameraClippingRange()
            if result.viewport_available:
                self._render_preview_without_camera_reset()
                self._finish_successful_model_render(mode)
            return result

        def _reset_camera_for_current_render(self, mode: str, preview: bool, had_existing_mesh: bool) -> bool:
            return bool(
                self.current_model_is_direct_geometry
                or not had_existing_mesh
                or (preview and mode in self._live_preview_reset_pending)
            )

        def _finish_successful_model_render(self, mode: str) -> None:
            self._live_preview_reset_pending.discard(mode)
            self.preview_hint.hide()
            refresh_settings = getattr(self, "_refresh_main_render_settings_target", None)
            if callable(refresh_settings):
                refresh_settings()

        def _current_mesh_exists(self) -> bool:
            return self.current_mesh is not None

        def _prepare_current_mesh_for_render(self) -> RenderResult:
            try:
                geometry = getattr(self.current_model, "beam_lattice_geometry", None)
                geometry = geometry or getattr(self.current_model, "beam_preview_geometry", None)
                if geometry is not None:
                    from ui_components.beam_preview_renderer import beam_preview_bounds_mesh

                    self.current_mesh_parts = []
                    self.current_mesh = beam_preview_bounds_mesh(geometry)
                    self.current_solid_mesh = None
                    return RenderResult.available()
                self._build_pyvista_mesh(self.current_model)
                return RenderResult.available()
            except Exception as exc:
                self.current_mesh = None
                return RenderResult.unavailable(f"{GENERATION_MESH_DISPLAY_FAILURE_PREFIX}: {exc}")

        def _sync_render_overlay_toggles(self, mode: str) -> None:
            if mode not in REGION_GENERATION_MODES:
                return
            if self.gradient_enabled and not self._gradient_data_available("gradient"):
                self.gradient_enabled = False
            if self.csa_enabled and not self._gradient_data_available("csa"):
                self.csa_enabled = False
            if self.field_view_enabled and not self._gradient_data_available("field"):
                self.field_view_enabled = False
            if not any(self._gradient_data_available(mode) for mode in ("gradient", "csa", "field")):
                self.gradient_enabled = False
                self.csa_enabled = False
                self.field_view_enabled = False

        def _apply_current_render_settings(self, reset_camera: bool) -> RenderResult:
            try:
                with observe_display_render(getattr(self, "plotter", None)):
                    self.apply_render_settings(reset_camera=reset_camera)
                return RenderResult.available()
            except Exception as exc:
                return RenderResult.unavailable(f"{GENERATION_VIEWPORT_RENDER_FAILURE_PREFIX}: {exc}")

        def _set_generation_status_text(self, mode: str, preview: bool, viewport_available: bool) -> None:
            self.status.setText(
                self.generation_status_formatter.status_text(
                    GenerationStatusInput(
                        model=self.current_model,
                        stats_format=UI_LABELS[self.current_language]["stats_format"],
                        descriptor=self._generation_status_descriptor(mode),
                        preview=preview,
                        viewport_available=viewport_available,
                        labels=UI_LABELS[self.current_language],
                        operation=mode,
                        academic_details=self._generation_academic_details(mode),
                    )
                )
            )

        def _generation_academic_details(self, mode: str) -> str:
            page = getattr(self, "page_meta", {}).get(mode, {})
            equation_box = page.get("equation_box")
            if equation_box is None:
                return ""
            return equation_box.toPlainText().strip()

        def _generation_status_descriptor(self, mode: str) -> str:
            if self._custom_generation_enabled(mode):
                return UI_LABELS[self.current_language]["custom_active"]
            return self.current_model.description

        def _custom_generation_enabled(self, mode: str) -> bool:
            selector = self.inputs.get(f"{mode}_type")
            if selector is not None:
                return is_equation_structure(selector.currentText())
            toggle = self.inputs.get(f"{mode}_custom_enabled")
            return toggle is not None and toggle.isChecked()

        def _next_generation_id(self) -> int:
            self._generation_counter += 1
            return self._generation_counter

        def _prepare_generation_request(
            self, mode: str, preview: bool, negative: bool = False, direct_geometry: bool = False
        ) -> GenerationRequest | None:
            if mode == REGION_GENERATION_ERROR_MODE:
                self.page_builder._region_studio_generate(preview=preview)
                return None
            values = self._collect_mode_values(mode)
            from services.cad_production_policy import cad_production_requested

            native_cad = cad_production_requested(values)
            if not direct_geometry and not native_cad:
                values = self._apply_auto_mesh_resolution(mode, values)
            values = self._apply_new_way_source(mode, values)
            values[MESH_REPRESENTATION_KEY] = self.mesh_representation
            checkbox = getattr(self, "adaptive_tetra_interior_checkbox", None)
            values[ADAPTIVE_TETRA_INTERIOR_KEY] = (
                checkbox.isChecked()
                if checkbox is not None
                else DEFAULT_ADAPTIVE_TETRA_INTERIOR
            )
            self._pending_auto_mesh_warning = ""
            if negative:
                from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY

                values[NEGATIVE_GEOMETRY_KEY] = True
            self._validate_live_preview_values(mode, preview, values)
            if not native_cad:
                self._remember_expensive_mesh_warning(values, preview or direct_geometry)
            from services.advanced_assembly_constants import generation_mode
            request = self.generation_request_builder.build(
                self._generation_request_build_input(generation_mode(mode, values), preview, values, direct_geometry)
            )
            from dataclasses import replace
            from ui_components.sample_naming import naming_snapshot
            return replace(request, naming_snapshot=naming_snapshot(self))

        def _apply_new_way_source(self, mode: str, values: dict) -> dict:
            if mode == "Architecture Regions":
                source = getattr(self, "assembly_sources", {}).get(self.current_main_tab)
                if source is not None and self._source_matches_first_region(source, values):
                    return self._with_existing_hybrid_source(values, source)
                return values
            if mode == "Advanced":
                return values
            if mode not in {"Gradient", "Hybrid"}:
                return values
            workbench = getattr(self, "feature_workbench", None)
            source = workbench.active_feature_source() if workbench is not None else None
            if source is None:
                return values
            if mode == "Gradient":
                return self._apply_new_way_gradient(values, source)
            result = source.apply_geometry_to(values)
            result[EXISTING_HYBRID_SOURCE_KEY] = source
            result[EXISTING_HYBRID_SOURCE_FINGERPRINT_KEY] = source.fingerprint
            result["structures"][0].update({"name": source.name, "family": "existing"})
            return result

        @staticmethod
        def _with_existing_hybrid_source(values: dict, source) -> dict:
            result = source.apply_geometry_to(values)
            result[EXISTING_HYBRID_SOURCE_KEY] = source
            result[EXISTING_HYBRID_SOURCE_FINGERPRINT_KEY] = source.fingerprint
            from services.advanced_assembly_constants import ADVANCED_ASSEMBLY_SOURCE_INDEX_KEY
            index = int(result.get(ADVANCED_ASSEMBLY_SOURCE_INDEX_KEY, 0))
            result["structures"][index].update({"name": source.name, "family": "existing"})
            return result

        @staticmethod
        def _source_matches_first_region(source, values: dict) -> bool:
            structures = values.get("structures", ())
            if not structures:
                return False
            first = structures[0]
            base = source.base_values
            for key in ("tpms", "lattice_variant", "thickness_control_mode"):
                if key in base and first.get(key) != base[key]:
                    return False
            if base.get("custom_enabled") and first.get("custom_equation") != base.get("custom_equation"):
                return False
            for key in ("cell", "density", "field_thickness"):
                if key in base and abs(float(first.get(key, 0.0)) - float(base[key])) > 1e-6:
                    return False
            return True

        @staticmethod
        def _apply_new_way_gradient(values: dict, source) -> dict:
            result = source.apply_gradient_to(values)
            result[EXISTING_HYBRID_SOURCE_FINGERPRINT_KEY] = source.fingerprint
            return result

        def _validate_live_preview_values(
            self, mode: str, preview: bool, values: dict
        ) -> None:
            if not preview:
                return
            validate_model_values(mode, values)
            self.live_input_validation_controller.clear(mode)

        def _apply_auto_mesh_resolution(self, mode: str, values: dict) -> dict:
            key = f"{mode}_mesh"
            if key not in self.inputs or not self._is_auto_mesh_enabled(key):
                return values
            dimensions = self._auto_mesh_dimensions_for_key(key)
            result = with_auto_mesh_resolution(values, dimensions, self._auto_mesh_quality())
            self._set_mesh_value_mm(key, float(result["mesh"]))
            return result

        def _remember_expensive_mesh_warning(self, values: dict, preview: bool) -> None:
            points = int(values.get(AUTO_MESH_ESTIMATED_POINTS_KEY, 0) or 0)
            if preview or not values.get(AUTO_MESH_ACTIVE_KEY):
                return
            if points <= MESH_EXPENSIVE_WARNING_POINT_THRESHOLD:
                return
            self._pending_auto_mesh_warning = self._expensive_auto_mesh_message(values, points)

        def _expensive_auto_mesh_message(self, values: dict, points: int) -> str:
            return AUTO_MESH_WARNING_TEMPLATE.format(
                points=points,
                spacing=float(values["mesh"]),
            )

        def _generation_request_build_input(
            self, mode: str, preview: bool, values: dict, direct_geometry: bool = False
        ) -> GenerationRequestBuildInput:
            self._sync_model_cache_limit()
            return GenerationRequestBuildInput(
                generation_id=self._next_generation_id(),
                mode=mode,
                values=values,
                preview=preview,
                mesh_override=self._mesh_points_for_run(values, preview, mode),
                point_budget=self._point_budget_for_run(preview, mode),
                performance_profile=self.performance_profile,
                imported_geometry=self.imported_geometry,
                direct_geometry=direct_geometry,
            )

        def _sync_model_cache_limit(self) -> None:
            cache = getattr(self, "model_cache", None)
            if cache is None or not hasattr(cache, "set_limit"):
                return
            settings = settings_for_profile(self.performance_profile)
            cache.set_limit(settings.cache_limit)
            cache.set_byte_limit(settings.cache_byte_limit)

        def _queue_generation_request(self, request: GenerationRequest) -> None:
            self.generation_lifecycle.queue(request)
            if request.preview:
                self.status.setText(f"{self.mode_titles[request.mode]} preview queued...")
            else:
                self.status.setText(f"{self.mode_titles[request.mode]} generation queued...")

        def _active_generation_is_preview(self) -> bool:
            return self.generation_lifecycle.active_generation_is_preview()

        def _resolution_status_summary(self, profile: dict) -> str:
            return self.generation_status_formatter.resolution_status_summary(profile)

        def _replace_active_preview_request(self, request: GenerationRequest) -> bool:
            if not self.generation_lifecycle.has_active_thread() or not self._active_generation_is_preview():
                return False
            self._queue_generation_request(request)
            self.cancel_active_generation(clear_pending=False)
            return True

        def _start_generation_request(self, request: GenerationRequest) -> None:
            if self._start_cached_generation_request(request):
                return

            thread, worker = self._create_generation_thread_pair(request)
            self._connect_generation_thread(thread, worker)
            controller = getattr(self, "chunked_generation", None)
            if controller is not None:
                controller.start(request)
            thread.start()

        @profile_generation_display(cached=True)
        def _start_cached_generation_request(self, request: GenerationRequest) -> bool:
            cached_model = self.model_cache.get(request.cache_key)
            if cached_model is None:
                return False
            self.current_model = cached_model
            if request.naming_snapshot:
                self._sample_naming_product = (id(cached_model), request.naming_snapshot)
                if not request.preview:
                    from ui_components.sample_naming import record_doe_snapshot
                    record_doe_snapshot(self, request.naming_snapshot)
            if request.preview:
                self.live_input_validation_controller.clear(request.mode)
            self.current_solid_mesh = None
            self._mark_current_model_kind(request.preview, request.cache_key, request.direct_geometry)
            self._render_current_model(request.mode, request.preview)
            if not request.preview and not request.direct_geometry:
                self.record_last_generated_product(request.mode)
                self._complete_product_action(request.cache_key)
            if hasattr(self, 'spinner'):
                self.spinner.hide()
            return True

        def _create_generation_thread_pair(self, request: GenerationRequest):
            thread = QThread(self)
            worker = self.worker_factory.create_generation_worker(request)
            self.generation_lifecycle.start(request, thread, worker)
            worker.moveToThread(thread)
            return thread, worker

        def _connect_generation_thread(self, thread: QThread, worker) -> None:
            thread.started.connect(worker.run)
            worker.finished.connect(self._handle_generation_finished)
            worker.failed.connect(self._handle_generation_failed)
            controller = getattr(self, "chunked_generation", None)
            if controller is not None and hasattr(worker, "mesh_chunk_ready"):
                worker.mesh_chunk_ready.connect(controller.receive_chunk, Qt.ConnectionType.QueuedConnection)
                if hasattr(worker, "enable_chunk_backpressure"):
                    worker.enable_chunk_backpressure()
                    controller.chunk_consumed.connect(worker.acknowledge_chunk, Qt.ConnectionType.DirectConnection)
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            thread.finished.connect(worker.deleteLater)
            thread.finished.connect(thread.deleteLater)
            thread.finished.connect(self._handle_generation_thread_finished)

        @profile_generation_display()
        def _handle_generation_finished(self, generation_id: int, mode: str, preview: bool, cache_key: str, model) -> None:
            if self.generation_lifecycle.should_ignore_result(generation_id):
                return
            controller = getattr(self, "chunked_generation", None)
            if controller is not None:
                controller.clear()
            request = self.generation_lifecycle.active_request
            direct_geometry = bool(request and request.direct_geometry)
            self._store_generated_model(cache_key, model, preview)
            if preview and self.generation_lifecycle.has_pending_request():
                if controller is not None:
                    controller.finish(model)
                return
            if preview:
                self.live_input_validation_controller.clear(mode)
            self.current_model = model
            if request is not None and request.naming_snapshot:
                self._sample_naming_product = (id(model), request.naming_snapshot)
                if not preview:
                    from ui_components.sample_naming import record_doe_snapshot
                    record_doe_snapshot(self, request.naming_snapshot)
            self.current_solid_mesh = None
            self._mark_current_model_kind(preview, cache_key, direct_geometry)
            if mode == "Normal" and not preview and not direct_geometry and request is not None:
                family = str(request.values.get("lattice_family", "tpms"))
                key = "lattice" if family == "lattice" else "tpms"
                sources = getattr(self, "architecture_regions_sources", {})
                sources[key] = dict(request.values)
                self.architecture_regions_sources = sources
                active = getattr(self, "architecture_regions_active", {})
                active[key] = False
                self.architecture_regions_active = active
                if self.current_main_tab == key:
                    group = self.page_meta.get("Architecture Regions", {}).get("section_titles", {}).get("regions")
                    if group is not None:
                        group.hide()
                    label = getattr(self, "architecture_regions_source_label", None)
                    if label is not None:
                        label.setText("Normal sample updated. Choose Divide Generated Sample.")
                from services.existing_hybrid_source import ExistingHybridSource
                try:
                    source = ExistingHybridSource.from_model(model, request.values, cache_key)
                except (TypeError, ValueError):
                    source = None
                assembly_sources = getattr(self, "assembly_sources", {})
                assembly_sources[key] = source
                self.assembly_sources = assembly_sources
                assembly_active = getattr(self, "assembly_source_active", {})
                assembly_active[key] = False
                self.assembly_source_active = assembly_active
            self._render_current_model(mode, preview)
            if controller is not None:
                controller.finish(model)
            if not preview and not direct_geometry:
                self.record_last_generated_product(mode)
                self._complete_product_action(cache_key)
            self._show_rust_acceleration_warning()

        def _mark_current_model_kind(
            self, preview: bool, cache_key: str, direct_geometry: bool = False
        ) -> None:
            self.current_model_is_visual_preview = preview
            self.current_model_is_direct_geometry = direct_geometry
            self.current_product_cache_key = None if preview or direct_geometry else cache_key

        def _complete_product_action(self, cache_key: str) -> None:
            callback = self.product_action_queue.take(cache_key)
            if callback is not None:
                callback()

        @display_step("cache_store_seconds")
        def _store_generated_model(self, cache_key: str, model, preview: bool) -> None:
            if preview:
                self.model_cache.store_preview(cache_key, model, PREVIEW_MODEL_CACHE_LIMIT_BYTES)
                return
            self.model_cache.store(cache_key, model)

        def _show_rust_acceleration_warning(self) -> None:
            warning = pop_rust_acceleration_warning()
            if not warning:
                return
            message = RUST_ACCELERATION_NOTIFICATION_TEMPLATE.format(warning=warning)
            self.publish_status_notification(message, StatusSeverity.ERROR)

        def _handle_generation_failed(self, generation_id: int, mode: str, preview: bool, error: str) -> None:
            request = self.generation_lifecycle.active_request
            if request is not None and request.generation_id == generation_id:
                request.display_timing.finish(request, None, False, error)
            if self.generation_lifecycle.should_ignore_result(generation_id):
                return
            controller = getattr(self, "chunked_generation", None)
            if controller is not None:
                controller.finish()
            reason, _details = self._split_error_message(error)
            if self._handle_cancelled_generation(reason):
                return
            self._cancel_failed_product_action(preview)
            self._report_generation_failure(mode, preview, error)

        def _cancel_failed_product_action(self, preview: bool) -> None:
            request = self.generation_lifecycle.active_request
            if not preview and request is not None:
                self.product_action_queue.cancel(request.cache_key)

        def _handle_cancelled_generation(self, reason: str) -> bool:
            if reason != GENERATION_CANCELLED_MESSAGE:
                return False
            self._reset_generation_progress()
            self.status.setText(reason)
            return True

        def _report_generation_failure(self, mode: str, preview: bool, error: str) -> None:
            if preview:
                self._report_live_preview_failure(mode, error)
                return
            label = self.mode_titles[mode]
            window_title, headline = self._generation_error_labels(label)
            self._report_error(
                self.tr("error").format(mode=label, error="{reason}"),
                window_title,
                headline,
                error,
            )

        def _report_live_preview_failure(self, mode: str, error: object) -> None:
            reason, _details = self._split_error_message(error)
            label = self.mode_titles.get(mode, mode)
            message = self.tr("error").format(mode=label, error=reason)
            self.publish_status_notification(message, StatusSeverity.ERROR)
            self.live_input_validation_controller.show_error(mode, reason)

        def _handle_generation_thread_finished(self) -> None:
            completion = self.generation_lifecycle.finish_thread()
            if completion.next_request is not None:
                self._start_generation_request(completion.next_request)
            else:
                if hasattr(self, '_progress_timer'):
                    self._progress_timer.stop()
                if hasattr(self, 'spinner'):
                    if completion.was_cancelling:
                        self._reset_generation_progress()
                    else:
                        self.spinner.setValue(GENERATION_PROGRESS_COMPLETE_PERCENT)
                        self.spinner.setFormat(
                            GENERATION_PROGRESS_FORMAT.format(
                                percent=GENERATION_PROGRESS_COMPLETE_PERCENT,
                                stage=GENERATION_PROGRESS_COMPLETE_TEXT,
                            )
                        )
                        QTimer.singleShot(
                            GENERATION_PROGRESS_HIDE_DELAY_MS,
                            self.spinner.hide,
                        )

        def cancel_active_generation(self, clear_pending: bool = True) -> bool:
            controller = getattr(self, "chunked_generation", None)
            if controller is not None:
                controller.finish()
            cancellation = self.generation_lifecycle.cancel(clear_pending)
            if cancellation is None:
                return False
            if clear_pending:
                self.product_action_queue.clear()

            label = self.mode_titles.get(cancellation.mode, cancellation.mode)
            self.status.setText(GENERATION_STATUS_CANCELLING_TEMPLATE.format(title=label))
            self._reset_generation_progress()
            return True

        def _reset_generation_progress(self) -> None:
            """Hide and reset progress so a cancelled percentage cannot return."""
            if hasattr(self, "_progress_timer"):
                self._progress_timer.stop()
            if not hasattr(self, "spinner"):
                return
            self.spinner.setValue(GENERATION_PROGRESS_START_PERCENT)
            self.spinner.setFormat(GENERATION_PROGRESS_FORMAT.format(
                percent=GENERATION_PROGRESS_START_PERCENT,
                stage=GENERATION_PROGRESS_START_TEXT,
            ))
            self.spinner.hide()

        def _defer_generation_until_navigation_ready(self, mode: str, action) -> bool:
            """Read inputs only after lazy construction and saved-state restoration."""
            if not getattr(self, "_navigation_page_building", False):
                return False
            self._pending_navigation_generation = (self.current_main_tab, mode, action)
            return True

        def run_generator(self, mode: str, preview: bool = False, negative: bool | None = None) -> None:
            if self._defer_generation_until_navigation_ready(
                mode, lambda: self.run_generator(mode, preview, negative)
            ):
                return
            submitted_at = perf_counter()
            if negative is None:
                negative = self._negative_generation_enabled(mode)
            if self._try_run_region_generation(mode, preview, negative):
                return
            if mode in NON_GENERATIVE_MODES:
                self.status.setText(f"{self.mode_titles[mode]} is a diagnostic workspace.")
                return
            if mode in self.placeholder_modes:
                self.status.setText(GENERATION_PLACEHOLDER_STATUS_TEMPLATE.format(title=self.mode_titles[mode]))
                return
            try:
                request = self._prepare_generation_request(mode, preview, negative)
                if not request:
                    return
                request.display_timing.started_at = submitted_at
                request.display_timing.mark("request_preparation_seconds")
                self._begin_generation_request_feedback(request)
                self._dispatch_generation_request(request)
                self._publish_pending_auto_mesh_warning()
            except Exception as exc:
                self._handle_generation_start_error(mode, exc, preview)

        def run_parametric_generator(self, mode: str) -> None:
            """Generate a mesh-free direct representation for the active model."""
            if self._defer_generation_until_navigation_ready(
                mode, lambda: self.run_parametric_generator(mode)
            ):
                return
            if mode == "Gyroid-Diamond Morphing":
                self.run_generator(mode, preview=True)
                return
            from services.cad_production_policy import cad_production_requested

            if cad_production_requested(vars(self)):
                self.run_generator(mode)
                return
            try:
                negative = self._negative_generation_enabled(mode)
                request = self._prepare_generation_request(mode, False, negative, True)
                if request is None or not self._direct_generation_supported(request):
                    return
                self._begin_generation_request_feedback(request)
                self._dispatch_generation_request(request)
            except Exception as exc:
                self._handle_generation_start_error(mode, exc)

        def _direct_generation_supported(self, request: GenerationRequest) -> bool:
            from services.preview_strategy import PreviewStrategy, resolve_preview_strategy

            supported = resolve_preview_strategy(request.mode, request.values) is PreviewStrategy.BEAM_INSTANCES
            if not supported:
                self.status.setText(
                    "Direct production currently supports complete Cuboid BCC/FCC/Octet/Cubic Strut lattices."
                )
            return supported

        def ensure_product_for_action(self, action: Callable[[], None]) -> bool:
            """Run an action now or after an exact current product is generated."""
            if self.current_mode == "Topology Optimization":
                self.status.setText("Use Topology > Export STL for the optimized result.")
                return False
            if self.current_mode in REGION_GENERATION_MODES:
                return self._generate_region_product_for_action(action)
            if self.current_mode in NON_GENERATIVE_MODES:
                return self._run_non_generative_product_action(action)
            request = self._prepare_product_request()
            if request is None:
                return False
            if self._current_product_matches(request.cache_key):
                action()
                return True
            self.product_action_queue.queue(request.cache_key, action)
            self._start_product_request(request)
            return False

        def _generate_region_product_for_action(self, action: Callable[[], None]) -> bool:
            self.product_action_queue.queue(REGION_PRODUCT_CACHE_KEY, action)
            self.page_builder._region_studio_generate(preview=False)
            return False

        def _run_non_generative_product_action(self, action: Callable[[], None]) -> bool:
            product_exists = self.current_model is not None or self.current_mesh is not None
            if product_exists and not self.current_model_is_visual_preview:
                action()
                return True
            self.status.setText("Generate or apply a product before export.")
            return False

        def _prepare_product_request(self) -> GenerationRequest | None:
            mode = self.current_mode
            if mode in self.placeholder_modes:
                self.status.setText("This workspace cannot generate an export product.")
                return None
            negative = self._negative_generation_enabled(mode)
            return self._prepare_generation_request(mode, False, negative)

        def _current_product_matches(self, cache_key: str) -> bool:
            return bool(
                self.current_model is not None
                and not self.current_model_is_visual_preview
                and self.current_product_cache_key == cache_key
            )

        def _start_product_request(self, request: GenerationRequest) -> None:
            self._begin_generation_request_feedback(request)
            self._dispatch_generation_request(request)
            self._publish_pending_auto_mesh_warning()

        def _publish_pending_auto_mesh_warning(self) -> None:
            message = getattr(self, "_pending_auto_mesh_warning", "")
            self._pending_auto_mesh_warning = ""
            if not message:
                return
            self.publish_status_notification(message, StatusSeverity.WARNING)

        def _negative_generation_enabled(self, mode: str) -> bool:
            toggles = getattr(self, "negative_generation_buttons", {})
            toggle = toggles.get(mode)
            return bool(toggle is not None and toggle.isChecked())

        def _try_run_region_generation(self, mode: str, preview: bool, negative: bool = False) -> bool:
            if mode not in REGION_GENERATION_MODES:
                return False
            try:
                self._run_region_generation(preview, negative)
            except Exception as exc:
                self._report_region_generation_failure(mode, preview, exc)
            return True

        def _report_region_generation_failure(
            self, mode: str, preview: bool, error: Exception
        ) -> None:
            if preview:
                self._report_live_preview_failure(mode, error)
                return
            self._report_error(
                self.tr("error").format(mode=REGION_GENERATION_ERROR_MODE, error="{reason}"),
                GENERATION_ERROR_TITLE,
                REGION_GENERATION_ERROR_HEADLINE,
                error,
            )

        def _run_region_generation(self, preview: bool, negative: bool) -> None:
            if not negative:
                self.page_builder._region_studio_generate(preview=preview)
                return
            from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY

            regions = self.region_studio_project.regions
            previous = [recipe.parameters.get(NEGATIVE_GEOMETRY_KEY) for recipe in regions]
            for recipe in regions:
                recipe.parameters[NEGATIVE_GEOMETRY_KEY] = True
            try:
                self.page_builder._region_studio_generate(preview=preview)
            finally:
                self._restore_region_negative_values(regions, previous)

        @staticmethod
        def _restore_region_negative_values(regions, previous) -> None:
            from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY

            for recipe, value in zip(regions, previous):
                if value is None:
                    recipe.parameters.pop(NEGATIVE_GEOMETRY_KEY, None)
                else:
                    recipe.parameters[NEGATIVE_GEOMETRY_KEY] = value

        def _begin_generation_request_feedback(self, request: GenerationRequest) -> None:
            self._set_generation_start_status(request)
            self._show_generation_spinner()
            QApplication.processEvents()

        def _set_generation_start_status(self, request: GenerationRequest) -> None:
            title = self.mode_titles[request.mode]
            if request.direct_geometry:
                self.status.setText(f"{title} | generating direct parametric geometry...")
                return
            if request.preview:
                self.status.setText(GENERATION_PREVIEW_UPDATING_STATUS_TEMPLATE.format(title=title))
                return
            self.status.setText(self.tr("status_generating").format(mode=title))

        def _show_generation_spinner(self) -> None:
            if not hasattr(self, 'spinner'):
                return
            self.spinner.setValue(0)
            self.spinner.setFormat(
                GENERATION_PROGRESS_FORMAT.format(
                    percent=GENERATION_PROGRESS_START_PERCENT,
                    stage=GENERATION_PROGRESS_START_TEXT,
                )
            )
            self.spinner.show()
            if hasattr(self, '_progress_timer'):
                self._progress_timer.start(GENERATION_PROGRESS_POLL_INTERVAL_MS)

        def _dispatch_generation_request(self, request: GenerationRequest) -> None:
            dispatch = self.generation_dispatcher.dispatch(
                request,
                self.generation_lifecycle.has_active_thread(),
                self._active_generation_is_preview(),
            )
            if dispatch.action is GenerationDispatchAction.START:
                self._start_generation_request(dispatch.request)
            elif dispatch.action is GenerationDispatchAction.REPLACE_ACTIVE_PREVIEW:
                self._replace_active_preview_request(dispatch.request)
            elif dispatch.action is GenerationDispatchAction.SKIP_PREVIEW:
                self._skip_preview_generation(dispatch.request)
            elif dispatch.action is GenerationDispatchAction.QUEUE:
                self._queue_generation_request(dispatch.request)

        def _skip_preview_generation(self, request: GenerationRequest) -> None:
            self.status.setText(
                GENERATION_PREVIEW_SKIPPED_STATUS_TEMPLATE.format(title=self.mode_titles[request.mode])
            )

        def _handle_generation_start_error(
            self, mode: str, error: Exception, preview: bool = False
        ) -> None:
            if preview:
                self._report_live_preview_failure(mode, error)
                if hasattr(self, 'spinner'):
                    self.spinner.hide()
                return
            label = self.mode_titles[mode]
            window_title, headline = self._generation_error_labels(label)
            self._report_error(
                self.tr("error").format(mode=label, error="{reason}"),
                window_title,
                headline,
                error,
            )
            if hasattr(self, 'spinner'):
                self.spinner.hide()

        def _generation_error_labels(self, label: str) -> tuple[str, str]:
            if self.current_language == "TR":
                return TURKISH_GENERATION_ERROR_TITLE, TURKISH_GENERATION_ERROR_HEADLINE_TEMPLATE.format(label=label)
            return GENERATION_ERROR_TITLE, GENERATION_ERROR_HEADLINE_TEMPLATE.format(label=label)
