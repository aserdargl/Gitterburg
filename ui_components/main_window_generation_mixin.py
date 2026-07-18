import numpy as np
from PySide6.QtCore import QThread, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from services.generation_request import GenerationRequest
from services.generation_request_builder import GenerationRequestBuildInput
from services.generation_dispatcher import GenerationDispatchAction
from services.acceleration_warning_state import pop_rust_acceleration_warning
from services.performance_runtime import settings_for_profile
from services.render_result import RenderResult
from services.model_service_constants import PHYSICAL_THICKNESS_PROFILE_KEY
from services.worker_messages import GENERATION_CANCELLED_MESSAGE
from ui_components.generation_status_formatter import GenerationStatusInput

from constants import (
    GENERATION_MESH_DISPLAY_FAILURE_PREFIX,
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
    PREVIEW_LABEL,
    REGION_GENERATION_ERROR_HEADLINE,
    REGION_GENERATION_ERROR_MODE,
    REGION_GENERATION_MODES,
    TURKISH_GENERATION_ERROR_HEADLINE_TEMPLATE,
    TURKISH_GENERATION_ERROR_TITLE,
)
from ui_components.message_dialogs import show_info_box, show_warning_box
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
from ui_components.button_styles import solid_phase_toggle_button_style
from services.printability_constants import (
    TRAP_ANALYSIS_DIALOG_TITLE,
    TRAP_ANALYSIS_FOUND_TEMPLATE,
    TRAP_ANALYSIS_MAX_DETAIL_ITEMS,
    TRAP_ANALYSIS_NO_MODEL_MESSAGE,
    TRAP_ANALYSIS_NO_TRAPS_MESSAGE,
    TRAP_ANALYSIS_OVERLAY_ALPHA,
    TRAP_ANALYSIS_OVERLAY_COLOR,
)
from services.printability_trap_analysis import TrapAnalysisReport, analyze_trapped_material
from services.mesh_workspace import prepare_solid_mesh
from services.solid_phase_mesh_quality_constants import (
    SOLID_PHASE_NO_MODEL_MESSAGE,
)

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
APP_VERSION = "1.0"
try:
    from app_version import APP_VERSION
except ImportError:
    pass

class MainWindowGenerationMixin:
        def register_live_preview_widget(self, widget, mode: str) -> None:
            def schedule():
                self.schedule_live_preview(mode)

            self.live_preview_signal_binder.connect(widget, schedule)
            if hasattr(self, "_bind_left_panel_state_save_widget"):
                self._bind_left_panel_state_save_widget(widget)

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
            return None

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

        def apply_solid_phase_to_current_model(self) -> None:
            """Prepare a tetrahedral solid mesh from the generated signed field."""
            if self.current_model is None:
                self.status.setText(SOLID_PHASE_NO_MODEL_MESSAGE)
                self._set_solid_phase_button_state(False)
                return
            mesh_result = self._ensure_current_mesh_for_solid_phase()
            if not mesh_result.viewport_available:
                self.status.setText(str(mesh_result.error))
                self._set_solid_phase_button_state(False)
                return
            result = prepare_solid_mesh(self.current_mesh, self.current_model)
            if not result.ok:
                self.status.setText(result.message)
                self._set_solid_phase_button_state(False)
                return
            self.current_solid_mesh = result.solid_mesh
            self._refresh_solid_mesh_workspace_summary(result.stats)
            self.status.setText(result.message)
            self._set_solid_phase_button_state(True)
            self.apply_render_settings(reset_camera=False)

        def _ensure_current_mesh_for_solid_phase(self) -> RenderResult:
            """Build the current PyVista surface mesh when Solid is clicked first."""
            if getattr(self, "current_mesh", None) is not None:
                return RenderResult.available()
            return self._prepare_current_mesh_for_render()

        def _refresh_solid_mesh_workspace_summary(self, stats) -> None:
            """Refresh Mesh workspace labels when the page has been created."""
            builder = getattr(self, "page_builder", None)
            refresh = getattr(builder, "_refresh_mesh_workspace_summary", None)
            if refresh is not None:
                refresh(solid_stats=stats)

        def _on_solid_phase_button_toggled(self, checked: bool) -> None:
            """Apply Solid material when a Solid button is enabled."""
            if checked:
                self._sync_solid_phase_button_style(True)
                self.apply_solid_phase_to_current_model()
                return
            self.current_solid_mesh = None
            self._sync_solid_phase_button_style(False)
            self.apply_render_settings(reset_camera=False)

        def _set_solid_phase_button_state(self, active: bool) -> None:
            """Set Solid buttons without recursively applying material."""
            for button in self._solid_phase_control_buttons():
                button.blockSignals(True)
                button.setChecked(bool(active))
                button.blockSignals(False)
            self._sync_solid_phase_button_style(bool(active))

        def _sync_solid_phase_button_style(self, active: bool) -> None:
            """Refresh Solid button styles and strikeout state."""
            for button in self._solid_phase_control_buttons():
                button.setStyleSheet(solid_phase_toggle_button_style(active))
            self._set_solid_phase_button_strikeout(not active)

        def _set_solid_phase_button_strikeout(self, enabled: bool) -> None:
            """Toggle strikeout text on Solid buttons."""
            for button in self._solid_phase_control_buttons():
                font = button.font()
                font.setStrikeOut(bool(enabled))
                button.setFont(font)

        def _solid_phase_control_buttons(self) -> list:
            """Return every Solid button, including the legacy single-button alias."""
            buttons = list(getattr(self, "solid_phase_buttons", []) or [])
            legacy = getattr(self, "sticky_solid_phase_btn", None)
            if legacy is not None and all(button is not legacy for button in buttons):
                buttons.append(legacy)
            return buttons

        def _build_pyvista_mesh(self, model) -> None:
            import pyvista as pv

            verts = np.asarray(model.vertices, dtype=float)
            padding = np.full((len(model.faces), 1), 3)
            faces_pv = np.hstack([padding, model.faces]).flatten()
            self.current_mesh = pv.PolyData(verts, faces_pv)
            self.current_solid_mesh = None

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
            if decision.should_render:
                self._schedule_scalar_overlay_render()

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
            if getattr(self, "_scalar_overlay_render_pending", False):
                return
            self._scalar_overlay_render_pending = True
            self.status.setText("Preparing scalar view...")
            QApplication.processEvents()

            def render_later() -> None:
                self._scalar_overlay_render_pending = False
                self.apply_render_settings(reset_camera=False)
                self._set_scalar_overlay_status()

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

        def run_trap_analysis(self) -> None:
            """Run resin/powder trap analysis on the current final mesh."""
            model = getattr(self, "current_model", None)
            if model is None:
                show_warning_box(self, TRAP_ANALYSIS_DIALOG_TITLE, TRAP_ANALYSIS_NO_MODEL_MESSAGE)
                return
            self.status.setText("Running trap analysis...")
            QApplication.processEvents()
            result = analyze_trapped_material(model.vertices, model.faces)
            if not result.is_success:
                show_warning_box(self, TRAP_ANALYSIS_DIALOG_TITLE, result.error or "Trap analysis failed.")
                return
            self._show_trap_overlay(result.value)
            self._show_trap_analysis_report(result.value)

        def _show_trap_analysis_report(self, report: TrapAnalysisReport) -> None:
            message = self._trap_analysis_message(report)
            details = self._trap_analysis_details(report)
            self.status.setText(message)
            show_info_box(self, TRAP_ANALYSIS_DIALOG_TITLE, message, report.warning, details)

        def _trap_analysis_message(self, report: TrapAnalysisReport) -> str:
            if not report.cavities:
                return TRAP_ANALYSIS_NO_TRAPS_MESSAGE
            return TRAP_ANALYSIS_FOUND_TEMPLATE.format(
                count=len(report.cavities),
                volume=report.total_volume_mm3,
            )

        def _trap_analysis_details(self, report: TrapAnalysisReport) -> str:
            lines = [f"Voxel size: {report.voxel_size_mm:.3f} mm", f"Watertight: {report.is_watertight}"]
            lines.extend(self._trap_analysis_cavity_lines(report))
            return "\n".join(lines)

        def _trap_analysis_cavity_lines(self, report: TrapAnalysisReport) -> list[str]:
            return [
                self._trap_analysis_cavity_line(index, cavity)
                for index, cavity in enumerate(report.cavities[:TRAP_ANALYSIS_MAX_DETAIL_ITEMS], start=1)
            ]

        def _trap_analysis_cavity_line(self, index: int, cavity) -> str:
            x, y, z = cavity.center_mm
            return f"Cavity {index}: {cavity.volume_mm3:.2f} mm^3 at ({x:.2f}, {y:.2f}, {z:.2f})"

        def _show_trap_overlay(self, report: TrapAnalysisReport) -> None:
            self._clear_trap_overlay()
            if report.overlay_mesh is None or getattr(self, "plotter", None) is None:
                return
            try:
                self._add_trap_overlay_actor(report)
            except Exception:
                self.current_trap_overlay_actor = None

        def _add_trap_overlay_actor(self, report: TrapAnalysisReport) -> None:
            import pyvista as pv
            import vedo

            mesh = self._trap_overlay_polydata(report.overlay_mesh, pv)
            actor_mesh = vedo.Mesh(mesh, c=TRAP_ANALYSIS_OVERLAY_COLOR, alpha=TRAP_ANALYSIS_OVERLAY_ALPHA)
            actor_mesh.lighting("off")
            self.plotter.add(actor_mesh)
            self.current_trap_overlay_actor = actor_mesh.actor
            self.plotter.render()
            self._refresh_embedded_preview()

        def _trap_overlay_polydata(self, overlay_mesh, pv):
            padding = np.full((len(overlay_mesh.faces), 1), 3)
            faces = np.hstack((padding, overlay_mesh.faces)).ravel()
            return pv.PolyData(overlay_mesh.vertices, faces)

        def _clear_trap_overlay(self) -> None:
            actor = getattr(self, "current_trap_overlay_actor", None)
            renderer = getattr(getattr(self, "plotter", None), "renderer", None)
            if actor is not None and renderer is not None:
                try:
                    renderer.RemoveActor(actor)
                except Exception:
                    pass
            self.current_trap_overlay_actor = None

        def _render_current_model(self, mode: str, preview: bool) -> None:
            self._stop_generation_progress_updates()
            result = self._try_render_current_model(mode, preview)
            self._set_generation_status_text(mode, preview, result.viewport_available)
            if not result.viewport_available and result.error:
                self.status.setToolTip(result.error)

        def _stop_generation_progress_updates(self) -> None:
            if hasattr(self, "_progress_timer"):
                self._progress_timer.stop()

        def _try_render_current_model(self, mode: str, preview: bool) -> RenderResult:
            had_existing_mesh = self._current_mesh_exists()
            mesh_result = self._prepare_current_mesh_for_render()
            if not mesh_result.viewport_available:
                return mesh_result
            viewport_result = self._prepare_viewport_for_current_model(mode)
            if not viewport_result.viewport_available:
                return viewport_result
            return self._apply_current_model_render(mode, preview, had_existing_mesh)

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

        def _apply_current_model_render(self, mode: str, preview: bool, had_existing_mesh: bool) -> RenderResult:
            render_result = self._apply_current_render_settings(
                self._reset_camera_for_current_render(mode, preview, had_existing_mesh)
            )
            if not render_result.viewport_available:
                return render_result
            self._finish_successful_model_render(mode)
            return RenderResult.available()

        def _reset_camera_for_current_render(self, mode: str, preview: bool, had_existing_mesh: bool) -> bool:
            return (not had_existing_mesh) or (preview and mode in self._live_preview_reset_pending)

        def _finish_successful_model_render(self, mode: str) -> None:
            self._live_preview_reset_pending.discard(mode)
            self.preview_hint.hide()

        def _current_mesh_exists(self) -> bool:
            return self.current_mesh is not None

        def _prepare_current_mesh_for_render(self) -> RenderResult:
            try:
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
            input_key = f"{mode}_custom_enabled"
            return input_key in self.inputs and self.inputs[input_key].isChecked()

        def _next_generation_id(self) -> int:
            self._generation_counter += 1
            return self._generation_counter

        def _prepare_generation_request(self, mode: str, preview: bool, negative: bool = False) -> GenerationRequest | None:
            if mode == REGION_GENERATION_ERROR_MODE:
                self.page_builder._region_studio_generate(preview=preview)
                return None
            values = self._collect_mode_values(mode)
            if negative:
                from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY

                values[NEGATIVE_GEOMETRY_KEY] = True
            if not self._confirm_expensive_mesh_request(mode, values, preview):
                return None
            return self.generation_request_builder.build(
                self._generation_request_build_input(mode, preview, values)
            )

        def _confirm_expensive_mesh_request(self, mode: str, values: dict, preview: bool) -> bool:
            return True

        def _generation_request_build_input(
            self, mode: str, preview: bool, values: dict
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
            )

        def _sync_model_cache_limit(self) -> None:
            cache = getattr(self, "model_cache", None)
            if cache is None or not hasattr(cache, "set_limit"):
                return
            cache.set_limit(settings_for_profile(self.performance_profile).cache_limit)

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
            thread.start()

        def _start_cached_generation_request(self, request: GenerationRequest) -> bool:
            cached_model = self.model_cache.get(request.cache_key)
            if cached_model is None:
                return False
            self.current_model = cached_model
            self._set_solid_phase_button_state(False)
            self._update_wall_layers_thickness_result(request.mode, cached_model)
            self._render_current_model(request.mode, request.preview)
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
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            thread.finished.connect(worker.deleteLater)
            thread.finished.connect(thread.deleteLater)
            thread.finished.connect(self._handle_generation_thread_finished)

        def _handle_generation_finished(self, generation_id: int, mode: str, preview: bool, cache_key: str, model) -> None:
            if self.generation_lifecycle.should_ignore_result(generation_id):
                return
            self.model_cache.store(cache_key, model)
            if preview and self.generation_lifecycle.has_pending_request():
                return
            self.current_model = model
            self._set_solid_phase_button_state(False)
            self._update_wall_layers_thickness_result(mode, model)
            self._render_current_model(mode, preview)
            self._show_rust_acceleration_warning()

        def _update_wall_layers_thickness_result(self, mode: str, model) -> None:
            """Show density-derived physical thickness below the Wall Layers density control."""
            label = getattr(self, "wall_layers_generated_thickness_result", None)
            toggle = self.inputs.get("Wall Layers_thickness_control_mode")
            if mode != "Wall Layers" or label is None or toggle is None or not toggle.isChecked():
                return
            thickness = float(model.profile.get(PHYSICAL_THICKNESS_PROFILE_KEY, 0.0) or 0.0)
            label.setText(f"Generated Thickness: {thickness:.3g} mm")

        def _show_rust_acceleration_warning(self) -> None:
            warning = pop_rust_acceleration_warning()
            if not warning:
                return
            self.status.setText(f"Rust Acceleration warning: {warning}")
            show_warning_box(self, "Rust Acceleration", warning)

        def _handle_generation_failed(self, generation_id: int, mode: str, preview: bool, error: str) -> None:
            if self.generation_lifecycle.should_ignore_result(generation_id):
                return
            reason, _details = self._split_error_message(error)
            if self._handle_cancelled_generation(reason):
                return
            self._report_generation_failure(mode, preview, error)

        def _handle_cancelled_generation(self, reason: str) -> bool:
            if reason != GENERATION_CANCELLED_MESSAGE:
                return False
            self.status.setText(reason)
            return True

        def _report_generation_failure(self, mode: str, preview: bool, error: str) -> None:
            label = PREVIEW_LABEL if preview else self.mode_titles[mode]
            window_title, headline = self._generation_error_labels(label)
            self._report_error(
                self.tr("error").format(mode=label, error="{reason}"),
                window_title,
                headline,
                error,
            )

        def _handle_generation_thread_finished(self) -> None:
            completion = self.generation_lifecycle.finish_thread()
            if completion.next_request is not None:
                self._start_generation_request(completion.next_request)
            else:
                if hasattr(self, '_progress_timer'):
                    self._progress_timer.stop()
                if hasattr(self, 'spinner'):
                    if completion.was_cancelling:
                        self.spinner.hide()
                    else:
                        self.spinner.setValue(100)
                        QTimer.singleShot(800, self.spinner.hide)

        def cancel_active_generation(self, clear_pending: bool = True) -> bool:
            cancellation = self.generation_lifecycle.cancel(clear_pending)
            if cancellation is None:
                return False

            label = self.mode_titles.get(cancellation.mode, cancellation.mode)
            self.status.setText(GENERATION_STATUS_CANCELLING_TEMPLATE.format(title=label))
            if hasattr(self, "_progress_timer"):
                self._progress_timer.stop()
            if hasattr(self, "spinner"):
                self.spinner.hide()
            return True

        def run_generator(self, mode: str, preview: bool = False, negative: bool | None = None) -> None:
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
                self._begin_generation_request_feedback(request)
                self._dispatch_generation_request(request)
            except Exception as exc:
                self._handle_generation_start_error(mode, exc)

        def _negative_generation_enabled(self, mode: str) -> bool:
            toggles = getattr(self, "negative_generation_buttons", {})
            toggle = toggles.get(mode)
            return bool(toggle is not None and toggle.isChecked())

        def _try_run_region_generation(self, mode: str, preview: bool, negative: bool = False) -> bool:
            if mode not in REGION_GENERATION_MODES:
                return False
            try:
                if hasattr(self, "_prepare_cad_region_generation"):
                    self._prepare_cad_region_generation(mode)
                self._run_region_generation(preview, negative)
            except Exception as exc:
                self._report_error(
                    self.tr("error").format(mode=REGION_GENERATION_ERROR_MODE, error="{reason}"),
                    GENERATION_ERROR_TITLE,
                    REGION_GENERATION_ERROR_HEADLINE,
                    exc,
                )
            return True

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
            if request.preview:
                self.status.setText(GENERATION_PREVIEW_UPDATING_STATUS_TEMPLATE.format(title=title))
                return
            self.status.setText(self.tr("status_generating").format(mode=title))

        def _show_generation_spinner(self) -> None:
            if not hasattr(self, 'spinner'):
                return
            self.spinner.setValue(0)
            self.spinner.show()
            if hasattr(self, '_progress_timer'):
                self._progress_timer.start(100)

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

        def _handle_generation_start_error(self, mode: str, error: Exception) -> None:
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
