import json
from pathlib import Path

import numpy as np
from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QLineEdit,
    QDoubleSpinBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
)

try:
    import customtkinter as ctk
except ImportError:
    ctk = None
else:
    ctk.set_appearance_mode("light")

from services.acceleration_settings import (
    gpu_acceleration_available,
    set_gpu_acceleration_enabled,
    set_rust_acceleration_enabled,
)
from services.file_dialog_history import get_open_file_name, get_save_file_name
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.mesh_export_constants import (
    MESH_EXPORT_DEFAULT_FILENAME,
)
from services.mesh_exporter import export_mesh
from services.mesh_spacing import mesh_spacing_text, normalized_mesh_spacing
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_TOGGLE_SUFFIX,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYERS_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)

from constants import (
    DEFAULT_GPU_ACCELERATION_ENABLED,
    DEFAULT_RUST_ACCELERATION_ENABLED,
    GPU_ACCELERATION_STATE_KEY,
    RUST_ACCELERATION_STATE_KEY,
    SECTION_POSITION_MAX,
    SECTION_POSITION_MIN,
)
from localization import (
    UI_LABELS,
)
from ui_components import (
    _NoScrollComboBox,
)
from ui_components.message_dialogs import show_warning_box
from ui_components.mode_value_collectors import (
    STRUCTURE_DENSITY_PROPERTY,
    structure_cell_value,
    structure_density_value,
    structure_field_thickness,
    structure_thickness_control_mode,
)
from ui_components.export_notification import show_export_notification
from ui_components.mesh_export_dialog import select_mesh_export_path

LEFT_PANEL_STATE_FILE = "left_panel_state.json"
LEFT_PANEL_STATE_VERSION = 5
LEFT_PANEL_INPUT_WIDTHS_KEY = "input_panel_widths_by_mode"
LEFT_PANEL_MODE_OPTIONS_KEY = "mode_options"
LEFT_PANEL_SEQUENTIAL_STATES_KEY = "sequential_states"
LEFT_PANEL_BOUND_WIDGETS_ATTR = "_left_panel_state_bound_widget_ids"
LEFT_PANEL_RESTORED_INPUTS_ATTR = "_left_panel_restored_inputs"
LEFT_PANEL_RESTORED_MODE_OPTIONS_ATTR = "_left_panel_restored_mode_options"
LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR = "_left_panel_restored_sequential_states"
LEFT_PANEL_RESTORING_ATTR = "_left_panel_restoring"
LEFT_PANEL_STATE_SAVE_DELAY_MS = 250
CORE_LAYER_VOLUME_STATE_KEYS = (
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
)
APP_VERSION = "2.0"
try:
    from app_version import APP_VERSION
except ImportError:
    pass

class MainWindowGeometryProjectMixin:
        def _load_imported_geometry_from_path(self, path: str) -> None:
            from services.import_geometry import load_imported_geometry

            self.imported_geometry = load_imported_geometry(path)
            self.model_cache.clear()
            self._sync_imported_geometry_boundary_options(auto_select=True)
            self.imported_geometry_label.setText(self.imported_geometry.name)
            self.imported_geometry_label.show()
            self.status.setText(f"Custom geometry loaded and selected as boundary: {self.imported_geometry.name}")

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
            try:
                self._load_imported_geometry_from_path(filename)
            except Exception as exc:
                if self.current_language == "TR":
                    self._report_error(
                        "Geometri yuklenemedi: {reason}",
                        "Ice Aktarma Hatasi",
                        "Ozel geometri yuklenemedi.",
                        exc,
                    )
                else:
                    self._report_error(
                        "Geometry import failed: {reason}",
                        "Import Error",
                        "Custom geometry could not be loaded.",
                        exc,
                    )

        def open_region_designer(self, project_path: str | None = None) -> None:
            from ui_components.region_designer_dialog import RegionDesignerDialog

            dialog = RegionDesignerDialog(self, project_path=project_path)
            dialog.exec()

        def clear_imported_geometry(self) -> None:
            self.imported_geometry = None
            self.model_cache.clear()
            self._clear_imported_geometry_state()
            self.status.setText("Custom geometry cleared.")

        def clear_current_model(self) -> None:
            if self.cancel_active_generation():
                return
            if hasattr(self, "page_builder") and self.page_builder.cancel_region_generation():
                return
            self._close_compare_windows()
            self._hide_visual_preview()
            self.current_model = None
            self.current_mesh = None
            self.current_vedo_mesh = None
            self.gradient_enabled = False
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

        def save_current_stl(self) -> None:
            if self.current_mode in {"Region Studio", "Contacts"} and getattr(self, "region_studio_project", None) is not None:
                self.page_builder._region_studio_export()
                return
            if self.current_model is None:
                self.status.setText(self.tr("save_needed"))
                return
            mesh_format, filename = select_mesh_export_path(self, MESH_EXPORT_DEFAULT_FILENAME)
            if not mesh_format or not filename:
                return
            try:
                export_mesh(filename, self.current_model.vertices, self.current_model.faces, mesh_format)
                exported = [filename]
                wall_parts = getattr(self.current_model, "wall_layer_parts", None) or {}
                if wall_parts:
                    exported.extend(self._export_wall_layer_parts(filename, wall_parts, mesh_format))
                if len(exported) > 1:
                    self.status.setText(f"Saved {len(exported)} mesh files: {Path(filename).parent}")
                else:
                    self.status.setText(self.tr("saved").format(path=filename))
                show_export_notification(self, filename)
            except Exception as exc:
                if self.current_language == "TR":
                    self._report_error(
                        "STL kaydedilemedi: {reason}",
                        "Kaydetme Hatasi",
                        "STL dosyasi kaydedilemedi.",
                        exc,
                    )
                else:
                    self._report_error(
                        "STL export failed: {reason}",
                        "Save Error",
                        "STL file could not be saved.",
                        exc,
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

        def set_selection_mode(self, mode: str) -> None:
            if getattr(self, "selection_controller", None) is not None:
                self.selection_controller.selection_mode = mode

        def on_brush_radius_changed(self, val: int) -> None:
            if getattr(self, "selection_controller", None) is not None:
                self.selection_controller.brush_radius = val

        def select_all_faces(self) -> None:
            if getattr(self, "selection_controller", None) is not None:
                self.selection_controller.select_all()

        def clear_faces(self) -> None:
            if getattr(self, "selection_controller", None) is not None:
                self.selection_controller.clear_selection()

        def on_selection_changed(self, count: int) -> None:
            is_tr = self.current_language == "TR"
            msg = f"SeÃ§ili YÃ¼zey: {count}" if is_tr else f"Selected Faces: {count}"
            self.status.setText(msg)

        def apply_subdivision(self) -> None:
            if getattr(self, "selection_controller", None) is None:
                return
            selected_indices = self.selection_controller.selected_face_indices
            if not selected_indices:
                is_tr = self.current_language == "TR"
                show_warning_box(
                    self,
                    "SeÃ§im Yok" if is_tr else "No Selection",
                    "LÃ¼tfen Ã¶nce detaylandÄ±rÄ±lacak yÃ¼zeyleri fÄ±rÃ§a veya tekil seÃ§imle belirleyin!" if is_tr
                    else "Please select faces first using paint brush or single selection!"
                )
                return

            initial_poly = self.current_mesh.n_cells if self.current_mesh else 0
            from services.texture import subdivide_selected_faces

            try:
                new_mesh, new_selected = subdivide_selected_faces(self.current_mesh, selected_indices)
                self.current_mesh = new_mesh
                self.apply_render_settings(reset_camera=False)

                self.selection_controller.set_mesh(self.current_mesh)
                self.selection_controller.selected_face_indices = new_selected
                self.selection_controller.update_selection_visual()

                final_poly = self.current_mesh.n_cells
                diff = final_poly - initial_poly
                msg = f"Geometri bÃ¶lÃ¼ndÃ¼. +{diff} yeni poligon eklendi!" if self.current_language == "TR" \
                    else f"Geometry subdivided. +{diff} new polygons added!"
                self.status.setText(msg)
            except Exception as exc:
                self._report_error(
                    "Alt bolumleme hatasi: {reason}",
                    "Subdivision Error",
                    "Subdivision failed.",
                    exc
                )

        def on_texture_changed(self, index: int) -> None:
            # Show/hide custom image load button handled dynamically in mode_pages
            pass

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

        def on_scale_slider_changed(self, val: float) -> None:
            pass

        def on_strength_slider_changed(self, val: float) -> None:
            pass

        def apply_displacement(self) -> None:
            if getattr(self, "selection_controller", None) is None:
                return
            selected_indices = self.selection_controller.selected_face_indices
            if not selected_indices:
                is_tr = self.current_language == "TR"
                show_warning_box(
                    self,
                    "SeÃ§im Yok" if is_tr else "No Selection",
                    "LÃ¼tfen kabartma (displacement) uygulayacaÄŸÄ±nÄ±z yÃ¼zeyleri seÃ§in!" if is_tr
                    else "Please select faces to apply displacement!"
                )
                return

            # Doku tipi ve projeksiyon modu
            pattern_combo = self.inputs.get("Texture Studio_pattern")
            combo_tex_idx = pattern_combo.currentIndex() if pattern_combo else 0
            tex_mapping = {0: 'noise', 1: 'stripes', 2: 'bricks', 3: 'custom'}
            texture_type = tex_mapping.get(combo_tex_idx, 'noise')

            if texture_type == 'custom' and not getattr(self, "custom_img_path", None):
                is_tr = self.current_language == "TR"
                show_warning_box(
                    self,
                    "Resim Eksik" if is_tr else "Image Missing",
                    "LÃ¼tfen Ã¶nce 'Ã–zel Doku YÃ¼kle' butonu ile bir resim seÃ§in!" if is_tr
                    else "Please select a custom texture image first!"
                )
                return

            proj_combo = self.inputs.get("Texture Studio_projection")
            proj_idx = proj_combo.currentIndex() if proj_combo else 0
            proj_mapping = {
                0: 'triplanar',
                1: '3d_procedural',
                2: 'z',
                3: 'y',
                4: 'x'
            }
            proj_mode = proj_mapping.get(proj_idx, 'triplanar')

            if proj_mode == '3d_procedural' and texture_type != 'noise':
                is_tr = self.current_language == "TR"
                show_warning_box(
                    self,
                    "Uyumsuz Mod" if is_tr else "Incompatible Mode",
                    "3D Hacimsel mod sadece Perlin GÃ¼rÃ¼ltÃ¼sÃ¼ deseni ile uyumludur!" if is_tr
                    else "3D Procedural mode is only compatible with Perlin Noise pattern!"
                )
                return

            strength_slider = self.inputs.get("Texture Studio_displacement_depth")
            strength = strength_slider.value() if strength_slider else 20

            scale_slider = self.inputs.get("Texture Studio_tiling_scale")
            scale = (scale_slider.value() / 10.0) if scale_slider else 3.0

            try:
                from services.texture import apply_displacement
                displaced_mesh = apply_displacement(
                    self.current_mesh,
                    selected_indices,
                    texture_type=texture_type,
                    proj_mode=proj_mode,
                    strength=strength,
                    scale=scale,
                    custom_img_path=getattr(self, "custom_img_path", None)
                )

                self.current_mesh = displaced_mesh
                self.apply_render_settings(reset_camera=False)

                self.selection_controller.set_mesh(self.current_mesh)
                self.selection_controller.update_selection_visual()

                is_tr = self.current_language == "TR"
                msg = "Kabartma iÅŸlemi baÅŸarÄ±yla uygulandÄ±!" if is_tr else "Displacement mapping successfully applied!"
                self.status.setText(msg)
            except Exception as exc:
                self._report_error(
                    "Kabartma hatasi: {reason}",
                    "Displacement Error",
                    "Displacement mapping failed.",
                    exc
                )

        def _serialize_widget_value(self, widget):
            if hasattr(widget, "currentText"):
                return widget.currentText()
            if isinstance(widget, QLineEdit) and hasattr(widget, "value"):
                return widget.value()
            if isinstance(widget, QLineEdit):
                return widget.text()
            if isinstance(widget, QDoubleSpinBox):
                return widget.value()
            if isinstance(widget, (QSpinBox, QSlider)):
                return widget.value()
            if isinstance(widget, QPlainTextEdit):
                return widget.toPlainText()
            if isinstance(widget, QCheckBox):
                return widget.isChecked()
            if isinstance(widget, QPushButton) and widget.isCheckable():
                return widget.isChecked()
            return None

        def _apply_widget_value(self, widget, value) -> None:
            if value is None:
                return
            if isinstance(widget, QLineEdit) and hasattr(widget, "setValue"):
                try:
                    widget.setValue(float(value))
                except (TypeError, ValueError):
                    return
            elif isinstance(widget, QLineEdit):
                widget.setText(str(value))
            elif isinstance(widget, QDoubleSpinBox):
                try:
                    widget.setValue(float(value))
                except (TypeError, ValueError):
                    return
            elif isinstance(widget, (QSpinBox, QSlider)):
                try:
                    widget.setValue(int(float(value)))
                except (TypeError, ValueError):
                    return
            elif isinstance(widget, QPlainTextEdit):
                widget.setPlainText(str(value))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QPushButton) and widget.isCheckable():
                widget.setChecked(bool(value))
            elif isinstance(widget, (QComboBox, _NoScrollComboBox)):
                text = str(value)
                index = widget.findData(text)
                if index < 0:
                    index = widget.findText(text)
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif hasattr(widget, "setCurrentText"):
                widget.setCurrentText(str(value))

        def _left_panel_state_path(self) -> Path:
            base_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
            if not base_dir:
                base_dir = str(Path.home() / ".gitterburg")
            app_data_dir = Path(base_dir)
            app_data_dir.mkdir(parents=True, exist_ok=True)
            return app_data_dir / LEFT_PANEL_STATE_FILE

        def _collect_left_panel_state(self) -> dict:
            inputs: dict[str, object] = self._saved_left_panel_inputs()
            for key, widget in self.inputs.items():
                if key.startswith("Hybrid_") and key in {"Hybrid_type", "Hybrid_custom_enabled", "Hybrid_custom_eq"}:
                    continue
                value = self._serialize_widget_value(widget)
                if value is not None:
                    inputs[key] = value
            return {
                "version": LEFT_PANEL_STATE_VERSION,
                "main_tab_id": self.current_main_tab,
                "sub_tab_id": self.current_mode,
                "inputs": inputs,
                RUST_ACCELERATION_STATE_KEY: bool(getattr(self, "rust_acceleration_enabled", False)),
                GPU_ACCELERATION_STATE_KEY: bool(getattr(self, "gpu_acceleration_enabled", DEFAULT_GPU_ACCELERATION_ENABLED)),
                LEFT_PANEL_INPUT_WIDTHS_KEY: self._collect_input_panel_widths(),
                LEFT_PANEL_MODE_OPTIONS_KEY: self._collect_left_panel_mode_options(),
                LEFT_PANEL_SEQUENTIAL_STATES_KEY: self._collect_left_panel_sequential_states(),
            }

        def _saved_left_panel_inputs(self) -> dict[str, object]:
            saved = getattr(self, LEFT_PANEL_RESTORED_INPUTS_ATTR, {})
            return dict(saved) if isinstance(saved, dict) else {}

        def _collect_left_panel_mode_options(self) -> dict[str, object]:
            return {
                "coordinate_systems": {
                    str(mode): str(system)
                    for mode, system in getattr(self, "coordinate_systems", {}).items()
                },
                "gradient_coord_system": str(getattr(self, "_gradient_coord_system", "cartesian")),
                "gradient_mode": str(getattr(self, "_gradient_mode", "density")),
                "graded_mode": str(getattr(self, "graded_mode_value", "mm")),
                "lattice_variant": str(getattr(self, "lattice_variant", "Strut")),
                "mesh_units": self._collect_mesh_unit_state(),
            }

        def _collect_mesh_unit_state(self) -> dict[str, str]:
            units: dict[str, str] = {}
            for key, meta in self.input_meta.items():
                unit_widget = meta.get("unit") if isinstance(meta, dict) else None
                if self._is_mesh_input_key(str(key)) and unit_widget is not None and hasattr(unit_widget, "currentText"):
                    units[str(key)] = str(unit_widget.currentText())
            return units

        def _collect_left_panel_sequential_states(self) -> dict[str, dict]:
            states = self._saved_left_panel_sequential_states()
            for mode in getattr(self, "all_modes", []):
                if self._should_collect_left_panel_sequential_mode(mode):
                    states[str(mode)] = self._collect_left_panel_sequential_mode_state(mode)
            return states

        def _saved_left_panel_sequential_states(self) -> dict[str, dict]:
            saved = getattr(self, LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR, {})
            if not isinstance(saved, dict):
                return {}
            return {str(mode): dict(state) for mode, state in saved.items() if isinstance(state, dict)}

        def _should_collect_left_panel_sequential_mode(self, mode: str) -> bool:
            if not self._is_left_panel_sequential_mode(mode):
                return False
            return self._is_left_panel_mode_created(mode) and hasattr(self, "page_builder")

        def _collect_left_panel_sequential_mode_state(self, mode: str) -> dict:
            structures, merges = self.page_builder._capture_sequential_state(mode)
            return {
                "region_count": len(structures),
                "regions": structures,
                "merge_regions": merges,
            }

        def _is_left_panel_sequential_mode(self, mode: str) -> bool:
            return mode == "Hybrid" or mode == CORE_LAYERS_MODE or self._is_fusion_mode(mode)

        def _is_left_panel_mode_created(self, mode: str) -> bool:
            created = getattr(self, "_created_mode_pages", None)
            return created is None or mode in created

        def _collect_input_panel_widths(self) -> dict[str, int]:
            widths = getattr(self, "_manual_input_panel_width_by_mode", {})
            return {
                str(mode): self._clamp_input_panel_width(int(width))
                for mode, width in widths.items()
                if self._is_valid_panel_width(mode, width)
            }

        @staticmethod
        def _is_valid_panel_width(mode: object, width: object) -> bool:
            try:
                int(width)
            except (TypeError, ValueError):
                return False
            return str(mode).strip() != ""

        def _restore_input_panel_widths(self, state: dict) -> None:
            widths = state.get(LEFT_PANEL_INPUT_WIDTHS_KEY, {})
            if not isinstance(widths, dict):
                widths = {}
            self._manual_input_panel_width_by_mode = self._normalized_panel_widths(widths)

        def _normalized_panel_widths(self, widths: dict) -> dict[str, int]:
            result: dict[str, int] = {}
            for mode, width in widths.items():
                if self._should_restore_panel_width(mode, width):
                    result[str(mode)] = self._clamp_input_panel_width(int(width))
            return result

        def _should_restore_panel_width(self, mode: object, width: object) -> bool:
            return (
                str(mode) in getattr(self, "all_modes", [])
                and self._is_valid_panel_width(mode, width)
            )

        def _apply_left_panel_state(self, state: dict) -> None:
            self._remember_left_panel_state(state)
            was_restoring = bool(getattr(self, LEFT_PANEL_RESTORING_ATTR, False))
            setattr(self, LEFT_PANEL_RESTORING_ATTR, True)
            try:
                self._apply_left_panel_state_values(state)
            finally:
                setattr(self, LEFT_PANEL_RESTORING_ATTR, was_restoring)

        def _remember_left_panel_state(self, state: dict) -> None:
            inputs = state.get("inputs", {})
            mode_options = state.get(LEFT_PANEL_MODE_OPTIONS_KEY, {})
            sequential = state.get(LEFT_PANEL_SEQUENTIAL_STATES_KEY, {})
            self._left_panel_restored_version = int(state.get("version", LEFT_PANEL_STATE_VERSION) or LEFT_PANEL_STATE_VERSION)
            setattr(self, LEFT_PANEL_RESTORED_INPUTS_ATTR, dict(inputs) if isinstance(inputs, dict) else {})
            setattr(self, LEFT_PANEL_RESTORED_MODE_OPTIONS_ATTR, dict(mode_options) if isinstance(mode_options, dict) else {})
            setattr(self, LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR, dict(sequential) if isinstance(sequential, dict) else {})

        def _apply_left_panel_state_values(self, state: dict) -> None:
            version = int(state.get("version", 1) or 1)
            main_tab_id = state.get("main_tab_id", "lattice")
            sub_tab_id = state.get("sub_tab_id", self.sub_tabs_by_main.get(main_tab_id, ["Normal"])[0])
            if main_tab_id not in self.sub_tabs_by_main:
                main_tab_id = "lattice"
            if sub_tab_id not in self.sub_tabs_by_main.get(main_tab_id, []):
                sub_tab_id = self.sub_tabs_by_main[main_tab_id][0]

            self._apply_left_panel_mode_options()
            input_values = state.get("inputs", {})
            self._apply_left_panel_input_values(input_values, version)
            self._apply_rust_acceleration_state(state)
            self._apply_gpu_acceleration_state(state)
            self._restore_input_panel_widths(state)
            self.switch_main_tab(main_tab_id)
            self.switch_sub_tab(sub_tab_id)
            for mode in self.all_modes:
                if f"{mode}_bound" in self.inputs:
                    self.update_radius_state(mode)

        def _apply_left_panel_input_values(
            self,
            input_values: dict,
            version: int,
            allowed_keys: set[str] | None = None,
        ) -> None:
            if not isinstance(input_values, dict):
                return
            self._apply_core_layer_toggle_values(input_values, allowed_keys)
            self._apply_regular_input_values(input_values, version, allowed_keys)

        def _apply_core_layer_toggle_values(self, input_values: dict, allowed_keys: set[str] | None) -> None:
            for key, value in input_values.items():
                if allowed_keys is not None and key not in allowed_keys:
                    continue
                if str(key).endswith(CORE_LAYER_TOGGLE_SUFFIX):
                    self._apply_widget_value(self.inputs.get(key), value)

        def _apply_regular_input_values(
            self,
            input_values: dict,
            version: int,
            allowed_keys: set[str] | None,
        ) -> None:
            for key, value in input_values.items():
                if allowed_keys is not None and key not in allowed_keys:
                    continue
                if str(key).endswith(CORE_LAYER_TOGGLE_SUFFIX):
                    continue
                self._apply_regular_input_value(str(key), value, version)

        def _apply_regular_input_value(self, key: str, value: object, version: int) -> None:
            widget = self.inputs.get(key)
            if widget is None:
                return
            migrated = self._migrated_left_panel_input_value(key, value, version)
            if self._is_mesh_input_key(key):
                migrated = mesh_spacing_text(migrated, self._mesh_unit_for_project_key(key))
            self._apply_widget_value(widget, migrated)

        def _mesh_unit_for_project_key(self, key: str) -> str:
            unit_widget = self.input_meta.get(key, {}).get("unit")
            if unit_widget is not None and hasattr(unit_widget, "currentText"):
                return str(unit_widget.currentText())
            return "mm"

        def _migrated_left_panel_input_value(self, key: str, value: object, version: int) -> object:
            if version == 2 and self._is_mesh_input_key(key):
                return self._migrate_mesh_percent_value(value, self._mesh_percent_to_points_v2)
            if version == 3 and self._is_mesh_input_key(key):
                return self._migrate_mesh_percent_value(value, self.mesh_percent_to_points)
            if self._is_mesh_input_key(key):
                return normalized_mesh_spacing(value)
            return value

        def _migrate_mesh_percent_value(self, value: object, converter) -> object:
            try:
                return converter(float(value))
            except (TypeError, ValueError):
                return value

        def _apply_left_panel_mode_options(self, mode: str | None = None) -> None:
            options = getattr(self, LEFT_PANEL_RESTORED_MODE_OPTIONS_ATTR, {})
            if not isinstance(options, dict):
                return
            self._apply_left_panel_coordinate_options(options, mode)
            self._apply_left_panel_lattice_variant(options)
            self._apply_left_panel_gradient_mode(options, mode)
            self._apply_left_panel_graded_mode(options, mode)

        def _apply_left_panel_coordinate_options(self, options: dict, mode: str | None) -> None:
            systems = options.get("coordinate_systems", {})
            if isinstance(systems, dict):
                self.coordinate_systems = {
                    str(key): str(value)
                    for key, value in systems.items()
                    if value in {"cartesian", "cylindrical", "spherical"}
                }
            gradient_system = str(options.get("gradient_coord_system", getattr(self, "_gradient_coord_system", "cartesian")))
            self._gradient_coord_system = gradient_system if gradient_system in {"cartesian", "cylindrical", "spherical"} else "cartesian"
            if mode == "Gradient" and hasattr(getattr(self, "page_builder", None), "_set_gradient_coordinate_system"):
                self.page_builder._set_gradient_coordinate_system(self._gradient_coord_system)
            self._apply_mesh_unit_state(options.get("mesh_units", {}), mode)

        def _apply_mesh_unit_state(self, units: object, mode: str | None = None) -> None:
            if not isinstance(units, dict):
                return
            for key, unit in units.items():
                if mode is not None and not str(key).startswith(f"{mode}_"):
                    continue
                unit_widget = self.input_meta.get(str(key), {}).get("unit")
                if unit_widget is not None and hasattr(unit_widget, "setCurrentText"):
                    unit_widget.setCurrentText(str(unit))

        def _apply_left_panel_lattice_variant(self, options: dict) -> None:
            variant = str(options.get("lattice_variant", getattr(self, "lattice_variant", "Strut")))
            if variant not in {"Strut", "Sheet"}:
                return
            self.lattice_variant = variant
            if hasattr(self, "page_builder"):
                self.page_builder.refresh_lattice_family_ui()

        def _apply_left_panel_gradient_mode(self, options: dict, mode: str | None) -> None:
            gradient_mode = str(options.get("gradient_mode", getattr(self, "_gradient_mode", "density")))
            if gradient_mode not in {"density", "cell_pitch"}:
                gradient_mode = "density"
            self._gradient_mode = gradient_mode
            if mode in {None, "Gradient"} and hasattr(self, "_set_gradient_mode"):
                self._set_gradient_mode(gradient_mode)

        def _apply_left_panel_graded_mode(self, options: dict, mode: str | None) -> None:
            graded_mode = str(options.get("graded_mode", getattr(self, "graded_mode_value", "mm")))
            self.graded_mode_value = "count" if graded_mode == "count" else "mm"
            if mode not in {None, "Graded"}:
                return
            page_builder = getattr(self, "page_builder", None)
            if hasattr(page_builder, "_on_graded_mode_changed"):
                page_builder._on_graded_mode_changed(self.graded_mode_value)
            if hasattr(page_builder, "_refresh_graded_mode_buttons"):
                self._sync_left_panel_graded_buttons()

        def _sync_left_panel_graded_buttons(self) -> None:
            buttons = getattr(self, "graded_mode_buttons", {})
            for key, button in buttons.items():
                button.blockSignals(True)
                button.setChecked(key == getattr(self, "graded_mode_value", "mm"))
                button.blockSignals(False)
            self.page_builder._refresh_graded_mode_buttons()

        def _apply_pending_left_panel_state_for_mode(self, mode: str, input_keys: set[str] | None) -> None:
            version = int(getattr(self, "_left_panel_restored_version", LEFT_PANEL_STATE_VERSION) or LEFT_PANEL_STATE_VERSION)
            input_values = getattr(self, LEFT_PANEL_RESTORED_INPUTS_ATTR, {})
            was_restoring = bool(getattr(self, LEFT_PANEL_RESTORING_ATTR, False))
            setattr(self, LEFT_PANEL_RESTORING_ATTR, True)
            try:
                self._apply_left_panel_mode_options(mode)
                self._apply_left_panel_input_values(input_values, version, input_keys)
                self._apply_pending_left_panel_sequential_state(mode)
            finally:
                setattr(self, LEFT_PANEL_RESTORING_ATTR, was_restoring)

        def _apply_pending_left_panel_sequential_state(self, mode: str) -> None:
            states = getattr(self, LEFT_PANEL_RESTORED_SEQUENTIAL_ATTR, {})
            mode_state = states.get(mode) if isinstance(states, dict) else None
            if not isinstance(mode_state, dict) or not self._is_left_panel_sequential_mode(mode):
                return
            self._rebuild_left_panel_sequential_mode(mode, mode_state)
            self._apply_left_panel_sequential_widgets(mode, mode_state)

        def _rebuild_left_panel_sequential_mode(self, mode: str, mode_state: dict) -> None:
            regions = mode_state.get("regions", [])
            region_count = max(2, int(mode_state.get("region_count", len(regions) or 3)))
            self.page_builder._rebuild_sequential_regions(mode, region_count)
            state = self._sequential_mode_state(mode)
            count_input = getattr(self, state["count_input_attr"], None)
            if count_input is not None:
                count_input.setText(str(region_count))

        def _apply_left_panel_sequential_widgets(self, mode: str, mode_state: dict) -> None:
            state = self._sequential_mode_state(mode)
            structures = getattr(self, state["structure_widgets_attr"], [])
            merges = getattr(self, state["merge_widgets_attr"], [])
            for index, region_state in enumerate(mode_state.get("regions", [])):
                if index < len(structures):
                    self._apply_left_panel_structure_state(structures[index], region_state, index)
            for index, merge_state in enumerate(mode_state.get("merge_regions", [])):
                if index < len(merges):
                    self._apply_left_panel_merge_state(merges[index], merge_state)

        def _apply_left_panel_structure_state(self, region: dict, state: dict, index: int) -> None:
            region["name"].setText(str(state.get("name", f"Structure {index + 1}")))
            self._apply_widget_value(region["family"], self._left_panel_family_display(state.get("family")))
            self._apply_widget_value(region["tpms"], state.get("tpms"))
            self._apply_widget_value(region["custom"], state.get("custom_enabled"))
            region["eq"].setPlainText(str(state.get("custom_equation", "")))
            region["density"].setText(str(state.get("density", "30")))
            self._apply_structure_parameter_state(region, state)
            self._apply_left_panel_core_volume_state(region, state)
            self._apply_left_panel_structure_color(region, state)

        def _apply_left_panel_core_volume_state(self, region: dict, state: dict) -> None:
            for key in CORE_LAYER_VOLUME_STATE_KEYS:
                if key in state:
                    self._apply_widget_value(region.get(key), state.get(key))

        def _left_panel_family_display(self, value: object) -> str:
            family = str(value or "").strip().lower()
            labels = {"tpms": "TPMS", "lattice": "Lattice", "porous": "Porous"}
            return labels.get(family, str(value or "TPMS"))

        def _apply_left_panel_structure_color(self, region: dict, state: dict) -> None:
            color = state.get("color")
            chip = region.get("color_chip")
            styler = region.get("color_chip_style")
            if not isinstance(color, str) or chip is None or styler is None:
                return
            chip.setProperty("structure_color", color)
            chip.setStyleSheet(styler(color))
            if "frame" in region and hasattr(self.page_builder, "_refresh_sequential_ui"):
                self.page_builder._refresh_sequential_ui(self.current_mode)

        def _apply_left_panel_merge_state(self, region: dict, state: dict) -> None:
            self._apply_widget_value(region["method"], state.get("method_display", state.get("method")))
            self._apply_widget_value(region.get("tolerance"), state.get("contact_tolerance"))
            self._apply_widget_value(region.get("boundary_position"), state.get("boundary_position"))
            self._apply_widget_value(region.get("interphase_enabled"), state.get("interphase_enabled"))
            self._apply_widget_value(region.get("interphase_thickness"), state.get("interphase_thickness"))
            self._apply_widget_value(region.get("interphase_family"), state.get("interphase_family"))
            self._apply_widget_value(region.get("interphase_structure"), state.get("interphase_structure"))
            self._apply_widget_value(region.get("interphase_cell"), state.get("interphase_cell"))
            self._apply_widget_value(region.get("interphase_density"), state.get("interphase_density"))
            for key, value in state.get("parameters", {}).items():
                self._apply_widget_value(region.get("param_widgets", {}).get(key), value)

        def _bind_left_panel_state_save_for_inputs(self, input_keys: set[str] | None = None) -> None:
            keys = input_keys if input_keys is not None else set(self.inputs)
            for key in keys:
                self._bind_left_panel_state_save_widget(self.inputs.get(key))

        def _bind_left_panel_state_save_for_mode(self, mode: str, input_keys: set[str] | None = None) -> None:
            self._bind_left_panel_state_save_for_inputs(input_keys)
            for widget in self._left_panel_sequential_widgets(mode):
                self._bind_left_panel_state_save_widget(widget)

        def _left_panel_sequential_widgets(self, mode: str) -> list:
            if not self._is_left_panel_sequential_mode(mode):
                return []
            state = self._sequential_mode_state(mode)
            widgets = [getattr(self, state["count_input_attr"], None)]
            for region in getattr(self, state["structure_widgets_attr"], []):
                widgets.extend(self._left_panel_structure_widgets(region))
            for merge in getattr(self, state["merge_widgets_attr"], []):
                widgets.extend(self._left_panel_merge_widgets(merge))
            return [widget for widget in widgets if widget is not None]

        @staticmethod
        def _left_panel_structure_widgets(region: dict) -> list:
            keys = (
                "name", "family", "tpms", "cell", "density_mode", "density", "custom", "eq",
                *CORE_LAYER_VOLUME_STATE_KEYS,
            )
            return [region.get(key) for key in keys]

        @staticmethod
        def _left_panel_merge_widgets(merge: dict) -> list:
            widgets = [
                merge.get(key)
                for key in (
                    "method", "tolerance", "boundary_position", "interphase_enabled",
                    "interphase_thickness", "interphase_family", "interphase_structure",
                    "interphase_cell", "interphase_density",
                )
            ]
            widgets.extend(merge.get("param_widgets", {}).values())
            return widgets

        def _bind_left_panel_state_save_widget(self, widget) -> None:
            if widget is None:
                return
            bound = getattr(self, LEFT_PANEL_BOUND_WIDGETS_ATTR, set())
            if id(widget) in bound:
                return
            self._connect_left_panel_state_save_widget(widget)
            bound.add(id(widget))
            setattr(self, LEFT_PANEL_BOUND_WIDGETS_ATTR, bound)

        def _connect_left_panel_state_save_widget(self, widget) -> None:
            if self._connect_left_panel_text_save_widget(widget):
                return
            if self._connect_left_panel_toggle_save_widget(widget):
                return
            if self._connect_left_panel_numeric_save_widget(widget):
                return
            self._connect_left_panel_combo_save_widget(widget)

        def _connect_left_panel_text_save_widget(self, widget) -> bool:
            if isinstance(widget, QLineEdit):
                widget.textChanged.connect(lambda _text: self._schedule_left_panel_state_save())
                return True
            if isinstance(widget, QPlainTextEdit):
                widget.textChanged.connect(self._schedule_left_panel_state_save)
                return True
            return False

        def _connect_left_panel_toggle_save_widget(self, widget) -> bool:
            if isinstance(widget, QCheckBox):
                widget.toggled.connect(lambda _checked: self._schedule_left_panel_state_save())
                return True
            if isinstance(widget, QPushButton) and widget.isCheckable():
                widget.toggled.connect(lambda _checked: self._schedule_left_panel_state_save())
                return True
            return False

        def _connect_left_panel_numeric_save_widget(self, widget) -> bool:
            if isinstance(widget, QSlider):
                widget.valueChanged.connect(lambda _value: self._schedule_left_panel_state_save())
                return True
            if isinstance(widget, (QDoubleSpinBox, QSpinBox)):
                widget.valueChanged.connect(lambda _value: self._schedule_left_panel_state_save())
                return True
            return False

        def _connect_left_panel_combo_save_widget(self, widget) -> None:
            if hasattr(widget, "currentTextChanged"):
                widget.currentTextChanged.connect(lambda _text: self._schedule_left_panel_state_save())

        def _apply_rust_acceleration_state(self, state: dict) -> None:
            enabled = bool(state.get(RUST_ACCELERATION_STATE_KEY, DEFAULT_RUST_ACCELERATION_ENABLED))
            self.rust_acceleration_enabled = enabled
            set_rust_acceleration_enabled(enabled)
            checkbox = getattr(self, "rust_acceleration_checkbox", None)
            if checkbox is not None:
                checkbox.setChecked(enabled)

        def _apply_gpu_acceleration_state(self, state: dict) -> None:
            requested = bool(state.get(GPU_ACCELERATION_STATE_KEY, DEFAULT_GPU_ACCELERATION_ENABLED))
            enabled = bool(requested and gpu_acceleration_available())
            self.gpu_acceleration_enabled = enabled
            set_gpu_acceleration_enabled(enabled)
            checkbox = getattr(self, "gpu_acceleration_checkbox", None)
            if checkbox is not None:
                checkbox.setChecked(enabled)

        def _schedule_left_panel_state_save(self) -> None:
            if bool(getattr(self, LEFT_PANEL_RESTORING_ATTR, False)):
                return
            timer = getattr(self, "_left_panel_state_save_timer", None)
            if timer is None:
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(self._save_left_panel_state)
                self._left_panel_state_save_timer = timer
            timer.start(LEFT_PANEL_STATE_SAVE_DELAY_MS)

        def _restore_left_panel_state(self) -> None:
            try:
                state_path = self._left_panel_state_path()
            except Exception:
                return
            if not state_path.exists():
                return
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
            except Exception:
                return
            if not isinstance(state, dict):
                return
            try:
                self._apply_left_panel_state(state)
            except Exception:
                pass

        def _save_left_panel_state(self) -> None:
            try:
                state = self._collect_left_panel_state()
                self._left_panel_state_path().write_text(
                    json.dumps(state, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception:
                pass

        def _collect_merge_parameter_value(self, control):
            if isinstance(control, QDoubleSpinBox):
                return float(control.value())
            if hasattr(control, "currentText"):
                return control.currentText()
            try:
                return float((control.text() or "").strip())
            except (AttributeError, ValueError, TypeError):
                return getattr(control, "text", lambda: None)()

        def _collect_structure_parameter_state(self, region: dict) -> dict:
            return {
                "cell": structure_cell_value(region),
                THICKNESS_CONTROL_MODE_KEY: structure_thickness_control_mode(region),
                FIELD_THICKNESS_KEY: structure_field_thickness(region),
            }

        def _apply_structure_parameter_state(self, region: dict, state: dict) -> None:
            if region.get("cell") is None:
                return
            field = region.get("density")
            if field is not None:
                field.setProperty(STRUCTURE_DENSITY_PROPERTY, str(state.get("density", "30")))
                field.setProperty(FIELD_THICKNESS_KEY, str(state.get(FIELD_THICKNESS_KEY, "1")))
            self._apply_widget_value(region.get("cell"), state.get("cell"))
            use_density = str(state.get(THICKNESS_CONTROL_MODE_KEY, "density")) != THICKNESS_CONTROL_MODE
            self._apply_widget_value(region.get("density_mode"), use_density)

        def collect_project_state(self) -> dict:
            inputs = {}
            for key, widget in self.inputs.items():
                if key.startswith("Hybrid_") and key in {"Hybrid_type", "Hybrid_custom_enabled", "Hybrid_custom_eq"}:
                    continue
                value = self._serialize_widget_value(widget)
                if value is not None:
                    inputs[key] = value

            def _capture_sequential(mode: str) -> dict:
                state = self._sequential_mode_state(mode)
                regions = []
                for index, region in enumerate(getattr(self, state["structure_widgets_attr"], []), start=1):
                    region_state = {
                        "name": region["name"].text().strip() or f"Structure {index}",
                        "family": region["family"].currentText(),
                        "tpms": region["tpms"].currentData() or region["tpms"].currentText(),
                        "custom_enabled": region["custom"].isChecked(),
                        "custom_equation": region["eq"].toPlainText(),
                        "density": structure_density_value(region),
                        "color": self._sequential_structure_color(region, index - 1),
                    }
                    if region.get("cell") is not None:
                        region_state.update(self._collect_structure_parameter_state(region))
                    regions.append(region_state)
                merge_regions = []
                for region in getattr(self, state["merge_widgets_attr"], []):
                    merge_regions.append({
                        "method": region["method"].currentData() or region["method"].currentText(),
                        "contact_tolerance": region["tolerance"].value() if region.get("tolerance") is not None else 0.0,
                        "boundary_position": region["boundary_position"].value() if region.get("boundary_position") is not None else None,
                        "interphase_enabled": bool(region.get("interphase_enabled").isChecked()) if region.get("interphase_enabled") is not None else False,
                        "interphase_thickness": float(region.get("interphase_thickness").value()) if region.get("interphase_thickness") is not None else 0.0,
                        "interphase_family": str(region.get("interphase_family").currentText()).strip() if region.get("interphase_family") is not None else "Solid",
                        "interphase_structure": region.get("interphase_structure").currentData() or region.get("interphase_structure").currentText() if region.get("interphase_structure") is not None else "Solid",
                        "interphase_cell": region.get("interphase_cell").text() if region.get("interphase_cell") is not None else "1",
                        "interphase_density": region.get("interphase_density").text() if region.get("interphase_density") is not None else "30",
                        "parameters": {
                            key: self._collect_merge_parameter_value(widget)
                            for key, widget in region.get("param_widgets", {}).items()
                        },
                    })
                return {
                    "region_count": len(regions),
                    "regions": regions,
                    "merge_regions": merge_regions,
                }

            hybrid_state = _capture_sequential("Hybrid")
            fusion_states = {
                mode: _capture_sequential(mode)
                for mode in self.all_modes
                if self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE
            }

            return {
                "version": 5,
                "language": self.current_language,
                "main_tab_id": self.current_main_tab,
                "sub_tab_id": self.current_mode,
                "inputs": inputs,
                "mesh_units": self._collect_mesh_unit_state(),
                "coordinate_systems": {
                    str(mode): str(system)
                    for mode, system in getattr(self, "coordinate_systems", {}).items()
                },
                "imported_geometry_path": self.imported_geometry.path if self.imported_geometry else None,
                "hybrid_region_count": hybrid_state["region_count"],
                "hybrid_regions": hybrid_state["regions"],
                "hybrid_merge_regions": hybrid_state["merge_regions"],
                "fusion_sequential_states": fusion_states,
                "appearance": {
                    "color": self.current_color,
                    "tone": self.current_tone,
                    "lighting": self.current_lighting,
                    "matte_enabled": self.matte_enabled,
                    "matte_strength": self.matte_strength,
                    "designer_render_enabled": self.designer_render_enabled,
                    "gradient_enabled": self.gradient_enabled,
                    "field_view_enabled": self.field_view_enabled,
                    "section_enabled": self.section_enabled,
                    "section_axis": self.section_axis,
                    "section_position": self.section_position,
                    "section_cap_enabled": self.section_cap_enabled,
                    "section_cap_color": self.section_cap_color,
                    "roughness": self.roughness_slider.value(),
                    "metallic": self.metallic_slider.value(),
                    "light_az": self.light_az_slider.value(),
                    "light_el": self.light_el_slider.value(),
                    "custom_camera_views": {
                        name: {
                            "normal": [float(v) for v in vectors[0]],
                            "up": [float(v) for v in vectors[1]],
                        }
                        for name, vectors in getattr(self, "custom_camera_views", {}).items()
                    },
                },
            }

        def apply_project_state(self, state: dict) -> list[str]:
            warnings: list[str] = []
            version = int(state.get("version", 1) or 1)
            language = state.get("language", "EN")
            if language in {"EN", "TR"}:
                self.set_language(language)

            hybrid_regions = state.get("hybrid_regions", [])
            hybrid_merge_regions = state.get("hybrid_merge_regions", [])
            hybrid_count = max(2, state.get("hybrid_region_count", len(hybrid_regions) or 3))
            self.page_builder._rebuild_hybrid_regions(hybrid_count)
            if hasattr(self, "hybrid_count_input"):
                self.hybrid_count_input.setText(str(hybrid_count))

            input_values = state.get("inputs", {})
            self._apply_mesh_unit_state(state.get("mesh_units", {}))
            for key, value in input_values.items():
                if str(key).endswith(CORE_LAYER_TOGGLE_SUFFIX):
                    self._apply_widget_value(self.inputs.get(key), value)
            for key, value in input_values.items():
                if str(key).endswith(CORE_LAYER_TOGGLE_SUFFIX):
                    continue
                widget = self.inputs.get(key)
                if widget is not None:
                    if version == 2 and self._is_mesh_input_key(key):
                        try:
                            value = self._mesh_percent_to_points_v2(float(value))
                        except (TypeError, ValueError):
                            pass
                    elif version == 3 and self._is_mesh_input_key(key):
                        try:
                            value = self.mesh_percent_to_points(float(value))
                        except (TypeError, ValueError):
                            pass
                    elif self._is_mesh_input_key(key):
                        value = normalized_mesh_spacing(value)
                    if self._is_mesh_input_key(key):
                        value = mesh_spacing_text(value, self._mesh_unit_for_project_key(key))
                    self._apply_widget_value(widget, value)
            self.coordinate_systems = {
                str(mode): str(system)
                for mode, system in state.get("coordinate_systems", {}).items()
                if system in {"cartesian", "cylindrical", "spherical"}
            }

            imported_path = state.get("imported_geometry_path")
            if imported_path:
                try:
                    self._load_imported_geometry_from_path(imported_path)
                except Exception as exc:
                    self._clear_imported_geometry_state()
                    warnings.append(f"Imported boundary could not be restored: {exc}")
            else:
                self._clear_imported_geometry_state()

            for index, region_state in enumerate(hybrid_regions):
                if index >= len(self.hybrid_region_widgets):
                    break
                region = self.hybrid_region_widgets[index]
                region["name"].setText(str(region_state.get("name", f"S{index + 1}")))
                self._apply_widget_value(region["family"], region_state.get("family"))
                self._apply_widget_value(region["tpms"], region_state.get("tpms"))
                self._apply_widget_value(region["custom"], region_state.get("custom_enabled"))
                region["eq"].setPlainText(str(region_state.get("custom_equation", "")))
                region["density"].setText(str(region_state.get("density", "30")))
                self._apply_structure_parameter_state(region, region_state)
            for index, merge_state in enumerate(hybrid_merge_regions):
                if index >= len(getattr(self, "hybrid_merge_widgets", [])):
                    break
                region = self.hybrid_merge_widgets[index]
                self._apply_widget_value(region["method"], merge_state.get("method"))
                self._apply_widget_value(region.get("tolerance"), merge_state.get("contact_tolerance"))
                self._apply_widget_value(region.get("boundary_position"), merge_state.get("boundary_position"))
                self._apply_widget_value(region.get("interphase_enabled"), merge_state.get("interphase_enabled"))
                self._apply_widget_value(region.get("interphase_thickness"), merge_state.get("interphase_thickness"))
                self._apply_widget_value(region.get("interphase_family"), merge_state.get("interphase_family"))
                self._apply_widget_value(region.get("interphase_structure"), merge_state.get("interphase_structure"))
                self._apply_widget_value(region.get("interphase_cell"), merge_state.get("interphase_cell"))
                self._apply_widget_value(region.get("interphase_density"), merge_state.get("interphase_density"))
                for key, value in merge_state.get("parameters", {}).items():
                    widget = region.get("param_widgets", {}).get(key)
                    if widget is not None:
                        self._apply_widget_value(widget, value)

            fusion_states = state.get("fusion_sequential_states", {})
            for mode in self.all_modes:
                if not (self._is_fusion_mode(mode) or mode == CORE_LAYERS_MODE):
                    continue
                mode_state = fusion_states.get(mode, {})
                regions_state = mode_state.get("regions", [])
                merge_state_list = mode_state.get("merge_regions", [])
                region_count = max(2, mode_state.get("region_count", len(regions_state) or 3))
                self.page_builder._rebuild_sequential_regions(mode, region_count)
                mode_attrs = self._sequential_mode_state(mode)
                count_input = getattr(self, mode_attrs["count_input_attr"], None)
                if count_input is not None:
                    count_input.setText(str(region_count))
                structure_widgets = getattr(self, mode_attrs["structure_widgets_attr"], [])
                merge_widgets = getattr(self, mode_attrs["merge_widgets_attr"], [])
                for index, region_state in enumerate(regions_state):
                    if index >= len(structure_widgets):
                        break
                    region = structure_widgets[index]
                    region["name"].setText(str(region_state.get("name", f"Structure {index + 1}")))
                    self._apply_widget_value(region["family"], region_state.get("family"))
                    self._apply_widget_value(region["tpms"], region_state.get("tpms"))
                    self._apply_widget_value(region["custom"], region_state.get("custom_enabled"))
                    region["eq"].setPlainText(str(region_state.get("custom_equation", "")))
                    region["density"].setText(str(region_state.get("density", "30")))
                    self._apply_structure_parameter_state(region, region_state)
                for index, merge_state in enumerate(merge_state_list):
                    if index >= len(merge_widgets):
                        break
                    region = merge_widgets[index]
                    self._apply_widget_value(region["method"], merge_state.get("method"))
                    self._apply_widget_value(region.get("tolerance"), merge_state.get("contact_tolerance"))
                    self._apply_widget_value(region.get("boundary_position"), merge_state.get("boundary_position"))
                    self._apply_widget_value(region.get("interphase_enabled"), merge_state.get("interphase_enabled"))
                    self._apply_widget_value(region.get("interphase_thickness"), merge_state.get("interphase_thickness"))
                    self._apply_widget_value(region.get("interphase_family"), merge_state.get("interphase_family"))
                    self._apply_widget_value(region.get("interphase_structure"), merge_state.get("interphase_structure"))
                    self._apply_widget_value(region.get("interphase_cell"), merge_state.get("interphase_cell"))
                    self._apply_widget_value(region.get("interphase_density"), merge_state.get("interphase_density"))
                    for key, value in merge_state.get("parameters", {}).items():
                        widget = region.get("param_widgets", {}).get(key)
                        if widget is not None:
                            self._apply_widget_value(widget, value)

            main_tab_id = state.get("main_tab_id", "lattice")
            sub_tab_id = state.get("sub_tab_id", self.sub_tabs_by_main.get(main_tab_id, ["Normal"])[0])
            if sub_tab_id == "Fusion Studio":
                sub_tab_id = "Sigmoid"
            if sub_tab_id == "Fusion":
                sub_tab_id = "Sigmoid"
            if main_tab_id not in self.sub_tabs_by_main:
                main_tab_id = "tpms"
            if sub_tab_id not in self.sub_tabs_by_main.get(main_tab_id, []):
                sub_tab_id = self.sub_tabs_by_main[main_tab_id][0]
            self.switch_main_tab(main_tab_id)
            self.switch_sub_tab(sub_tab_id)

            appearance = state.get("appearance", {})
            if appearance:
                self.current_color = appearance.get("color", self.current_color)
                self.current_tone = int(appearance.get("tone", self.current_tone))
                self.current_lighting = int(appearance.get("lighting", self.current_lighting))
                self.matte_enabled = bool(appearance.get("matte_enabled", self.matte_enabled))
                self.matte_strength = int(appearance.get("matte_strength", self.matte_strength))
                self.designer_render_enabled = bool(appearance.get("designer_render_enabled", self.designer_render_enabled))
                self.color_preview.setStyleSheet(
                    f"background: {self.current_color}; border: 1px solid #9D9171; border-radius: 6px;"
                )
                self.tone_slider.setValue(self.current_tone)
                self.lighting_slider.setValue(self.current_lighting)
                if hasattr(self, "matte_button"):
                    self.matte_button.setChecked(self.matte_enabled)
                if hasattr(self, "matte_slider"):
                    self.matte_slider.setValue(self.matte_strength)
                self._refresh_matte_controls()
                self._refresh_designer_render_controls()
                self.gradient_enabled = bool(appearance.get("gradient_enabled", self.gradient_enabled))
                self.field_view_enabled = bool(appearance.get("field_view_enabled", self.field_view_enabled))
                if self.gradient_enabled and self.field_view_enabled:
                    self.field_view_enabled = False
                self.section_enabled = bool(appearance.get("section_enabled", self.section_enabled))
                self.section_axis = str(appearance.get("section_axis", self.section_axis))
                position = int(appearance.get("section_position", self.section_position))
                if version < 5:
                    position *= 10
                self.section_position = int(max(SECTION_POSITION_MIN, min(SECTION_POSITION_MAX, position)))
                self.section_cap_enabled = bool(appearance.get("section_cap_enabled", self.section_cap_enabled))
                self.section_cap_color = str(appearance.get("section_cap_color", self.section_cap_color))
                self.roughness_slider.setValue(int(appearance.get("roughness", self.roughness_slider.value())))
                self.metallic_slider.setValue(int(appearance.get("metallic", self.metallic_slider.value())))
                self.light_az_slider.setValue(int(appearance.get("light_az", self.light_az_slider.value())))
                self.light_el_slider.setValue(int(appearance.get("light_el", self.light_el_slider.value())))
                custom_camera_views = appearance.get("custom_camera_views")
                if isinstance(custom_camera_views, dict):
                    restored_views = {}
                    for name, data in custom_camera_views.items():
                        if not isinstance(data, dict):
                            continue
                        normal = data.get("normal")
                        up = data.get("up")
                        if isinstance(normal, list) and isinstance(up, list) and len(normal) == 3 and len(up) == 3:
                            restored_views[str(name)] = (
                                np.asarray(normal, dtype=float),
                                np.asarray(up, dtype=float),
                            )
                    self.custom_camera_views = restored_views
                self._refresh_section_controls()

            for mode in self.all_modes:
                if f"{mode}_bound" in self.inputs:
                    self.update_radius_state(mode)
            self.apply_language()
            return warnings

        def save_project(self) -> None:
            default_name = "Advanced_Lattice_Designer_project.ald.json"
            start_dir = str(Path(self.current_project_path).parent) if self.current_project_path else default_name
            filename = get_save_file_name(
                self,
                self.tr("project_save_title"),
                start_dir,
                self.tr("project_filter"),
            )
            if not filename:
                return
            if not filename.lower().endswith(".ald.json"):
                filename += ".ald.json"
            try:
                project_path = Path(filename)
                project_path.write_text(
                    json.dumps(self.collect_project_state(), indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                self.current_project_path = str(project_path)
                self.status.setText(self.tr("project_saved").format(path=str(project_path)))
            except Exception as exc:
                if self.current_language == "TR":
                    self._report_error(
                        "Proje kaydedilemedi: {reason}",
                        "Kaydetme Hatasi",
                        "Proje dosyasi kaydedilemedi.",
                        exc,
                    )
                else:
                    self._report_error(
                        "Project save failed: {reason}",
                        "Save Error",
                        "Project file could not be saved.",
                        exc,
                    )

        def open_project(self) -> None:
            start_dir = str(Path(self.current_project_path).parent) if self.current_project_path else ""
            filename = get_open_file_name(
                self,
                self.tr("project_open_title"),
                start_dir,
                self.tr("project_filter"),
            )
            if not filename:
                return
            try:
                project_path = Path(filename)
                state = json.loads(project_path.read_text(encoding="utf-8"))
                warnings = self.apply_project_state(state)
                self.current_project_path = str(project_path)
                status = self.tr("project_loaded").format(path=str(project_path))
                if warnings:
                    status = f"{status} | {' | '.join(warnings)}"
                self.status.setText(status)
            except Exception as exc:
                if self.current_language == "TR":
                    self._report_error(
                        "Proje yuklenemedi: {reason}",
                        "Acma Hatasi",
                        "Proje dosyasi acilamadi.",
                        exc,
                    )
                else:
                    self._report_error(
                        "Project load failed: {reason}",
                        "Open Error",
                        "Project file could not be opened.",
                        exc,
                    )

        def closeEvent(self, event) -> None:
            self._save_left_panel_state()
            super().closeEvent(event)
