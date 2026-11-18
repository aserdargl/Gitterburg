from __future__ import annotations

import logging

import copy
import json
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt, QProcess, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsScene, QGraphicsView,
    QHBoxLayout, QLabel, QPushButton,
    QWidget,
)

from ui_components.message_dialogs import show_warning_box

from constants import (
    C_BTN_GREEN,
)
from services.generated_model_npz import load_generated_model_npz
from services.product_action_queue import REGION_PRODUCT_CACHE_KEY
from services.region_project_domain import RegionProject, RegionRecipe
from services.region_project_repository import region_project_to_dict
from services.region_single_model_builder import RegionSingleModelBuildInput
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.button_styles import local_action_button_style
from ui_components.region_live_preview_constants import (
    REGION_LOCAL_GENERATE_KEY,
    REGION_LOCAL_LIVE_KEY,
)
from ui_components.region_studio_generation_constants import REGION_STUDIO_RENDER_BACKGROUND_RGB


logger = logging.getLogger(__name__)


class RegionStudioGenerationMixin:
        def _region_studio_update_live_button(self, button: QPushButton, active: bool) -> None:
            color = C_BTN_GREEN if active else "#C7C2B1"
            text_color = "white" if active else "#5F5A4D"
            button.setText("3D Live ON" if active else "3D Live OFF")
            button.setStyleSheet(local_action_button_style(color, text_color, 10))

        def _region_studio_update_region_live_button(self, button: QPushButton, active: bool) -> None:
            color = C_BTN_GREEN if active else "#C7C2B1"
            text_color = "white" if active else "#5F5A4D"
            button.setText("Live")
            button.setStyleSheet(self._region_studio_local_action_button_style(color, text_color))

        def _region_studio_local_live_toggled(self, control: dict, active: bool) -> None:
            button = control.get(REGION_LOCAL_LIVE_KEY)
            if button is not None:
                self._region_studio_update_region_live_button(button, active)
            if active:
                self._region_studio_schedule_single_region(control)

        def _region_studio_local_action_button_style(self, color: str, text_color: str = "white") -> str:
            font_px = self._action_button_font_px()
            return local_action_button_style(color, text_color, font_px)

        def _region_studio_register_region_live_controls(self, control: dict) -> None:
            widgets = [
                control.get("name"),
                control.get("family"),
                control.get("structure"),
                control.get("cell"),
                control.get("density"),
                control.get("mesh"),
                control.get("transparent"),
                control.get("hidden"),
                control.get("invisibility"),
            ]
            feature = control.get("feature")
            if feature is not None:
                widgets.extend(feature.input_widgets())
            for widget in widgets:
                self._region_studio_connect_region_live_widget(widget, control)

        def _region_studio_connect_region_live_widget(self, widget, control: dict) -> None:
            def schedule() -> None:
                self._region_studio_schedule_single_region(control)

            self.app.live_preview_signal_binder.connect(widget, schedule)

        def _region_studio_schedule_single_region(self, control: dict) -> None:
            self.app.region_live_preview_scheduler.schedule(
                self.app,
                control,
                getattr(self.app, "current_mode", ""),
                lambda: self._region_studio_generate_single_region(control, preview=True),
            )

        def _cad_live_preview_lightweight_active(self) -> bool:
            return bool(getattr(self.app, "_live_preview_lightweight_active", False))

        def _lightweight_cad_recipe(self, recipe: RegionRecipe) -> RegionRecipe:
            return recipe

        def _lightweight_cad_project(self, project: RegionProject) -> RegionProject:
            return project

        def _cad_live_preview_status(self) -> None:
            if self._cad_live_preview_lightweight_active():
                self._region_studio_set_status("CAD live preview is using the user mesh value.")

        def _region_studio_control_index(self, control: dict) -> int:
            try:
                return list(getattr(self.app, "region_studio_controls", [])).index(control)
            except ValueError:
                return -1

        def _region_studio_generate_single_region(self, control: dict, preview: bool) -> None:
            index = self._region_studio_control_index(control)
            if index < 0 or index >= len(self.app.region_studio_project.regions):
                return
            self._region_studio_sync_project()
            project = copy.deepcopy(self.app.region_studio_project)
            recipe = project.regions[index]
            action = "live" if preview else "generate"
            build_input = RegionSingleModelBuildInput(project, recipe, self.app.current_model, index, preview)
            single_project = RegionProject(regions=[copy.deepcopy(recipe)], transitions=[])
            self._region_studio_generate_async(
                preview,
                project_override=single_project,
                busy_buttons=list(self._region_studio_local_generation_buttons(control)),
                single_input=build_input,
                status_prefix=f"{recipe.name} region {action}",
            )

        def _region_studio_local_generation_buttons(self, control: dict) -> tuple:
            return (
                control.get(REGION_LOCAL_GENERATE_KEY),
                control.get(REGION_LOCAL_LIVE_KEY),
            )

        def _region_studio_generate_async(
            self,
            preview: bool,
            force_large_grid: bool = False,
            *,
            project_override: RegionProject | None = None,
            busy_buttons: list[QWidget] | None = None,
            single_input: RegionSingleModelBuildInput | None = None,
            status_prefix: str | None = None,
        ) -> None:
            if not self.app.region_studio_project.regions:
                self.app.status.setText("Import geometry first.")
                return
            if self._region_studio_process_running():
                self.app.status.setText("Region generation already running.")
                return
            self._region_studio_sync_project()
            project = project_override or copy.deepcopy(self.app.region_studio_project)
            from ui_components.sample_naming import naming_snapshot
            self.app._region_generation_naming_snapshot = naming_snapshot(self.app)
            project = self._lightweight_cad_project(project) if preview else project
            busy_buttons = busy_buttons or [
                getattr(self.app, "sticky_generate_btn", None),
            ]
            gradient_requested = bool(getattr(self.app, "gradient_enabled", False))
            csa_requested = bool(getattr(self.app, "csa_enabled", False))
            field_requested = bool(getattr(self.app, "field_view_enabled", False))
            for button in busy_buttons:
                if button is not None:
                    button.setEnabled(False)
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            if not preview:
                self._region_studio_clear_view_before_generate()
            if preview and self._cad_live_preview_lightweight_active():
                self.app.status.setText("CAD live preview is using the user mesh value.")
            else:
                self.app.status.setText(f"{status_prefix or 'Region Studio generation'} running...")
            QApplication.processEvents()
            temp_dir = tempfile.TemporaryDirectory(prefix="ald_region_generate_")
            work_dir = Path(temp_dir.name)
            input_path = work_dir / "region_project.json"
            output_path = work_dir / "region_model.npz"
            from services.cad_production_policy import cad_production_requested
            chunked_controller = getattr(self.app, "chunked_generation", None)

            payload = {"project": region_project_to_dict(project), "preview": bool(preview),
                       "force_large_grid": bool(force_large_grid),
                       "chunked_generation": bool(chunked_controller is not None and chunked_controller.button.isChecked()),
                       "brep_requested": cad_production_requested(vars(self.app))}
            input_path.write_text(
                json.dumps(payload),
                encoding="utf-8",
            )
            process = QProcess(self.app)
            if payload["chunked_generation"]:
                from ui_components.process_mesh_progress import ProcessMeshReceiver

                self.app._region_chunk_receiver = ProcessMeshReceiver(self.app, process, work_dir, preview)
            process.setWorkingDirectory(str(Path(__file__).resolve().parents[1]))
            if getattr(sys, "frozen", False):
                program = sys.executable
                args = ["--region-project-worker", str(input_path), str(output_path)]
            else:
                program = sys.executable
                args = ["-m", "services.region_project_worker", str(input_path), str(output_path)]
            self.app._region_generation_process = process
            self.app._region_generation_temp_dir = temp_dir
            self.app._region_generation_output_path = output_path
            self.app._region_generation_preview = bool(preview)
            self.app._region_generation_gradient_requested = gradient_requested
            self.app._region_generation_csa_requested = csa_requested
            self.app._region_generation_field_requested = field_requested
            self.app._region_generation_single_input = single_input
            self.app._region_generation_status_prefix = status_prefix
            self.app._region_generation_cancelled = False
            self.app._region_generation_handled = False
            watchdog = QTimer(self.app)
            watchdog.setSingleShot(True)
            watchdog.setInterval(120_000)
            watchdog.timeout.connect(lambda proc=process: self._region_studio_generation_timeout(proc))
            self.app._region_generation_watchdog = watchdog
            process.finished.connect(
                lambda exit_code, exit_status, proc=process: self._region_studio_generation_finished(
                    proc,
                    int(exit_code),
                    exit_status,
                    busy_buttons,
                )
            )
            process.errorOccurred.connect(
                lambda _error, proc=process: self._region_studio_generation_error(proc, busy_buttons)
            )
            process.started.connect(watchdog.start)
            process.start(program, args)

        def _region_studio_process_running(self) -> bool:
            if any(state[0] == "region-result" for state in getattr(self.app, "_background_key_tasks", {}).values()):
                return True
            process = getattr(self.app, "_region_generation_process", None)
            return bool(process is not None and process.state() != QProcess.ProcessState.NotRunning)

        def _region_studio_clear_view_before_generate(self) -> None:
            self.app._hide_visual_preview()
            self.app._close_main_render_settings()
            self.app.current_model = None
            self.app.current_mesh = None
            self.app.current_vedo_mesh = None
            self.app.current_mesh_actor = None
            self.app.current_region_vedo_meshes = []
            self.app.current_region_mesh_actors = []
            self.app.gradient_enabled = False
            self.app.csa_enabled = False
            self.app.field_view_enabled = False
            self.app._update_gradient_button_state()
            try:
                if hasattr(self.app, "_clear_render_scene"):
                    self.app._clear_render_scene()
                else:
                    self.app.plotter.clear()
                self.app.plotter.renderer.SetBackground(*REGION_STUDIO_RENDER_BACKGROUND_RGB)
                self.app.plotter.render()
            except Exception:
                logger.warning('Failed to reset scene before generation', exc_info=True)
            self.app.preview_hint.show()

        def cancel_region_generation(self) -> bool:
            scheduled = self.app.region_live_preview_scheduler.cancel_all()
            if any(state[0] == "region-result" for state in getattr(self.app, "_background_key_tasks", {}).values()):
                self.app._region_generation_cancelled = True
                scheduled = True
            process = getattr(self.app, "_region_generation_process", None)
            if process is None or process.state() == QProcess.ProcessState.NotRunning:
                return scheduled
            self.app.product_action_queue.cancel(REGION_PRODUCT_CACHE_KEY)
            self.app._region_generation_cancelled = True
            self._region_studio_set_status("Region Studio generation stopped.")
            process.kill()
            return True

        def _region_studio_generation_timeout(self, process: QProcess) -> None:
            if bool(getattr(self.app, "_region_generation_handled", False)):
                return
            if not self._qobject_is_valid(process):
                return
            self.app._region_generation_cancelled = True
            self._region_studio_set_status("Region Studio generation timed out and was stopped.")
            try:
                process.kill()
            except RuntimeError:
                logger.debug('Worker Qt object was deleted before kill', exc_info=True)

        def _region_studio_generation_error(self, process: QProcess, busy_buttons: list[QWidget]) -> None:
            if bool(getattr(self.app, "_region_generation_handled", False)):
                return
            self.app._region_generation_handled = True
            self.app.product_action_queue.cancel(REGION_PRODUCT_CACHE_KEY)
            reason = "worker process error"
            if self._qobject_is_valid(process):
                try:
                    reason = str(process.errorString() or reason)
                except RuntimeError:
                    logger.debug('Worker Qt object was deleted before reading its error', exc_info=True)
            self._region_studio_generation_cleanup(busy_buttons)
            self._region_studio_set_status(f"Region Studio generate failed: {reason or 'worker could not start'}")

        def _region_studio_generation_finished(
            self,
            process: QProcess,
            exit_code: int,
            exit_status: QProcess.ExitStatus,
            busy_buttons: list[QWidget],
        ) -> None:
            if bool(getattr(self.app, "_region_generation_handled", False)):
                return
            self.app._region_generation_handled = True
            cancelled = bool(getattr(self.app, "_region_generation_cancelled", False))
            output_path = getattr(self.app, "_region_generation_output_path", None)
            preview = bool(getattr(self.app, "_region_generation_preview", False))
            stderr = ""
            if self._qobject_is_valid(process):
                try:
                    stderr = bytes(process.readAllStandardError()).decode("utf-8", errors="ignore").strip()
                except RuntimeError:
                    stderr = ""
            if cancelled:
                self.app.product_action_queue.cancel(REGION_PRODUCT_CACHE_KEY)
                self._region_studio_generation_cleanup(busy_buttons)
                self._region_studio_set_status("Region Studio generation stopped.")
                return
            if exit_status != QProcess.ExitStatus.NormalExit or exit_code != 0 or output_path is None or not Path(output_path).exists():
                self.app.product_action_queue.cancel(REGION_PRODUCT_CACHE_KEY)
                reason = stderr.splitlines()[-1] if stderr else f"worker exit code {exit_code}"
                self._region_studio_generation_cleanup(busy_buttons)
                self._region_studio_set_status(f"Region Studio generate failed: {reason}")
                return
            single_input = copy.deepcopy(getattr(self.app, "_region_generation_single_input", None))
            builder = self.app.region_single_model_builder
            loader = self.app.region_model_cache_loader
            cache_dir = getattr(self.app, "_region_generation_cache_dir", None)
            signature = getattr(self.app, "_region_generation_region_signature", None)
            temp_dir = getattr(self.app, "_region_generation_temp_dir", None)

            def prepare():
                try:
                    model = load_generated_model_npz(output_path)
                    if single_input is not None:
                        model = builder.integrate_generated_model(single_input, model)
                    return model, loader.load(cache_dir, signature)
                finally:
                    if temp_dir is not None:
                        temp_dir.cleanup()

            def failed(reason):
                self.app.product_action_queue.cancel(REGION_PRODUCT_CACHE_KEY)
                self._region_studio_set_status(f"Region Studio generate failed: {reason}")
                self._region_studio_generation_cleanup(busy_buttons)

            def commit(result):
                if getattr(self.app, "_region_generation_cancelled", False):
                    self._region_studio_generation_cleanup(busy_buttons)
                    return
                model, cache_result = result
                if cache_result.is_success and cache_result.value is not None:
                    self.app.region_studio_region_model_cache = cache_result.value.cache
                    self.app.region_studio_region_model_cache_signature = cache_result.value.signature
                elif not cache_result.is_success:
                    self._region_studio_clear_region_model_cache()
                try:
                    receiver = getattr(self.app, "_region_chunk_receiver", None)
                    if receiver is not None:
                        receiver.finish(model)
                    self.app.current_model = model
                    snapshot = getattr(self.app, "_region_generation_naming_snapshot", None)
                    if snapshot:
                        self.app._sample_naming_product = (id(model), snapshot)
                    gradient_available = self.app._gradient_data_available("gradient")
                    csa_available = self.app._gradient_data_available("csa")
                    field_available = self.app._gradient_data_available("field")
                    self.app.gradient_enabled = bool(
                        getattr(self.app, "_region_generation_gradient_requested", False) and gradient_available
                    )
                    self.app.csa_enabled = bool(
                        not self.app.gradient_enabled
                        and getattr(self.app, "_region_generation_csa_requested", False)
                        and csa_available
                    )
                    self.app.field_view_enabled = bool(
                        not self.app.gradient_enabled
                        and not self.app.csa_enabled
                        and getattr(self.app, "_region_generation_field_requested", False)
                        and field_available
                    )
                    self.app._render_current_model("Region Studio", preview=preview)
                    if not preview:
                        self.app.record_last_generated_product(self.app.current_mode)
                        self.app._complete_product_action(REGION_PRODUCT_CACHE_KEY)
                    prefix = getattr(self.app, "_region_generation_status_prefix", None)
                    label = prefix or f"Region Studio {'preview' if preview else 'generate'}"
                    self._region_studio_set_status(self._region_studio_model_status(label, model))
                    self._region_studio_show_generation_warnings(model)
                except Exception as exc:
                    failed(str(exc))
                    return
                self._region_studio_generation_cleanup(busy_buttons)

            self.app.submit_background("region-result", prepare, commit, failed, status="Loading region result...",
                                       latest=False, lane="region-result")

        def _region_studio_generation_cleanup(self, busy_buttons: list[QWidget]) -> None:
            self.app.region_generation_cleanup.cleanup(
                self.app,
                busy_buttons,
                self._qobject_is_valid,
            )

        def _region_studio_region_cache_signature(self, project: RegionProject) -> str:
            project_data = region_project_to_dict(project)
            return json.dumps(project_data.get("regions", []), sort_keys=True)

        def _region_studio_load_region_model_cache(self) -> None:
            cache_dir = getattr(self.app, "_region_generation_cache_dir", None)
            signature = getattr(self.app, "_region_generation_region_signature", None)
            loader = self.app.region_model_cache_loader

            def commit(result):
                if not result.is_success:
                    self._region_studio_clear_region_model_cache()
                elif result.value is not None:
                    self.app.region_studio_region_model_cache = result.value.cache
                    self.app.region_studio_region_model_cache_signature = result.value.signature

            self.app.submit_background("region-cache", lambda: loader.load(cache_dir, signature), commit,
                                       status="Loading region cache...")

        def _region_studio_clear_region_model_cache(self) -> None:
            self.app.region_studio_region_model_cache = {}
            self.app.region_studio_region_model_cache_signature = None

        def _region_studio_region_model_cache_valid(self, project: RegionProject) -> bool:
            cache = getattr(self.app, "region_studio_region_model_cache", None)
            if not isinstance(cache, dict) or not cache:
                return False
            signature = getattr(self.app, "region_studio_region_model_cache_signature", None)
            if signature != self._region_studio_region_cache_signature(project):
                return False
            return all(recipe.name in cache for recipe in project.regions)

        def _region_studio_generate_merge_only(self, preview: bool = False) -> None:
            if self._region_studio_process_running():
                self.app.status.setText("Region generation already running.")
                return
            controller = getattr(self.app, "chunked_generation", None)
            if controller is not None and controller.button.isChecked():
                # Keep chunk delivery and cancellation in the isolated CAD worker.
                self._region_studio_generate_async(preview=preview)
                return
            self._region_studio_sync_project()
            project = copy.deepcopy(self.app.region_studio_project)
            if not self._region_studio_region_model_cache_valid(project):
                self._region_studio_set_status("Region cache missing or stale; running full generate.")
                self._region_studio_generate_async(preview=preview)
                return
            cache = getattr(self.app, "region_studio_region_model_cache", {})
            gradient_requested = bool(getattr(self.app, "gradient_enabled", False))
            csa_requested = bool(getattr(self.app, "csa_enabled", False))
            field_requested = bool(getattr(self.app, "field_view_enabled", False))
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self._region_studio_clear_view_before_generate()
                self._region_studio_set_status("Merge update running...")
                QApplication.processEvents()
                from services.region_project_generation import generate_region_project_from_region_models

                model = generate_region_project_from_region_models(project, cache, preview=preview)
                self.app.current_model = model
                from ui_components.sample_naming import naming_snapshot
                self.app._sample_naming_product = (id(model), naming_snapshot(self.app))
                gradient_available = self.app._gradient_data_available("gradient")
                csa_available = self.app._gradient_data_available("csa")
                field_available = self.app._gradient_data_available("field")
                self.app.gradient_enabled = bool(gradient_requested and gradient_available)
                self.app.csa_enabled = bool((not self.app.gradient_enabled) and csa_requested and csa_available)
                self.app.field_view_enabled = bool(
                    (not self.app.gradient_enabled) and (not self.app.csa_enabled) and field_requested and field_available
                )
                self.app._render_current_model("Region Studio", preview=preview)
                if not preview:
                    self.app.record_last_generated_product(self.app.current_mode)
                self._region_studio_set_status(self._region_studio_model_status("Merge update", model))
                self._region_studio_show_generation_warnings(model)
            except Exception as exc:
                reason = str(exc).splitlines()[0] if str(exc) else "Unknown error"
                self._region_studio_set_status(f"Merge update failed: {reason}")
            finally:
                try:
                    QApplication.restoreOverrideCursor()
                except RuntimeError:
                    logger.debug('Cursor cleanup failed', exc_info=True)
                except Exception:
                    logger.warning('Unexpected cursor cleanup failure', exc_info=True)

        def _region_studio_set_status(self, text: str) -> None:
            status = getattr(self.app, "status", None)
            if status is None or not self._qobject_is_valid(status):
                return
            try:
                status.setText(text)
            except RuntimeError:
                logger.debug('Status widget was deleted before update', exc_info=True)

        def _region_studio_model_status(self, prefix: str, model) -> str:
            return self.app.region_studio_status_formatter.model_status(
                prefix,
                model,
                getattr(self.app, "current_language", "EN"),
                self._region_studio_resolution_summary(model),
            )

        def _region_studio_resolution_summary(self, model) -> str:
            formatter = getattr(self.app, "_resolution_status_summary", None)
            if callable(formatter):
                return formatter(getattr(model, "profile", {}))
            return ""

        @staticmethod
        def _qobject_is_valid(obj) -> bool:
            try:
                import qt_compat as shiboken6

                return bool(shiboken6.isValid(obj))
            except Exception:
                try:
                    obj.objectName()
                    return True
                except Exception:
                    return False

        def _region_studio_show_generation_warnings(self, model) -> None:
            message = self.app.region_studio_status_formatter.warning_message(model)
            if message is None:
                return
            show_warning_box(self.app, message.title, message.body)

        def _region_studio_register_live_controls(self, controls: list[QWidget], mode: str = "Region Studio") -> None:
            for widget in controls:
                if widget is not None:
                    self.app.register_live_preview_widget(widget, mode)

        def _create_region_contacts_page(self):
            scroll, _, layout = self._make_scroll_page()
            if not hasattr(self.app, "region_studio_project"):
                self.app.region_studio_project = RegionProject()
            self.app.region_studio_merge_controls = []

            title = QLabel("Contacts")
            title.setProperty("role", "heading")
            subtitle = QLabel(
                "Define only the region pairs that actually touch.\n"
                "Each contact has its own merge method, tolerance and parameters."
            )
            subtitle.setProperty("role", "subtle")
            subtitle.setWordWrap(True)
            layout.addWidget(title)
            layout.addWidget(subtitle)

            contacts_group = self._make_group("Contact Map")
            contacts_layout = contacts_group.layout()
            contacts_toolbar = QHBoxLayout()
            contacts_toolbar.setContentsMargins(0, 0, 0, 0)
            contacts_toolbar.setSpacing(5)
            contacts_live_btn = QPushButton("3D Live OFF")
            contacts_live_btn.setCheckable(True)
            contacts_live_btn.setFixedSize(95, 25)
            contacts_live_btn.setToolTip("Enable lightweight live 3D preview for contact edits.")
            contacts_live_btn.toggled.connect(
                lambda checked, b=contacts_live_btn: self._region_studio_update_live_button(b, checked)
            )
            self._region_studio_update_live_button(contacts_live_btn, False)
            self.app.inputs["Contacts_live_preview"] = contacts_live_btn
            self.app.register_live_preview_widget(contacts_live_btn, "Contacts")
            self.app.region_contact_transparent_btn = self._region_contact_state_button("Transparent")
            self.app.region_contact_hidden_btn = self._region_contact_state_button("Invisible")
            self.app.region_contact_transparent_btn.clicked.connect(lambda: self._region_contact_toggle_selected("transparent"))
            self.app.region_contact_hidden_btn.clicked.connect(lambda: self._region_contact_toggle_selected("hidden"))
            contacts_toolbar.addWidget(contacts_live_btn)
            contacts_toolbar.addWidget(self.app.region_contact_transparent_btn)
            contacts_toolbar.addWidget(self.app.region_contact_hidden_btn)
            contacts_toolbar.addStretch(1)
            contacts_layout.addLayout(contacts_toolbar)
            invisibility_row = QHBoxLayout()
            invisibility_row.setContentsMargins(0, 0, 0, 0)
            invisibility_row.setSpacing(5)
            self.app.region_contact_invisibility_label = QLabel("Invisibility")
            self.app.region_contact_invisibility_label.setProperty("role", "subtle")
            self.app.region_contact_invisibility_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.app.region_contact_invisibility_slider.setRange(0, 100)
            self.app.region_contact_invisibility_slider.setFixedHeight(20)
            self.app.region_contact_invisibility_slider.setEnabled(False)
            self.app.region_contact_invisibility_slider.valueChanged.connect(self._region_contact_invisibility_changed)
            self.app.region_contact_invisibility_value = QLabel("0%")
            self.app.region_contact_invisibility_value.setFixedWidth(35)
            self.app.region_contact_invisibility_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._region_studio_register_live_controls(
                [
                    self.app.region_contact_transparent_btn,
                    self.app.region_contact_hidden_btn,
                    self.app.region_contact_invisibility_slider,
                ],
                "Contacts",
            )
            invisibility_row.addWidget(self.app.region_contact_invisibility_label)
            invisibility_row.addWidget(self.app.region_contact_invisibility_slider, 1)
            invisibility_row.addWidget(self.app.region_contact_invisibility_value)
            contacts_layout.addLayout(invisibility_row)
            self.app.region_contacts_scene = QGraphicsScene()
            self.app.region_contacts_scene.selectionChanged.connect(self._region_contact_selection_changed)
            self.app.region_contacts_scene.setSceneRect(0, 0, 430, 430)
            self.app.region_contacts_view = QGraphicsView(self.app.region_contacts_scene)
            self.app.region_contacts_view.setMinimumHeight(430)
            self.app.region_contacts_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.app.region_contacts_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.app.region_contacts_view.setStyleSheet(
                "QGraphicsView { background: #FCFBF5; border: 1px solid #C9B16B; border-radius: 8px; }"
            )
            self.app.region_contact_nodes = []
            self.app.region_contact_edges = []
            self.app.region_contact_node_positions = getattr(self.app, "region_contact_node_positions", {})
            self.app.region_contact_label_positions = getattr(self.app, "region_contact_label_positions", {})
            contacts_layout.addWidget(self.app.region_contacts_view)
            layout.addWidget(contacts_group)
            self.app.page_meta["Contacts"] = {
                "inspector_subtitle": subtitle, "inspector_sections": {"contacts": contacts_group},
            }
            self._region_contacts_refresh()

            layout.addStretch(1)
            return scroll
