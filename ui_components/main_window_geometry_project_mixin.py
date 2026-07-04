import json
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QDoubleSpinBox, QInputDialog

from services.file_dialog_history import get_open_file_name, get_save_file_name
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.mesh_export_constants import (
    MESH_EXPORT_DEFAULT_FILENAME,
)
from services.mesh_exporter import export_mesh
from services.mesh_spacing import mesh_spacing_text, normalized_mesh_spacing
from services.model_service_constants import (
    CORE_LAYER_TOGGLE_SUFFIX,
    CORE_LAYERS_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)

from constants import (
    LEGACY_SECTION_CAP_DEFAULT_COLOR,
    SECTION_CAP_COLOR,
    SECTION_POSITION_MAX,
    SECTION_POSITION_MIN,
)
from localization import (
    UI_LABELS,
)
from mode_catalog import FUSION_METHOD_DEFAULTS
from ui_components.left_panel_state_mixin import LeftPanelStateMixin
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

APP_VERSION = "1.0"
try:
    from app_version import APP_VERSION
except ImportError:
    pass


def _section_cap_color_from_project(value, fallback: str) -> str:
    if value is None:
        return fallback
    color = str(value)
    if color.upper() == LEGACY_SECTION_CAP_DEFAULT_COLOR.upper():
        return SECTION_CAP_COLOR
    return color


class MainWindowGeometryProjectMixin(LeftPanelStateMixin):
        def _load_imported_geometry_from_path(self, path: str, brep_deflection: float | None = None) -> None:
            from services.import_geometry import load_imported_geometry

            self.imported_geometry = load_imported_geometry(path, brep_deflection)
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
            deflection = self._prompt_brep_deflection(filename)
            try:
                self._load_imported_geometry_from_path(filename, deflection)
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

        def open_region_designer(self, project_path: str | None = None) -> None:
            from ui_components.region_designer_dialog import RegionDesignerDialog

            dialog = RegionDesignerDialog(self, project_path=project_path)
            dialog.exec()

        def open_cad_sketch(self) -> None:
            """Open the 2D sketch-to-3D custom geometry dialog."""
            from ui_components.cad_sketch_dialog import CadSketchDialog

            dialog = CadSketchDialog(self)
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
            self.current_solid_mesh = None
            self.current_vedo_mesh = None
            if hasattr(self, "_set_solid_phase_button_state"):
                self._set_solid_phase_button_state(False)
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
            if main_tab_id == "fusion" and (sub_tab_id == "Fusion Studio" or sub_tab_id in FUSION_METHOD_DEFAULTS):
                sub_tab_id = "Fusion"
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
                self.designer_render_enabled = bool(appearance.get("designer_render_enabled", self.designer_render_enabled))
                self._sync_material_color_controls()
                self.tone_slider.setValue(self.current_tone)
                self.lighting_slider.setValue(self.current_lighting)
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
                self.section_cap_color = _section_cap_color_from_project(
                    appearance.get("section_cap_color"),
                    self.section_cap_color,
                )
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
