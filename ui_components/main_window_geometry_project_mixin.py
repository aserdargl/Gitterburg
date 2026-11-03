import numpy as np
from pathlib import Path
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QInputDialog

from services.file_dialog_history import get_open_file_name, get_save_file_name
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.lattice_export_filename import build_lattice_export_filename
from services.mesh_export_constants import MESH_EXPORT_DEFAULT_FILENAME, MESH_EXPORT_FORMAT_3MF, MESH_EXPORT_FORMAT_STL
from services.mesh_exporter import export_mesh
from services.geometry_export_source import export_geometry_sources
from services.responsiveness_constants import (
    ADVANCED_BRICK_PREVIEW_STATUS,
    ADVANCED_BRICK_PREVIEW_TASK_ID,
    GEOMETRY_IMPORT_STATUS,
    GEOMETRY_IMPORT_TASK_ID,
    STEP_EXPORT_STATUS,
    STEP_EXPORT_TASK_ID,
    SURFACE_EXPORT_STATUS,
    SURFACE_EXPORT_TASK_ID,
    TEXTURE_SUBDIVISION_STATUS,
    TEXTURE_SUBDIVISION_TASK_ID,
)
from services.step_solid_export_constants import STEP_SOLID_EXPORT_DEFAULT_FILENAME, STEP_SOLID_EXPORT_FILTER, STEP_SOLID_EXPORT_TITLE
from constants import C_BTN_BLUE
from localization import UI_LABELS
from ui_components.left_panel_state_mixin import LeftPanelStateMixin
from ui_components.geometry_background_callbacks_mixin import GeometryBackgroundCallbacksMixin
from ui_components.main_window_project_file_mixin import MainWindowProjectFileMixin
from ui_components.main_window_project_state_mixin import MainWindowProjectStateMixin
from ui_components.texture_selection_mixin import TextureSelectionMixin
from ui_components.texture_preview_async_mixin import TexturePreviewAsyncMixin
from ui_components.message_dialogs import show_warning_box
from ui_components.export_notification import show_export_notification
from ui_components.mesh_export_dialog import select_mesh_export_path
from ui_components.render_style_constants import SURFACE_MESH_EDGE_OPACITY

APP_VERSION = "1.0"
try:
    from app_version import APP_VERSION
except ImportError:
    pass


class MainWindowGeometryProjectMixin(GeometryBackgroundCallbacksMixin, TexturePreviewAsyncMixin, TextureSelectionMixin, MainWindowProjectStateMixin, MainWindowProjectFileMixin, LeftPanelStateMixin):
        def _load_imported_geometry_from_path(self, path: str, brep_deflection: float | None = None) -> None:
            """Load imported boundary geometry without blocking the UI thread."""
            self._start_background_task(
                GEOMETRY_IMPORT_TASK_ID,
                GEOMETRY_IMPORT_STATUS,
                lambda: self._read_imported_geometry(path, brep_deflection),
                self._commit_imported_geometry,
                self._handle_imported_geometry_failed,
            )

        def _clear_imported_geometry_state(self) -> None:
            self.imported_geometry = None
            self.imported_geometry_boundary_label = None
            self._sync_imported_geometry_boundary_options()
            self.imported_geometry_label.setText("")
            self.imported_geometry_label.hide()

        def upload_custom_geometry(self) -> None:
            filename = get_open_file_name(
                self,
                "Upload Custom Geometry",
                "",
                IMPORT_GEOMETRY_FILTER,
            )
            if not filename:
                return
            deflection = self._prompt_brep_deflection(filename)
            self._load_imported_geometry_from_path(filename, deflection)

        def _prompt_brep_deflection(self, filename: str) -> float | None:
            """Ask for STEP/IGES tessellation deflection; None for mesh formats."""
            from services.brep_import_settings import (
                BREP_IMPORT_DEFLECTION_MAX_MM,
                BREP_IMPORT_DEFLECTION_MIN_MM,
                load_brep_linear_deflection,
                save_brep_linear_deflection,
            )
            from services.import_geometry_constants import (
                IMPORT_GEOMETRY_IGES_EXTENSIONS,
                IMPORT_GEOMETRY_STEP_EXTENSIONS,
            )

            suffix = Path(filename).suffix.lower()
            if suffix not in IMPORT_GEOMETRY_STEP_EXTENSIONS + IMPORT_GEOMETRY_IGES_EXTENSIONS:
                return None
            is_tr = self.current_language == "TR"
            title = "Yuzey Kalitesi" if is_tr else "Tessellation Quality"
            label = (
                "Dogrusal sapma (mm) - kucuk deger = daha puruzsuz, daha yavas:"
                if is_tr
                else "Linear deflection (mm) - smaller = smoother, slower:"
            )
            value, accepted = QInputDialog.getDouble(
                self,
                title,
                label,
                load_brep_linear_deflection(),
                BREP_IMPORT_DEFLECTION_MIN_MM,
                BREP_IMPORT_DEFLECTION_MAX_MM,
                3,
            )
            if not accepted:
                return None
            return save_brep_linear_deflection(value)

        def clear_imported_geometry(self) -> None:
            self.imported_geometry = None
            self.model_cache.clear()
            self._clear_imported_geometry_state()
            self.status.setText("Custom geometry cleared.")

        def clear_current_model(self) -> None:
            self.stop_active_operations()
            self._clear_current_model_state()

        def stop_active_operations(self) -> bool:
            """Stop any active generation owned by the main window."""
            topology = getattr(self, "topology_workspace", None)
            if topology is not None:
                topology.cancel()
            stopped = self.cancel_active_generation()
            stopped = self.cancel_active_background_tasks() or stopped
            if hasattr(self, "page_builder"):
                stopped = self.page_builder.cancel_region_generation() or stopped
            return stopped

        def _clear_current_model_state(self) -> None:
            self._reset_texture_history()
            self._close_main_render_settings()
            self._hide_visual_preview()
            self.current_model = None
            self.current_import_overlay_info = None
            self.current_mesh = None
            self.current_solid_mesh = None
            self.current_vedo_mesh = None
            self.gradient_enabled = False
            self.csa_enabled = False
            self.field_view_enabled = False
            self._update_gradient_button_state()
            if hasattr(self, "_clear_render_scene"):
                self._clear_render_scene()
            elif getattr(self, "plotter", None) is not None:
                self.plotter.clear()
            if getattr(self, "plotter", None) is not None:
                self.plotter.renderer.SetBackground(0.93, 0.93, 0.93)
                self.plotter.render()
            self.preview_hint.show()
            self.status.setText(UI_LABELS[self.current_language]["status_cleared"])

        def save_current_surface_mesh(self) -> None:
            """Export the current triangle surface in a standard mesh format."""
            self._save_current_surface_mesh(None)

        def save_selected_generation_format(self) -> None:
            """Save the generated product using the shared selected format."""
            from services.generation_format import STEP_GENERATION_FORMAT, normalized_generation_format

            selected = normalized_generation_format(getattr(self, "generation_format", None))
            if selected == STEP_GENERATION_FORMAT:
                self.save_current_step_solid()
            else:
                self._save_current_surface_mesh(selected)

        def save_current_stl_mesh(self) -> None:
            """Export committed geometry as STL through the shared surface service."""
            self._save_current_surface_mesh(MESH_EXPORT_FORMAT_STL)

        def save_current_3mf_mesh(self) -> None:
            """Export committed geometry as 3MF through the shared surface service."""
            self._save_current_surface_mesh(MESH_EXPORT_FORMAT_3MF)

        def _save_current_surface_mesh(self, mesh_format: str | None) -> None:
            if self.current_mode == "Topology Optimization":
                self.topology_workspace.export_result()
                return
            if self.current_mode in {"Region Studio", "Contacts"} and getattr(self, "region_studio_project", None) is not None:
                self.page_builder._region_studio_export_as(mesh_format)
                return
            default_name = self._lattice_export_filename(MESH_EXPORT_DEFAULT_FILENAME)
            mesh_format, filename = select_mesh_export_path(self, default_name, mesh_format=mesh_format)
            if not mesh_format or not filename:
                return
            self.ensure_product_for_action(
                lambda: self._start_surface_mesh_export(filename, mesh_format)
            )

        def _start_surface_mesh_export(self, filename: str, mesh_format: str) -> None:
            model, mesh = self._current_export_sources()
            self._start_background_task(
                SURFACE_EXPORT_TASK_ID,
                SURFACE_EXPORT_STATUS,
                lambda: self._export_current_mesh_files(filename, model, mesh, mesh_format),
                self._handle_surface_mesh_exported,
                self._handle_surface_mesh_export_failed,
                (getattr(self, "sticky_save_btn", None),),
            )

        def _export_mesh_files(self, filename: str, vertices, faces, wall_parts: dict, mesh_format: str) -> list[str]:
            """Write the selected mesh and its optional wall-layer parts."""
            export_mesh(filename, vertices, faces, mesh_format)
            return [filename, *self._export_wall_layer_parts(filename, wall_parts, mesh_format)]

        def _handle_surface_mesh_exported(self, exported: object) -> None:
            """Report a completed surface export from the UI thread."""
            paths = list(exported)
            status = f"Saved {len(paths)} mesh files: {Path(paths[0]).parent}" if len(paths) > 1 else self.tr("saved").format(path=paths[0])
            self.status.setText(status)
            show_export_notification(self, paths[0])

        def _handle_surface_mesh_export_failed(self, reason: str) -> None:
            """Report a background surface-mesh export failure."""
            if self.current_language == "TR":
                self._report_error("Mesh kaydedilemedi: {reason}", "Kaydetme Hatasi", "Mesh dosyasi kaydedilemedi.", reason)
                return
            self._report_error("Mesh export failed: {reason}", "Save Error", "Mesh file could not be saved.", reason)

        def open_fem_mesh_dialog(self) -> None:
            """Open FEM volume-mesh preparation and solver export controls."""
            if self.current_model is None and self.current_mesh is None:
                self.status.setText(self.tr("save_needed"))
                return
            self.page_builder.open_fem_mesh_dialog()

        def _lattice_export_filename(self, fallback: str) -> str:
            """Return an export filename derived from the selected lattice."""
            selector = getattr(self, "inputs", {}).get(f"{self.current_mode}_type")
            model = getattr(self, "current_model", None)
            lattice_name = selector.currentText() if selector is not None else getattr(model, "title", "")
            return build_lattice_export_filename(lattice_name, fallback)

        def save_current_step_solid(self) -> None:
            """Export the exact product as STEP solids and open surfaces."""
            filename = self._select_step_solid_filename()
            if not filename:
                return
            if self._has_independent_step_product():
                self._start_step_solid_export(filename)
                return
            self.ensure_product_for_action(lambda: self._start_step_solid_export(filename))

        def _has_independent_step_product(self) -> bool:
            """Allow imported surfaces and explicit primitives without regenerating a lattice."""
            imported = self.current_model is None and self.current_mesh is not None
            primitive = getattr(self.current_model, "step_native_source", None) is not None
            return (imported or primitive) and not getattr(self, "current_model_is_visual_preview", False)

        def _current_export_sources(self):
            """Use the committed product, excluding an unapplied texture preview."""
            return export_geometry_sources(self.current_model, self.current_mesh, self.current_mode,
                                           getattr(self, "texture_preview_source_mesh", None))

        def _select_step_solid_filename(self) -> str:
            """Return the chosen STEP solid destination or an empty path."""
            default_name = self._lattice_export_filename(STEP_SOLID_EXPORT_DEFAULT_FILENAME)
            return get_save_file_name(self, STEP_SOLID_EXPORT_TITLE, default_name, STEP_SOLID_EXPORT_FILTER)

        def _start_step_solid_export(self, filename: str) -> None:
            """Write the validated STEP solid in the shared background worker."""
            model, mesh = self._current_export_sources()
            source = getattr(self.current_model, "step_native_source", None) or getattr(self, "current_step_native_source", None)
            from services.generation_format import STEP_GENERATION_FORMAT
            require_native = getattr(self, "generation_format", None) == STEP_GENERATION_FORMAT
            self._start_background_task(
                STEP_EXPORT_TASK_ID,
                STEP_EXPORT_STATUS,
                lambda cancel, progress: self._export_current_step_solid(filename, model, mesh, cancel, progress, source, require_native=require_native),
                self._handle_step_solid_exported,
                self._handle_step_solid_export_failed,
                (getattr(self, "sticky_step_solid_btn", None),),
                cancellable=True, reports_progress=True,
            )

        @staticmethod
        def _export_step_solid_file(filename: str, vertices, faces, cancel_check=None, progress=None, native_source=None, *, require_native=False):
            """Route desktop exports through the shared isolated STEP exporter."""
            from services.step_mesh_exporter import export_step_geometry
            from services.step_export_outcome import StepExportOutcome
            from services.step_export_progress import ignore_step_progress

            path = Path(filename)
            output = path if path.suffix.lower() in {".step", ".stp"} else path.with_suffix(".step")
            report = export_step_geometry(output, vertices, faces, cancel_check, progress or ignore_step_progress,
                                          native_source, require_native=require_native)
            return StepExportOutcome(str(output), report)

        def _handle_step_solid_exported(self, output: object) -> None:
            """Report a completed validated STEP solid export."""
            self.status.setText(f"{output.summary} Saved: {output}")
            show_export_notification(self, str(output))

        def _handle_step_solid_export_failed(self, reason: str) -> None:
            """Report why a surface could not become a valid STEP solid."""
            self._report_error(
                "STEP export failed: {reason}",
                "STEP Export",
                "STEP export could not be completed. See details below.",
                reason,
            )

        def _export_wall_layer_parts(self, filename: str, wall_parts: dict, mesh_format: str) -> list[str]:
            exported: list[str] = []
            base_path = Path(filename)
            for part_key, suffix in (("outer", "outer"), ("core", "core")):
                part = wall_parts.get(part_key)
                if not part:
                    continue
                exported.append(self._export_wall_layer_part(base_path, suffix, part, mesh_format))
            return exported

        def _export_wall_layer_part(self, base_path: Path, suffix: str, part: dict, mesh_format: str) -> str:
            part_path = base_path.with_name(f"{base_path.stem}_{suffix}{base_path.suffix}")
            export_mesh(
                str(part_path),
                np.asarray(part["vertices"], dtype=np.float32),
                np.asarray(part["faces"], dtype=np.int32),
                mesh_format,
            )
            return str(part_path)

        def _show_export_notification(self, exported_path: str) -> None:
            show_export_notification(self, exported_path)

        def on_selection_changed(self, count: int) -> None:
            is_tr = self.current_language == "TR"
            msg = f"SeÃ§ili YÃ¼zey: {count}" if is_tr else f"Selected Faces: {count}"
            self.status.setText(msg)

        def show_texture_selection_instruction(self, message: str) -> None:
            """Show a non-blocking Ctrl instruction below the Texture viewport."""
            if not hasattr(self, "preview_hint"):
                return
            from services.texture.selection_constants import SELECTION_MODIFIER_INSTRUCTION_EN, SELECTION_MODIFIER_INSTRUCTION_TR
            if message == SELECTION_MODIFIER_INSTRUCTION_EN and self.current_language == "TR":
                message = SELECTION_MODIFIER_INSTRUCTION_TR
            if not message:
                self._stop_texture_selection_instruction()
                self.preview_hint.hide()
                return
            self.preview_hint.setText(message)
            self._start_texture_selection_instruction()
            self.preview_hint.show()

        def _start_texture_selection_instruction(self) -> None:
            """Show the persistent red Ctrl instruction at the viewport's lower-left."""
            from services.texture.selection_constants import SELECTION_MODIFIER_INSTRUCTION_WIDTH
            self.preview_hint.setFixedWidth(SELECTION_MODIFIER_INSTRUCTION_WIDTH)
            self.preview_hint.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.preview_hint.setStyleSheet(
                "background: #FEE2E2; border: 2px solid #B91C1C; padding: 9px; "
                "border-radius: 8px; color: #B91C1C; font-size: 13px; font-weight: 800;"
            )

        def _stop_texture_selection_instruction(self) -> None:
            """Hide the Ctrl instruction and restore the normal hint style."""
            timer = getattr(self, "_texture_selection_hint_timer", None)
            if timer is not None:
                timer.stop()
            self.preview_hint.setMinimumWidth(0)
            self.preview_hint.setMaximumWidth(16777215)
            self.preview_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.preview_hint.setStyleSheet(
                "background: rgba(245,245,245,0.92); border: 1px dashed #B0BAC8; "
                "padding: 9px; border-radius: 8px; color: #4A5670;"
            )

        def apply_subdivision(self) -> None:
            self._restore_texture_preview_mesh()
            selected_indices = self._selected_subdivision_faces()
            if not selected_indices:
                return
            source = self.current_mesh.copy(deep=True)
            payload = self._texture_mesh_payload(source)
            self._start_subdivision_task(payload, source, selected_indices)

        def _selected_subdivision_faces(self) -> set[int]:
            """Return selected faces or report the missing selection."""
            controller = getattr(self, "selection_controller", None)
            selected = set(getattr(controller, "selected_face_indices", set()))
            if selected:
                return selected
            is_tr = self.current_language == "TR"
            title = "SeÃ§im Yok" if is_tr else "No Selection"
            message = "LÃ¼tfen Ã¶nce yÃ¼zey seÃ§in!" if is_tr else "Please select faces first."
            show_warning_box(self, title, message)
            return set()

        def _start_subdivision_task(self, payload, source, selected: set[int]) -> None:
            """Dispatch selected-face subdivision to the shared worker."""
            self._start_background_task(
                TEXTURE_SUBDIVISION_TASK_ID,
                TEXTURE_SUBDIVISION_STATUS,
                lambda: self._subdivide_texture_payload(payload, selected),
                lambda result: self._commit_subdivision(result, source, selected),
                self._handle_subdivision_failed,
            )

        def load_image_file(self) -> None:
            filepath = get_open_file_name(
                self,
                "Doku Resmi SeÃ§" if self.current_language == "TR" else "Select Texture Image",
                "",
                "Resim DosyalarÄ± (*.png *.jpg *.jpeg *.bmp)" if self.current_language == "TR"
                else "Image Files (*.png *.jpg *.jpeg *.bmp)"
            )
            if filepath:
                self.custom_img_path = filepath
                filename = Path(filepath).name
                btn = self.inputs.get("Texture Studio_load_image")
                if btn:
                    btn.setText(f"Doku: {filename[:12]}..." if len(filename) > 15 else f"Doku: {filename}")
        def _preview_texture_displacement(self) -> None:
            """Build one reversible Relief, Roughness, or Equation preview."""
            controller = getattr(self, "selection_controller", None)
            if self.current_mesh is None:
                self.status.setText("Generate or import a model before previewing Texture.")
                return
            if controller is None or not controller.selected_face_indices:
                self.status.setText("Select surface faces before previewing Texture.")
                return
            if self.texture_preview_source_mesh is None:
                self._capture_texture_preview_source(controller.selected_face_indices)
            selected = set(getattr(self, "_texture_apply_selected_faces", controller.selected_face_indices))
            from services.texture.processing_constants import TEXTURE_PREVIEW_BACKGROUND_FACE_THRESHOLD
            physical_preview = self._selected_texture_operation() != "equation" and "Texture Studio_feature_size" in self.inputs
            if self._selected_texture_operation() == "coating" or physical_preview or self.texture_preview_source_mesh.n_cells > TEXTURE_PREVIEW_BACKGROUND_FACE_THRESHOLD:
                self._start_async_texture_preview(selected)
                return
            mesh, preview_selected = self._build_texture_preview_mesh(selected)
            if mesh is None:
                return
            self._show_texture_preview_overlay(
                mesh,
                preview_selected,
                highlight_processed_surface=True,
            )

        def apply_texture_operation(self) -> None:
            """Apply full-quality Texture geometry outside the UI thread."""
            if self.texture_preview_source_mesh is None:
                self._capture_texture_apply_source()
            if self.texture_preview_source_mesh is None:
                return
            self._start_texture_apply_task()

        def _capture_texture_apply_source(self) -> None:
            controller = getattr(self, "selection_controller", None)
            if controller is None or self.current_mesh is None or not controller.selected_face_indices:
                return
            self._capture_texture_preview_source(controller.selected_face_indices)

        def _build_texture_preview_mesh(self, selected_indices):
            source = self.texture_preview_source_mesh
            if not selected_indices or not self._texture_preview_is_valid():
                return source.copy(deep=True), set(selected_indices)
            cached = self._cached_texture_preview(source, selected_indices)
            if cached is not None:
                return cached
            preview_source = self._texture_preview_source(source, selected_indices)
            mesh = self._displaced_texture_mesh(preview_source.mesh, preview_source.selected_faces)
            if mesh is None:
                return None, set()
            self._store_texture_preview_cache(source, selected_indices, mesh, preview_source.selected_faces)
            return mesh, preview_source.selected_faces

        def _displaced_texture_mesh(self, source, selected_indices):
            from services.texture.surface_style_catalog import TEXTURE_OPERATION_EQUATION
            if self._selected_texture_operation() == TEXTURE_OPERATION_EQUATION:
                return self._build_equation_texture_mesh(source, selected_indices)
            from services.texture import apply_displacement
            return apply_displacement(source, selected_indices, **self._texture_displacement_options())

        def _texture_preview_source(self, source, selected_indices):
            from services.texture.preview_proxy import build_texture_preview_source
            from services.texture.processing_constants import TEXTURE_PREVIEW_MAX_FACES
            key = id(source), tuple(sorted(selected_indices))
            cached = getattr(self, "_texture_preview_source_cache", None)
            if cached is not None and cached[0] == key:
                return cached[1]
            result = build_texture_preview_source(source, selected_indices, TEXTURE_PREVIEW_MAX_FACES)
            if not result.is_success:
                raise ValueError(result.error)
            self._texture_preview_source_cache = key, result.value
            return result.value

        def _build_equation_texture_mesh(self, source, selected_indices):
            """Evaluate a safe local equation and return its displaced mesh."""
            from services.texture.equation_displacement import apply_equation_displacement

            result = apply_equation_displacement(source, set(selected_indices), **self._texture_equation_options())
            if result.is_success:
                return result.value
            self.status.setText(f"Equation preview failed: {result.error}")
            return None

        def _texture_equation_options(self) -> dict:
            """Collect validated equation displacement inputs from Texture UI."""
            equation = self.inputs["Texture Studio_equation"]
            amplitude = self.inputs["Texture Studio_equation_amplitude"]
            wavelength = self.inputs["Texture Studio_equation_wavelength"]
            direction = self.inputs["Texture Studio_equation_direction"]
            return {"expression": equation.text(), "amplitude_mm": amplitude.value(), "wavelength_mm": wavelength.value(), "direction": direction.currentText()}

        def _texture_preview_is_valid(self) -> bool:
            options = self._texture_displacement_options()
            return not (options["texture_type"] == "custom" and not getattr(self, "custom_img_path", None))

        def _texture_displacement_options(self) -> dict:
            if self._selected_texture_operation() == "coating":
                from ui_components.texture_coating_controls import coating_options
                mode = "Pattern" if self.current_mode == "Pattern" else "Texture Studio"
                return coating_options(self, mode)
            projection = self.inputs.get("Texture Studio_projection")
            scale = self.inputs.get("Texture Studio_feature_size")
            strength = self.inputs.get("Texture Studio_depth")
            direction = self.inputs.get("Texture Studio_direction")
            from services.texture.surface_style_catalog import TEXTURE_PROJECTION_MODES

            modes = dict(enumerate(TEXTURE_PROJECTION_MODES))
            options = {"texture_type": self._selected_texture_type(), "proj_mode": modes.get(projection.currentIndex() if projection else 0, "triplanar")}
            options.update({"strength": strength.value() if strength else 0.2, "scale": scale.value() if scale else 3.0, "direction": direction.currentText() if direction else "Raised"})
            options.update(self._texture_mapping_options())
            options["custom_img_path"] = getattr(self, "custom_img_path", None)
            options["feature_size_mm"] = scale.value() if scale else 3.0
            options["gap_mm"] = self._texture_input_value("gap_mm", 1.0)
            return options

        def _texture_mapping_options(self) -> dict:
            """Collect optional UV and smoothing controls with stable defaults."""
            defaults = {"scale_u": 1.0, "scale_v": 1.0, "offset_u": 0.0, "offset_v": 0.0, "rotation": 0.0, "texture_smoothing": 0.0, "transition_smoothing": 0.5, "mask_smoothing": 1.0}
            values = {name: self._texture_input_value(name, default) for name, default in defaults.items()}
            values["rotation_degrees"] = values.pop("rotation")
            values["mask_smoothing"] = int(values["mask_smoothing"])
            return values

        def _texture_input_value(self, name: str, default: float) -> float:
            """Return one Texture value without requiring legacy screens to own it."""
            control = self.inputs.get(f"Texture Studio_{name}")
            return float(control.value()) if control is not None else default

        def _texture_preview_key(self, source, selected_indices) -> tuple:
            """Return a stable cache key for one source and parameter state."""
            options = self._texture_equation_options() if self._selected_texture_operation() == "equation" else self._texture_displacement_options()
            return id(source), tuple(sorted(selected_indices)), self._selected_texture_operation(), tuple(sorted(options.items()))

        def _cached_texture_preview(self, source, selected_indices):
            """Return a detached cached preview when every input is unchanged."""
            cached = getattr(self, "_texture_preview_cache", None)
            key = self._texture_preview_key(source, selected_indices)
            if cached is None or cached[0] != key:
                return None
            return self._texture_mesh_from_payload(cached[1]), set(cached[2])

        def _store_texture_preview_cache(self, source, selected_indices, mesh, preview_selected) -> None:
            """Store one worker-safe preview snapshot for repeated render requests."""
            key = self._texture_preview_key(source, selected_indices)
            self._texture_preview_cache = key, self._texture_mesh_payload(mesh), frozenset(preview_selected)

        def _clear_texture_preview_cache(self) -> None:
            self._texture_preview_cache = None
            self._texture_preview_source_cache = None
            self._texture_async_proxy_cache = None
            self._texture_preview_pending = False
            self._clear_texture_preview_overlay()

        def _show_texture_preview_overlay(
            self,
            mesh,
            selected_indices,
            highlight_processed_surface: bool = False,
        ) -> None:
            """Render Texture geometry as a separate Pattern-style overlay."""
            self._clear_texture_preview_overlay()
            overlay = self._create_texture_preview_overlay(mesh, selected_indices, highlight_processed_surface)
            if overlay is None:
                return
            self._texture_preview_overlay = overlay
            self._set_texture_base_actors_visible(False)
            self.selection_controller.remove_selection_visual()
            self.plotter.add(overlay)
            self.plotter.render()

        def _create_texture_preview_overlay(self, mesh, selected_indices, highlight_processed_surface):
            """Create one non-pickable preview actor without replacing the editable mesh."""
            if self.plotter is None:
                return None
            import vedo

            overlay = vedo.Mesh(mesh)
            overlay.pickable(False)
            self._copy_current_mesh_actor_color(overlay)
            if highlight_processed_surface:
                from services.texture.preview_color_service import configure_texture_preview_colors

                configure_texture_preview_colors(overlay.actor, selected_indices)
            return overlay

        def _copy_current_mesh_actor_color(self, overlay) -> None:
            """Copy the rendered model color to the temporary Texture actor."""
            actors = self._texture_base_actors()
            if actors:
                overlay.color(actors[0].GetProperty().GetColor())

        def _texture_base_actors(self) -> list:
            """Return every underlying model actor without duplicates."""
            actors = [getattr(self, "current_mesh_actor", None)]
            actors.extend(getattr(self, "current_region_mesh_actors", []) or [])
            vedo_mesh = getattr(self, "current_vedo_mesh", None)
            actors.append(getattr(vedo_mesh, "actor", None))
            return list({id(actor): actor for actor in actors if actor is not None}.values())

        def _set_texture_base_actors_visible(self, visible: bool) -> None:
            """Toggle all editable actors without changing their meshes or mappers."""
            for actor in self._texture_base_actors():
                actor.SetVisibility(visible)

        def _clear_texture_preview_overlay(self) -> None:
            """Remove the temporary Texture actor and reveal the editable model."""
            overlay = getattr(self, "_texture_preview_overlay", None)
            if overlay is not None and self.plotter is not None:
                self.plotter.remove(overlay)
            self._texture_preview_overlay = None
            self._set_texture_base_actors_visible(True)
            if self.plotter is not None:
                self.plotter.render()

        def _restore_texture_preview_mesh(self) -> None:
            source = self.texture_preview_source_mesh
            if source is None:
                return
            selected = set(getattr(self, "_texture_apply_selected_faces", set()))
            self.texture_preview_source_mesh = None
            self._texture_apply_selected_faces = set()
            self._clear_texture_preview_cache()
            self.selection_controller.selected_face_indices = selected
            self.selection_controller.update_selection_visual()
            self.plotter.render()

        def _start_texture_apply_task(self) -> None:
            source = self.texture_preview_source_mesh
            if source is None:
                return
            selected = set(getattr(self, "_texture_apply_selected_faces", set()))
            payload = self._texture_mesh_payload(source)
            operation = self._selected_texture_operation()
            options = self._texture_equation_options() if operation == "equation" else self._texture_displacement_options()
            settings = self._texture_apply_settings()
            if self.current_mode == "Pattern":
                settings["workspace"] = "Pattern"
            mode = "Pattern" if self.current_mode == "Pattern" else "Texture Studio"
            button = self.inputs.get(f"{mode}_apply_btn")
            self._start_background_task(
                "texture-apply",
                "Applying full-quality texture...",
                lambda: self._apply_texture_payload(payload, selected, operation, options, settings),
                lambda result: self._commit_texture_apply(result, source, selected, operation, options, settings),
                self._handle_texture_apply_failed,
                (button,),
            )

        def _texture_apply_settings(self) -> dict:
            """Collect full-quality adaptive preparation settings."""
            adaptive = self.inputs.get("Texture Studio_adaptive_apply")
            resolution = self.inputs.get("Texture Studio_mesh_size")
            return {"adaptive": adaptive.isChecked() if adaptive is not None else False, "resolution": resolution.value() if resolution is not None else 1.0}

        @classmethod
        def _apply_texture_payload(cls, payload, selected, operation, options, settings):
            """Prepare and displace one worker-owned full-quality mesh."""
            mesh = cls._texture_mesh_from_payload(payload)
            before_area = float(mesh.area)
            refined = False
            if operation != "coating":
                effective = dict(settings)
                if options.get("feature_size_mm") is not None:
                    from services.texture.processing_constants import TEXTURE_SAMPLES_PER_FEATURE
                    effective["resolution"] = min(effective["resolution"], options["feature_size_mm"] / TEXTURE_SAMPLES_PER_FEATURE)
                mesh, selected, refined = cls._prepare_texture_apply_mesh(mesh, selected, effective)
            displaced = cls._apply_full_quality_texture(mesh, selected, operation, options)
            if operation == "coating":
                selected = set()
            return cls._texture_mesh_payload(displaced), selected, {"refined": refined, "area_before": before_area, "area_after": float(displaced.area)}

        @staticmethod
        def _prepare_texture_apply_mesh(mesh, selected, settings):
            from services.texture.adaptive_preparation import prepare_adaptive_texture_mesh
            from services.texture.processing_constants import TEXTURE_APPLY_MAX_FACES
            face_limit = TEXTURE_APPLY_MAX_FACES if settings["adaptive"] else mesh.n_cells
            result = prepare_adaptive_texture_mesh(mesh, selected, settings["resolution"], face_limit)
            if not result.is_success:
                raise ValueError(result.error)
            return result.value.mesh, result.value.selected_faces, result.value.refined

        @staticmethod
        def _apply_full_quality_texture(mesh, selected, operation, options):
            if operation == "coating":
                from services.texture.geometry_coating import apply_geometry_coating
                result = apply_geometry_coating(mesh, selected, **options)
                if not result.is_success:
                    raise ValueError(result.error)
                return result.value
            if operation != "equation":
                from services.texture import apply_displacement
                return apply_displacement(mesh, selected, **options)
            from services.texture.equation_displacement import apply_equation_displacement
            result = apply_equation_displacement(mesh, selected, **options)
            if not result.is_success:
                raise ValueError(result.error)
            return result.value

        def _commit_texture_apply(self, result, source, selected, operation, options, settings) -> None:
            """Commit full-quality Texture geometry on the UI thread."""
            from services.texture.operation_descriptor_factory import build_texture_apply_descriptor

            payload, applied_selected, details = result
            descriptor = build_texture_apply_descriptor(operation, options, settings)
            self._record_texture_history(source, selected, descriptor)
            self.current_mesh = self._texture_mesh_from_payload(payload)
            self.texture_preview_source_mesh = None
            self._texture_apply_selected_faces = set()
            self._clear_texture_preview_cache()
            self.apply_render_settings(reset_camera=False)
            self.selection_controller.set_mesh(self.current_mesh)
            self.selection_controller.selected_face_indices = set(applied_selected)
            self.selection_controller.update_selection_visual()
            self.status.setText(self._texture_apply_status(details))

        @staticmethod
        def _texture_apply_status(details: dict) -> str:
            stages = ["Full-quality texture applied"]
            if details["refined"]:
                stages.append("adaptive mesh")
            if details.get("area_before", 0) > 0:
                before, after = details["area_before"], details["area_after"]
                stages.append(f"Area: {before:.3f} -> {after:.3f} mm2 ({100 * (after / before - 1):+.2f}%)")
            return " | ".join(stages)

        def _handle_texture_apply_failed(self, reason: str) -> None:
            """Restore the source mesh after a failed background Texture Apply."""
            self._restore_texture_preview_mesh()
            self._report_error("Texture Apply failed: {reason}", "Texture Apply Error", "Full-quality displacement could not be completed.", reason)

        def apply_selected_surface_remesh(self, mode: str = "Texture Studio") -> None:
            """Remesh the selected Texture faces to the configured target size."""
            controller = getattr(self, "selection_controller", None)
            size = self.inputs.get(f"{mode}_mesh_size")
            if controller is None or size is None or not controller.selected_face_indices:
                return
            source = self.current_mesh.copy(deep=True)
            selected = set(controller.selected_face_indices)
            payload = self._texture_mesh_payload(source)
            resolution = float(size.value())
            button = self.inputs.get(f"{mode}_generate_mesh_btn")
            self._start_background_task(
                f"texture-remesh-{mode}", "Generating adaptive mesh...",
                lambda: self._remesh_selected_surface_payload(payload, selected, resolution),
                lambda result: self._apply_selected_surface_remesh(result, source, selected, resolution),
                self._handle_surface_remesh_failed, (button,),
            )

        def _apply_selected_surface_remesh(self, result: object, source_mesh, source_selected: set[int], resolution: float) -> None:
            """Commit a completed adaptive mesh from the UI thread."""
            from services.texture.operation_descriptor_factory import build_remesh_operation_descriptor

            descriptor = build_remesh_operation_descriptor(resolution)
            self._record_texture_history(source_mesh, source_selected, descriptor)
            payload, selected = result
            self.current_mesh = self._texture_mesh_from_payload(payload)
            self.apply_render_settings(reset_camera=False)
            controller = self.selection_controller
            controller.set_mesh(self.current_mesh)
            controller.selected_face_indices = selected
            controller.update_selection_visual()
            self.status.setText(f"Adaptive mesh ready: {self.current_mesh.n_cells:,} faces. Review it, then preview or apply.")

        @staticmethod
        def _texture_mesh_payload(mesh):
            """Return VTK-independent mesh arrays that are safe to pass to a worker."""
            return np.asarray(mesh.points, dtype=np.float64).copy(), np.asarray(mesh.faces, dtype=np.int64).copy()

        @staticmethod
        def _texture_mesh_from_payload(payload):
            """Build a UI-thread PyVista mesh from worker-owned array data."""
            import pyvista as pv
            points, faces = payload
            return pv.PolyData(points, faces)

        @classmethod
        def _remesh_selected_surface_payload(cls, payload, selected: set[int], size: float):
            """Run remeshing on a worker-owned PyVista mesh."""
            from services.texture import remesh_selected_surface
            mesh = cls._texture_mesh_from_payload(payload)
            remeshed, remeshed_selected = remesh_selected_surface(mesh, selected, size)
            return cls._texture_mesh_payload(remeshed), remeshed_selected

        def _handle_surface_remesh_failed(self, reason: str) -> None:
            """Report a failed adaptive surface-mesh task."""
            self._report_error("Adaptive mesh failed: {reason}", "Adaptive Mesh Error", "Unable to generate the selected adaptive mesh.", reason)

        def preview_advanced_brick_pattern(self) -> None:
            """Show a texture-only brick preview without generating brick geometry."""
            from ui_components.texture_coating_controls import pattern_uses_coating
            if pattern_uses_coating(self):
                self.preview_texture_operation()
                return
            context = self._advanced_brick_preview_context()
            if context is None:
                return
            payload, selected, pattern, alignment = context
            self._start_advanced_brick_preview(payload, selected, pattern, alignment)

        def _advanced_brick_preview_context(self):
            """Collect validated UI state for a worker-owned brick preview."""
            from services.advanced_brick_apply_log import log_advanced_brick_apply
            controller = getattr(self, "selection_controller", None)
            if controller is None or not controller.selected_face_indices or self.current_mesh is None:
                log_advanced_brick_apply("UI visual preview rejected: no selected surface")
                self.status.setText("Select surface faces before previewing the architectural pattern.")
                return None
            payload = self._texture_mesh_payload(self.current_mesh)
            selected = set(controller.selected_face_indices)
            pattern = self._advanced_brick_definition()
            alignment = self._advanced_brick_alignment_definition()
            return payload, selected, pattern, alignment

        def _start_advanced_brick_preview(self, payload, selected, pattern, alignment) -> None:
            """Dispatch procedural brick preview preparation."""
            self._start_background_task(
                ADVANCED_BRICK_PREVIEW_TASK_ID,
                ADVANCED_BRICK_PREVIEW_STATUS,
                lambda: self._build_advanced_brick_preview(payload, selected, pattern, alignment),
                self._commit_advanced_brick_preview,
                self._handle_advanced_brick_preview_failed,
            )

        def set_advanced_brick_angle(self, _value: float) -> None:
            """Discard an outdated preview after its in-plane rotation changes."""
            self._clear_brick_pattern_preview()
            self.status.setText("Grid angle changed. Preview the brick pattern again.")

        def rotate_advanced_brick_angle_quarter_turn(self, direction: int) -> None:
            """Rotate the advanced brick grid by one signed 90-degree step."""
            from services.texture.advanced_brick_pattern_definition import ADVANCED_BRICK_QUARTER_TURN, rotated_advanced_brick_angle

            from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
            angle = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_grid_angle")
            if angle is None:
                return
            angle.setValue(rotated_advanced_brick_angle(angle.value(), direction))
            self.status.setText(f"Grid rotated {direction * ADVANCED_BRICK_QUARTER_TURN:+.0f}°. Preview the brick pattern again.")

        def apply_advanced_brick_pattern(self) -> None:
            """Append closed brick shells to the current STL-compatible mesh."""
            from ui_components.texture_coating_controls import pattern_uses_coating
            if pattern_uses_coating(self):
                self.apply_texture_operation()
                return
            from services.advanced_brick_apply_log import log_advanced_brick_apply
            controller = getattr(self, "selection_controller", None)
            if controller is None or not controller.selected_face_indices or self.current_mesh is None:
                log_advanced_brick_apply("UI apply rejected: no selected surface")
                self.status.setText("Select surface faces before applying the architectural pattern.")
                return
            source = self.current_mesh.copy(deep=True)
            selected = set(controller.selected_face_indices)
            pattern = self._advanced_brick_definition()
            alignment = self._advanced_brick_alignment_definition()
            payload = self._texture_mesh_payload(source)
            from services.texture.surface_style_catalog import PATTERN_MODE
            button = self.inputs.get(f"{PATTERN_MODE}_apply_btn")
            log_advanced_brick_apply("UI STL apply requested: cells=%s selected=%s", source.n_cells, len(selected))
            started = self._start_background_task(
                "advanced-brick-apply", "Applying architectural pattern to STL mesh...",
                lambda cancel_check: self._apply_advanced_brick_payload(payload, selected, pattern, cancel_check, alignment),
                lambda applied: self._commit_advanced_brick_pattern(applied, source, selected, pattern, alignment),
                self._handle_advanced_brick_apply_failed, (button,), cancellable=True,
            )
            if not started:
                log_advanced_brick_apply("UI apply rejected: task already registered")

        @staticmethod
        def _apply_advanced_brick_payload(payload, selected: set[int], pattern, cancel_check, alignment):
            """Append STL brick shells using worker-owned mesh arrays."""
            from services.texture.advanced_brick_stl_applier import apply_bricks_to_stl_mesh
            from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_REGION_ARRAY
            mesh = MainWindowGeometryProjectMixin._texture_mesh_from_payload(payload)
            applied = apply_bricks_to_stl_mesh(mesh, selected, pattern, alignment, cancel_check)
            geometry = MainWindowGeometryProjectMixin._texture_mesh_payload(applied)
            regions = np.asarray(applied.cell_data[ADVANCED_BRICK_REGION_ARRAY], dtype=np.uint8).copy()
            return geometry, regions

        def _commit_advanced_brick_pattern(self, baked_payload, source_mesh, source_selected: set[int], pattern, alignment) -> None:
            """Commit the STL mesh containing the original surface and brick shells."""
            from services.advanced_brick_apply_log import log_advanced_brick_apply
            from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_REGION_ARRAY
            controller = self.selection_controller
            log_advanced_brick_apply("UI commit started")
            from services.texture.operation_descriptor_factory import build_baked_operation_descriptor

            from services.texture.architectural_patterns import ARCHITECTURAL_LABELS
            title = "Solid Brick Pattern" if pattern.kind == "brick" else f"{ARCHITECTURAL_LABELS[pattern.kind]} Pattern"
            descriptor = build_baked_operation_descriptor("pattern", title)
            self._record_texture_history(source_mesh, source_selected, descriptor)
            log_advanced_brick_apply("UI history recorded")
            geometry, regions = baked_payload
            self.current_mesh = self._texture_mesh_from_payload(geometry)
            self.current_mesh.cell_data[ADVANCED_BRICK_REGION_ARRAY] = regions
            self._advanced_brick_edit_state = self._create_advanced_brick_edit_state(source_mesh, source_selected, pattern, alignment)
            self._set_advanced_brick_edit_enabled(True)
            log_advanced_brick_apply("UI mesh reconstructed: cells=%s", self.current_mesh.n_cells)
            self._clear_brick_pattern_preview()
            log_advanced_brick_apply("UI proxy cleared")
            self.apply_render_settings(reset_camera=False)
            log_advanced_brick_apply("UI render updated")
            controller.set_mesh(self.current_mesh)
            controller.selected_face_indices = set()
            controller.update_selection_visual()
            log_advanced_brick_apply("UI selection updated")
            self.status.setText(f"Apply complete: {self.current_mesh.n_cells:,} STL faces ready for export.")
            log_advanced_brick_apply("UI commit complete: cells=%s", self.current_mesh.n_cells)

        def edit_applied_advanced_brick_pattern(self) -> None:
            """Restore the source and controls of the most recently applied brick pattern."""
            state = getattr(self, "_advanced_brick_edit_state", None)
            if state is None:
                self.status.setText("No applied architectural pattern is available to edit.")
                return
            if not state.matches_applied_mesh(self.current_mesh):
                self.status.setText("The model changed after the pattern operation; use Undo to edit safely.")
                return
            if not self._move_texture_history(self.texture_history.undo, self.texture_operation_tree.undo, "Pattern restored for editing."):
                return
            self._restore_advanced_brick_controls(state)
            self._activate_advanced_brick_source(set(state.selected_ids))
            self._advanced_brick_edit_state = None
            self._set_advanced_brick_edit_enabled(False)
            self.status.setText("Applied pattern restored for editing. Preview, then Apply to replace it.")

        def _create_advanced_brick_edit_state(self, source_mesh, selected_ids: set[int], pattern, alignment):
            """Preserve the source and settings required to revise an applied pattern."""
            from services.texture.advanced_brick_edit_state import AdvancedBrickEditState

            return AdvancedBrickEditState.create(source_mesh, selected_ids, pattern, alignment, self._advanced_brick_color(), self.current_mesh)

        def _restore_advanced_brick_controls(self, state) -> None:
            """Load stored brick parameters into the active advanced pattern controls."""
            from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
            values = (state.pattern.width_mm, state.pattern.height_mm, state.pattern.joint_mm, state.pattern.relief_mm)
            from services.texture.architectural_patterns import ARCHITECTURAL_LABELS
            self.inputs[f"{TEXTURE_PATTERN_PREFIX}_coating_shape"].setCurrentText(ARCHITECTURAL_LABELS[state.pattern.kind])
            for name, value in zip(("brick_width", "brick_height", "joint_width", "relief_depth"), values):
                self.inputs[f"{TEXTURE_PATTERN_PREFIX}_{name}"].setValue(value)
            self.inputs[f"{TEXTURE_PATTERN_PREFIX}_joint_enabled"].setChecked(state.pattern.joint_mm > 0)
            self.inputs[f"{TEXTURE_PATTERN_PREFIX}_grid_angle"].setValue(state.alignment.angle_degrees)
            self.advanced_brick_color = state.color
            self._sync_advanced_brick_color_button()

        def _activate_advanced_brick_source(self, selected_ids: set[int]) -> None:
            """Render the restored source and make its former brick surface selectable."""
            self.apply_render_settings(reset_camera=False)
            controller = self.selection_controller
            controller.set_mesh(self.current_mesh)
            controller.selected_face_indices = selected_ids
            controller.update_selection_visual()

        def _set_advanced_brick_edit_enabled(self, enabled: bool) -> None:
            """Synchronize the edit action with the availability of an applied pattern."""
            from services.texture.surface_style_catalog import PATTERN_MODE
            button = self.inputs.get(f"{PATTERN_MODE}_edit_btn")
            if button is not None:
                button.setEnabled(enabled)

        def _handle_advanced_brick_apply_failed(self, reason: str) -> None:
            """Report a rejected or failed STL mesh application."""
            from services.advanced_brick_apply_log import log_advanced_brick_apply
            log_advanced_brick_apply("UI failure reported: %s", reason)
            self._report_error("Brick apply failed: {reason}", "Brick Apply Error", "Unable to append brick shells to the STL mesh.", reason)

        def _advanced_brick_definition(self):
            """Read the immutable parameter definition for proxy and bake."""
            from services.texture.advanced_brick_pattern_definition import AdvancedBrickPattern
            from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
            names = ("brick_width", "brick_height", "joint_width", "relief_depth")
            values = [self.inputs[f"{TEXTURE_PATTERN_PREFIX}_{name}"].value() for name in names]
            joint_enabled = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_joint_enabled")
            if joint_enabled is not None and not joint_enabled.isChecked():
                values[2] = 0.0
            from services.texture.architectural_patterns import ARCHITECTURAL_LABELS
            selector = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_coating_shape")
            label = selector.currentText() if selector is not None else "Brick"
            kind = next((key for key, value in ARCHITECTURAL_LABELS.items() if value == label), "brick")
            return AdvancedBrickPattern(*values, kind=kind)

        def _advanced_brick_alignment_definition(self):
            """Return the globally anchored direction definition for the brick grid."""
            from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment
            from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
            angle = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_grid_angle")
            return AdvancedBrickAlignment(angle.value() if angle is not None else 0.0)

        def choose_advanced_brick_color(self) -> None:
            """Choose the viewport color used by advanced brick relief cells."""
            from PySide6.QtWidgets import QColorDialog

            selected = QColorDialog.getColor(QColor(self._advanced_brick_color()), self, "Brick Color")
            if not selected.isValid():
                return
            self.advanced_brick_color = selected.name()
            self._sync_advanced_brick_color_button()
            self._refresh_advanced_brick_color()

        def _advanced_brick_color(self) -> str:
            """Return the current advanced brick viewport color."""
            from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_COLOR_DEFAULT

            return str(getattr(self, "advanced_brick_color", ADVANCED_BRICK_COLOR_DEFAULT))

        def _sync_advanced_brick_color_button(self) -> None:
            """Update the compact color selector swatch."""
            from ui_components.button_styles import material_color_button_style

            from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
            button = self.inputs.get(f"{TEXTURE_PATTERN_PREFIX}_color_btn")
            if button is not None:
                button.setStyleSheet(material_color_button_style(self._advanced_brick_color()))

        def _refresh_advanced_brick_color(self) -> None:
            """Refresh an active texture preview or applied brick viewport color."""
            overlays = getattr(self, "_brick_pattern_preview", None)
            if overlays:
                self.preview_advanced_brick_pattern()
                return
            self.apply_render_settings(reset_camera=False)

        def _show_brick_pattern_preview(self, patches) -> None:
            """Render procedural brick shading over existing selected triangles."""
            self._clear_brick_pattern_preview()
            if not patches or self.plotter is None:
                return
            texture = self._advanced_brick_preview_texture() if patches[0].texture_bounds is None else None
            overlays = [self._create_brick_texture_overlay(patch, texture if patch.texture_bounds is None
                        else self._advanced_brick_preview_texture(patch.texture_bounds)) for patch in patches]
            self._brick_pattern_preview = overlays
            for overlay in overlays:
                self.plotter.add(overlay)
            self.plotter.render()

        def _advanced_brick_preview_texture(self, bounds=None):
            """Build the current colorized procedural brick image."""
            from services.texture.advanced_brick_visual_texture import build_advanced_brick_visual_texture

            return build_advanced_brick_visual_texture(self._advanced_brick_definition(), self._brick_preview_color(), bounds)

        @staticmethod
        def _create_brick_texture_overlay(patch, texture):
            """Create one non-pickable texture actor without new brick topology."""
            import vedo

            from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_TEXTURE_ALPHA
            overlay = vedo.Mesh(patch.surface)
            overlay.texture(texture, tcoords=patch.texture_coordinates, repeat=patch.texture_bounds is None)
            overlay.alpha(ADVANCED_BRICK_TEXTURE_ALPHA).pickable(False)
            overlay.mapper.SetResolveCoincidentTopologyToPolygonOffset()
            return overlay

        def _brick_preview_color(self) -> str:
            """Return the selected embedded Pattern color."""
            return self._advanced_brick_color()

        def _clear_brick_pattern_preview(self) -> None:
            """Remove the temporary Pattern overlay without changing the mesh."""
            overlays = getattr(self, "_brick_pattern_preview", None)
            if not overlays or self.plotter is None:
                return
            for overlay in overlays:
                self.plotter.remove(overlay)
            self._brick_pattern_preview = None
            self.plotter.render()

        def closeEvent(self, event) -> None:
            topology = getattr(self, "topology_workspace", None)
            if topology is not None and not topology.prepare_close():
                event.ignore()
                return
            self._close_main_render_settings()
            self.stop_active_operations()
            self.generation_lifecycle.stop_thread_for_shutdown()
            self._save_left_panel_state()
            super().closeEvent(event)
