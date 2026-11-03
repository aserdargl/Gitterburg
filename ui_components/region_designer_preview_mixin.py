from __future__ import annotations

import logging

from pathlib import Path
from copy import deepcopy

from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QMenu,
)
from services.mesh_spacing import normalized_mesh_spacing
from ui_components.export_notification import show_export_notification
from ui_components.mesh_export_dialog import select_mesh_export_path
from ui_components.message_dialogs import show_error_box

from services.mesh_exporter import export_mesh
from services.responsiveness_constants import (
    REGION_DESIGNER_EXPORT_STATUS,
    REGION_DESIGNER_EXPORT_TASK_ID,
)
from services.region_project_domain import CAD_BOUNDARY_PADDING_MM
from constants import (
    C_BG_SOFT,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    C_BTN_RED,
    SECTION_PREVIEW_RENDER_DEBOUNCE_MS,
)
from ui_components.button_styles import (
    axis_button_style,
    menu_popup_style,
)


logger = logging.getLogger(__name__)


REGION_COLORS = [
    "#E53935",
    "#1E88E5",
    "#43A047",
    "#FDD835",
    "#8E24AA",
    "#FB8C00",
    "#00ACC1",
    "#3949AB",
]
REGION_ROW_TINTS = [
    "#FBF0D8",
    "#F0F4DC",
    "#F8E7DC",
    "#E6F0EC",
    "#F2E7DC",
    "#EEE8F4",
    "#F8EBCB",
    "#E8F0E0",
]
ALD_COMBO_WIDTH = 108
ALD_COMBO_HEIGHT = 28
REGION_TABLE_ROW_HEIGHT = 24
TABLE_FAMILY_WIDTH = 70
TABLE_STRUCTURE_WIDTH = 90
TABLE_CELL_WIDTH = 40
TABLE_DENSITY_WIDTH = 55
TABLE_MESH_WIDTH = 42
MERGE_METHOD_WIDTH = ALD_COMBO_WIDTH
MERGE_INPUT_WIDTH = 55
MERGE_CHOICE_WIDTH = 80
MERGE_PARAMS_PER_ROW = 5
REGION_OUTER_MARGIN = 10
REGION_PANEL_MARGIN = 10
REGION_INNER_GAP = 5
REGION_BTN_BLUE = C_BTN_BLUE
REGION_BTN_GREEN = C_BTN_GREEN
REGION_BTN_RED = C_BTN_RED
REGION_BTN_YELLOW = C_BTN_BEIGE
REGION_BTN_ORANGE = C_BTN_BEIGE
ALD_TEXT_PRIMARY = "#18212F"
ALD_TEXT_SECONDARY = "#5F6B7C"
ALD_TEXT_HEADING = "#0F172A"
ALD_FIELD_BG = "#FFFFFF"
ALD_FIELD_BORDER = "#B8C3D1"
ALD_FIELD_HOVER = "#909EB1"
ALD_FIELD_FOCUS = "#7F8B9D"
ALD_FIELD_DISABLED_BG = "#ECF1F7"
ALD_FIELD_DISABLED_TEXT = "#8B98A9"
ALD_POPUP_SELECTED = "#DEE4D6"
ALD_POPUP_HOVER = "#F1F4EE"


class _LightPopupComboBox(QComboBox):
    def showPopup(self) -> None:
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        menu.setMinimumWidth(max(self.width(), self.view().minimumWidth() if self.view() is not None else 0))
        menu.setStyleSheet(menu_popup_style(
            bg=ALD_FIELD_BG,
            text=ALD_TEXT_PRIMARY,
            border="#D5DFEA",
            selected=ALD_POPUP_SELECTED,
            selected_text=ALD_TEXT_HEADING,
            hover=ALD_POPUP_HOVER,
            item_height=25,
        ))
        palette = menu.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(ALD_FIELD_BG))
        palette.setColor(QPalette.ColorRole.Base, QColor(ALD_FIELD_BG))
        palette.setColor(QPalette.ColorRole.Text, QColor(ALD_TEXT_PRIMARY))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(ALD_TEXT_PRIMARY))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(ALD_POPUP_SELECTED))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ALD_TEXT_HEADING))
        menu.setPalette(palette)

        for index in range(self.count()):
            action = menu.addAction(self.itemText(index))
            action.setData(index)
            action.setCheckable(True)
            action.setChecked(index == self.currentIndex())
            model_index = self.model().index(index, 0)
            action.setEnabled(bool(self.model().flags(model_index) & Qt.ItemFlag.ItemIsEnabled))

        chosen = menu.exec(self.mapToGlobal(QPoint(0, self.height())))
        if chosen is not None and chosen.data() is not None:
            self.setCurrentIndex(int(chosen.data()))

    def _force_light_popup(self) -> None:
        view = self.view()
        if view is None:
            return
        popup = view.window()
        dialog_class = globals().get("RegionDesignerDialog")
        popup_style = dialog_class._combo_popup_style() if dialog_class is not None else ""
        for widget in (popup, view, view.viewport()):
            try:
                widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                widget.setAutoFillBackground(True)
                widget.setStyleSheet(
                    popup_style
                    + f" QWidget {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; }}"
                    + f" QListView {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; }}"
                )
                palette = widget.palette()
                palette.setColor(QPalette.ColorRole.Window, QColor(ALD_FIELD_BG))
                palette.setColor(QPalette.ColorRole.Base, QColor(ALD_FIELD_BG))
                palette.setColor(QPalette.ColorRole.Text, QColor(ALD_TEXT_PRIMARY))
                palette.setColor(QPalette.ColorRole.WindowText, QColor(ALD_TEXT_PRIMARY))
                palette.setColor(QPalette.ColorRole.Highlight, QColor(ALD_POPUP_SELECTED))
                palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ALD_TEXT_HEADING))
                widget.setPalette(palette)
            except Exception:
                logger.warning('Failed to style region preview popup', exc_info=True)


FAMILY_LABELS = {
    "solid": "Solid",
    "tpms": "TPMS",
    "lattice": "LATTICE",
    "porous": "POROUS",
}

class RegionDesignerPreviewMixin:
        def _sync_project_from_table(self) -> None:
            if hasattr(self, "contact_tolerance_input"):
                self.project.contact_tolerance = float(self.contact_tolerance_input.value())
            if self.global_mesh_enabled:
                self._apply_global_mesh_state()
            shared_mesh = self._global_mesh_value_mm() if self.global_mesh_enabled and hasattr(self, "mesh_value_input") else None
            if getattr(self, "region_controls", None):
                for row, recipe in enumerate(self.project.regions):
                    if row >= len(self.region_controls):
                        continue
                    control = self.region_controls[row]
                    recipe.name = control["name"].text().strip() or recipe.name
                    recipe.family = control["family"].currentData() or control["family"].currentText().lower()
                    recipe.structure = control["structure"].currentData() or control["structure"].currentText()
                    if recipe.family == "solid":
                        recipe.structure = "Solid"
                    recipe.cell = float(control["cell"].value())
                    recipe.density = float(control["density"].value())
                    recipe.mesh = normalized_mesh_spacing(shared_mesh if shared_mesh is not None else control["mesh"].value())
                    parameters = {}
                    for key, widget in control.get("params", {}).items():
                        if isinstance(widget, QComboBox):
                            parameters[key] = widget.currentData()
                        elif isinstance(widget, QDoubleSpinBox):
                            value = widget.value()
                            parameters[key] = int(round(value)) if widget.decimals() == 0 else float(value)
                    recipe.parameters = parameters
            else:
                shared_mesh = normalized_mesh_spacing(self._float_item(0, 5, 0.05)) if self.global_mesh_enabled and self.project.regions else None
                for row, recipe in enumerate(self.project.regions):
                    recipe.name = self._item_text(row, 0, recipe.name)
                    recipe.family = self._combo_text(row, 1, recipe.family)
                    recipe.structure = self._combo_text(row, 2, recipe.structure)
                    if str(recipe.family).lower() == "solid":
                        recipe.structure = "Solid"
                    recipe.cell = self._float_item(row, 3, recipe.cell)
                    recipe.density = self._float_item(row, 4, recipe.density)
                    recipe.mesh = shared_mesh if shared_mesh is not None else normalized_mesh_spacing(self._float_item(row, 5, recipe.mesh))

            for index, transition in enumerate(self.project.transitions):
                control = self.merge_controls[index] if index < len(self.merge_controls) else {}
                method_widget = control.get("method")
                if method_widget is not None:
                    transition.method = method_widget.currentData() or method_widget.currentText()
                parameters = {}
                for key, widget in control.get("params", {}).items():
                    if isinstance(widget, QComboBox):
                        parameters[key] = widget.currentText()
                    elif isinstance(widget, QDoubleSpinBox):
                        parameters[key] = widget.value()
                transition.parameters = parameters
                if "blend_width" in parameters:
                    transition.width = float(parameters["blend_width"])
                if "center_shift" in parameters:
                    transition.center_shift = float(parameters["center_shift"])
                if "profile_power" in parameters:
                    transition.profile_power = float(parameters["profile_power"])
                if "smoothness" in parameters:
                    transition.strength = float(parameters["smoothness"])
                elif "blend_strength" in parameters:
                    transition.strength = float(parameters["blend_strength"])
                region_control = self.region_controls[index] if index < len(getattr(self, "region_controls", [])) else {}
                tolerance_widget = region_control.get("tolerance") if isinstance(region_control, dict) else None
                transition.contact_tolerance = (
                    float(tolerance_widget.value())
                    if hasattr(tolerance_widget, "value")
                    else float(getattr(transition, "contact_tolerance", CAD_BOUNDARY_PADDING_MM))
                )
            for index, recipe in enumerate(self.project.regions):
                recipe.contact_tolerance = (
                    float(self.project.transitions[index].contact_tolerance)
                    if index < len(self.project.transitions)
                    else 0.0
                )
            self._update_merge_titles()

        def _global_mesh_value_mm(self) -> float:
            unit = self._global_mesh_unit() if hasattr(self, "_global_mesh_unit") else "mm"
            return normalized_mesh_spacing(self.mesh_value_input.value(), unit)

        def _item_text(self, row: int, col: int, fallback: str) -> str:
            item = self.table.item(row, col)
            return item.text().strip() if item and item.text().strip() else fallback

        def _combo_text(self, row: int, col: int, fallback: str) -> str:
            combo = self.table.cellWidget(row, col)
            if isinstance(combo, QComboBox):
                return combo.currentData() or combo.currentText()
            return fallback

        def _float_item(self, row: int, col: int, fallback: float) -> float:
            item = self.table.item(row, col)
            return self._safe_float(item.text() if item else "", fallback)

        @staticmethod
        def _safe_float(text: str, fallback: float) -> float:
            try:
                return float(str(text).replace(",", "."))
            except Exception:
                return float(fallback)

        def generate(self, preview: bool) -> None:
            try:
                self.preview_btn.setEnabled(False)
                self.final_btn.setEnabled(False)
                self.preview_hint.setText("Generating...")
                self._sync_project_from_table()
                from services.region_project_generation import generate_region_project

                model = generate_region_project(self.project, preview=preview)
                self.current_model = model
                self._render_model(model)
                self.send_btn.setEnabled(True)
                status = (
                    f"Region Designer {'preview' if preview else 'final'} | "
                    f"{len(model.vertices)} vertices | {len(model.faces)} faces"
                )
                self.preview_hint.setText(status)
                self._set_host_status(status)
            except Exception as exc:
                self.preview_hint.setText("Preview failed")
                show_error_box(
                    self,
                    "Region Designer",
                    "Preview could not be updated.",
                    informative_text=str(exc),
                    source_error=exc,
                )
            finally:
                self.preview_btn.setEnabled(True)
                self.final_btn.setEnabled(True)

        def _ensure_preview_viewport(self) -> None:
            if self.preview_vtk_widget is not None:
                return
            import vedo
            import vtk
            from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

            self.preview_hint.hide()
            self.preview_vtk_widget = QVTKRenderWindowInteractor(self.preview_frame)
            self.preview_layout.addWidget(self.preview_vtk_widget, 1)
            self.preview_plotter = vedo.Plotter(qt_widget=self.preview_vtk_widget, bg="white", interactive=False)
            try:
                interactor = self.preview_vtk_widget.GetRenderWindow().GetInteractor()
                interactor.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
                interactor.Initialize()
            except Exception:
                logger.warning('Failed to initialize preview interactor', exc_info=True)

        def _sync_region_view_buttons(self, view_name: str) -> None:
            self.current_preview_view = view_name
            for name, button in self.region_view_buttons.items():
                button.blockSignals(True)
                button.setChecked(name == view_name)
                button.blockSignals(False)
                button.setStyleSheet(
                    axis_button_style(
                        name == view_name,
                        font_px=11,
                        radius=6,
                        font_weight=700,
                        inactive_bg="#FFFFFF",
                        inactive_text="#243044",
                        inactive_border="#B8C3D1",
                        active_bg="#244F84",
                        active_text="#FFFFFF",
                        active_border="#244F84",
                    )
                )

        def _sync_preview_section_controls(self) -> None:
            if hasattr(self, "section_cut_btn"):
                self.section_cut_btn.blockSignals(True)
                self.section_cut_btn.setChecked(self.preview_section_enabled)
                self.section_cut_btn.blockSignals(False)
                self.section_cut_btn.setStyleSheet(
                    axis_button_style(
                        self.preview_section_enabled,
                        font_px=12,
                        radius=6,
                        font_weight=700,
                        inactive_bg=C_BG_SOFT,
                        inactive_text=ALD_TEXT_PRIMARY,
                        inactive_border="#C7D0DD",
                        active_bg=REGION_BTN_BLUE,
                        active_text="white",
                        active_border=REGION_BTN_BLUE,
                    )
                )
            if hasattr(self, "section_position_slider"):
                self.section_position_slider.blockSignals(True)
                self.section_position_slider.setValue(int(self.preview_section_position))
                self.section_position_slider.setEnabled(self.preview_section_enabled)
                self.section_position_slider.blockSignals(False)
            for axis, button in getattr(self, "preview_section_axis_buttons", {}).items():
                button.blockSignals(True)
                button.setChecked(axis == self.preview_section_axis)
                button.setEnabled(self.preview_section_enabled)
                button.blockSignals(False)
                button.setStyleSheet(
                    axis_button_style(
                        axis == self.preview_section_axis and self.preview_section_enabled,
                        font_px=12,
                        radius=6,
                        font_weight=700,
                        inactive_bg=C_BG_SOFT,
                        inactive_text=ALD_TEXT_PRIMARY,
                        inactive_border="#C7D0DD",
                        active_bg=REGION_BTN_GREEN,
                        active_text="white",
                        active_border=REGION_BTN_GREEN,
                    )
                )

        def _toggle_preview_section(self, checked: bool) -> None:
            self.preview_section_enabled = bool(checked)
            self._sync_preview_section_controls()
            if self.current_model is not None:
                self._render_model(self.current_model)

        def _set_preview_section_axis(self, axis: str) -> None:
            if axis not in {"X", "Y", "Z"}:
                return
            self.preview_section_axis = axis
            self._sync_preview_section_controls()
            if self.preview_section_enabled and self.current_model is not None:
                self._schedule_preview_section_render()

        def _set_preview_section_position(self, value: int) -> None:
            self.preview_section_position = int(value)
            if self.preview_section_enabled and self.current_model is not None:
                self._schedule_preview_section_render()

        def _schedule_preview_section_render(self) -> None:
            if self.current_model is None:
                return
            timer = getattr(self, "_preview_section_rerender_timer", None)
            if timer is None:
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(self._run_preview_section_render)
                self._preview_section_rerender_timer = timer
            timer.stop()
            timer.start(SECTION_PREVIEW_RENDER_DEBOUNCE_MS)

        def _run_preview_section_render(self) -> None:
            if self.current_model is None:
                return
            self._render_model(self.current_model)

        def _preview_camera_bounds(self):
            bounds_list = []
            for mesh in self.preview_meshes or ([self.preview_mesh] if self.preview_mesh is not None else []):
                bounds = None
                try:
                    actor = getattr(mesh, "actor", None)
                    if actor is not None:
                        bounds = actor.GetBounds()
                except Exception:
                    bounds = None
                if bounds is None:
                    try:
                        raw_bounds = mesh.bounds() if callable(getattr(mesh, "bounds", None)) else getattr(mesh, "bounds", None)
                        if raw_bounds is not None:
                            bounds = raw_bounds
                    except Exception:
                        bounds = None
                if bounds is not None and len(bounds) == 6:
                    bounds_list.append(tuple(float(value) for value in bounds))
            if not bounds_list:
                return None
            return (
                min(bounds[0] for bounds in bounds_list),
                max(bounds[1] for bounds in bounds_list),
                min(bounds[2] for bounds in bounds_list),
                max(bounds[3] for bounds in bounds_list),
                min(bounds[4] for bounds in bounds_list),
                max(bounds[5] for bounds in bounds_list),
            )

        @staticmethod
        def _make_numbered_axes(vedo, mesh):
            return vedo.Axes(
                mesh,
                xtitle="X",
                ytitle="Y",
                ztitle="Z",
                c="#20242A",
                number_of_divisions=5,
                digits=3,
                text_scale=1.35,
                axes_linewidth=2,
                grid_linewidth=1,
                xygrid=True,
                yzgrid=True,
                zxgrid=True,
                xygrid2=False,
                yzgrid2=False,
                zxgrid2=False,
                xyplane_color="#F7F7F7",
                yzplane_color="#FAFAFA",
                zxplane_color="#FAFAFA",
                xygrid_color="#C8CCD2",
                yzgrid_color="#D5D8DE",
                zxgrid_color="#D5D8DE",
                xyalpha=0.10,
                yzalpha=0.06,
                zxalpha=0.06,
                show_ticks=True,
                xminor_ticks=1,
                yminor_ticks=1,
                zminor_ticks=1,
                xtick_length=0.018,
                ytick_length=0.018,
                ztick_length=0.018,
                xlabel_size=0.022,
                ylabel_size=0.022,
                zlabel_size=0.022,
                xtitle_size=0.032,
                ytitle_size=0.032,
                ztitle_size=0.032,
                xlabel_color="#20242A",
                ylabel_color="#20242A",
                zlabel_color="#20242A",
                xtitle_color="#111827",
                ytitle_color="#111827",
                ztitle_color="#111827",
                xline_color="#BD2D2D",
                yline_color="#2D7A3E",
                zline_color="#285A9B",
                z_use_bounds=True,
                use_global=False,
            )

        def set_preview_camera_view(self, view_name: str) -> None:
            if self.preview_plotter is None:
                self._sync_region_view_buttons(view_name)
                return
            bounds = self._preview_camera_bounds()
            if bounds is None:
                self._sync_region_view_buttons(view_name)
                return
            xmin, xmax, ymin, ymax, zmin, zmax = bounds
            center = (
                (xmin + xmax) * 0.5,
                (ymin + ymax) * 0.5,
                (zmin + zmax) * 0.5,
            )
            span_x = max(xmax - xmin, 1.0)
            span_y = max(ymax - ymin, 1.0)
            span_z = max(zmax - zmin, 1.0)
            distance = max(span_x, span_y, span_z) * 2.8
            view_name = view_name if view_name in {"Front", "Side", "Top", "Iso"} else "Iso"
            self._sync_region_view_buttons(view_name)
            if view_name == "Front":
                position = (center[0], center[1] + distance, center[2])
                view_up = (0.0, 0.0, 1.0)
            elif view_name == "Side":
                position = (center[0] + distance, center[1], center[2])
                view_up = (0.0, 0.0, 1.0)
            elif view_name == "Top":
                position = (center[0], center[1], center[2] + distance)
                view_up = (0.0, -1.0, 0.0)
            else:
                position = (center[0] + distance, center[1] + distance, center[2] + distance)
                view_up = (0.0, 0.0, 1.0)
            try:
                camera = self.preview_plotter.renderer.GetActiveCamera()
                camera.SetFocalPoint(*center)
                camera.SetPosition(*position)
                camera.SetViewUp(*view_up)
                camera.ParallelProjectionOff()
                camera.SetWindowCenter(0.0, 0.0)
                self.preview_plotter.renderer.ResetCamera(*bounds)
                camera.Zoom(0.88)
                self.preview_plotter.renderer.ResetCameraClippingRange(*bounds)
                self.preview_plotter.render()
            except Exception:
                try:
                    self.preview_plotter.renderer.ResetCameraClippingRange()
                    self.preview_plotter.render()
                except Exception:
                    logger.warning('Failed to render preview after camera fallback', exc_info=True)

        def _render_model(self, model) -> None:
            self._ensure_preview_viewport()
            import numpy as np
            import vedo

            vertices = model.vertices
            faces = model.faces
            self.preview_plotter.clear()
            self.preview_mesh = None
            self.preview_meshes = []
            meshes = self._region_preview_meshes(vedo, np.asarray(vertices), np.asarray(faces), getattr(model, "overlay_info", None))
            self.preview_meshes = meshes
            for mesh in meshes:
                self.preview_plotter.add(mesh)
            try:
                self.preview_axes_actor = self._make_numbered_axes(vedo, meshes[0]) if meshes else None
                if self.preview_axes_actor is not None:
                    self.preview_plotter.add(self.preview_axes_actor)
            except Exception:
                self.preview_axes_actor = None
            try:
                self.preview_plotter.show(resetcam=False)
            except Exception:
                self.preview_plotter.render()
            self.set_preview_camera_view(self.current_preview_view)

        def _render_imported_preview(self, preview) -> None:
            """Render imported R1, R2 surfaces with their assigned colors."""
            self.current_model = preview
            self._render_model(preview)

        def _region_preview_meshes(self, vedo, vertices, faces, overlay_info) -> list:
            if faces.size == 0:
                return []
            meshes = []
            if isinstance(overlay_info, dict) and overlay_info.get("mode") == "regions":
                for index, region in enumerate(overlay_info.get("regions", [])):
                    start = int(region.get("start", 0))
                    end = int(region.get("end", 0))
                    region_vertices, region_faces = self._section_preview_geometry(vertices, faces[start:end])
                    if len(region_faces):
                        meshes.append(self._make_preview_mesh(vedo, region_vertices, region_faces, self._region_color(index)))
            elif isinstance(overlay_info, dict) and overlay_info.get("mode") == "region_merge":
                axis_index = {"X": 0, "Y": 1, "Z": 2}.get(str(overlay_info.get("axis", "X")).upper(), 0)
                boundaries = [float(value) for value in overlay_info.get("boundaries", [])]
                centers = vertices[faces].mean(axis=1)[:, axis_index]
                low = float("-inf")
                for index, high in enumerate([*boundaries, float("inf")]):
                    mask = (centers >= low) & (centers <= high if index == len(boundaries) else centers < high)
                    region_vertices, region_faces = self._section_preview_geometry(vertices, faces[mask])
                    if len(region_faces):
                        meshes.append(self._make_preview_mesh(vedo, region_vertices, region_faces, self._region_color(index)))
                    low = high
            if not meshes:
                display_vertices, display_faces = self._section_preview_geometry(vertices, faces)
                if len(display_faces):
                    meshes.append(self._make_preview_mesh(vedo, display_vertices, display_faces, self._region_color(0)))
            self.preview_mesh = meshes[0] if meshes else None
            return meshes

        def _section_preview_geometry(self, vertices, faces):
            if not self.preview_section_enabled or faces.size == 0:
                return vertices, faces
            try:
                import numpy as np
                import pyvista as pv

                axis_index = {"X": 0, "Y": 1, "Z": 2}.get(self.preview_section_axis, 2)
                mins = np.min(vertices, axis=0)
                maxs = np.max(vertices, axis=0)
                center = (mins + maxs) * 0.5
                half_span = max(float(maxs[axis_index] - mins[axis_index]) * 0.5, 1e-6)
                origin = center.astype(float)
                origin[axis_index] = float(center[axis_index] + half_span * (self.preview_section_position / 100.0))
                normal = [0.0, 0.0, 0.0]
                normal[axis_index] = 1.0
                pv_faces = np.column_stack([np.full(len(faces), 3, dtype=np.int32), faces.astype(np.int32)]).ravel()
                sliced = pv.PolyData(np.asarray(vertices, dtype=np.float32), pv_faces).slice(
                    normal=normal,
                    origin=tuple(float(value) for value in origin),
                    generate_triangles=True,
                ).triangulate()
                if sliced.n_cells == 0 or sliced.n_points == 0:
                    return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
                sliced = sliced.clean()
                if sliced.n_cells == 0 or sliced.n_points == 0:
                    return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
                sliced_faces = np.asarray(sliced.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
                return np.asarray(sliced.points, dtype=np.float32), sliced_faces
            except Exception:
                return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)

        @staticmethod
        def _make_preview_mesh(vedo, vertices, faces, color: str):
            mesh = vedo.Mesh([vertices, faces], c=color, alpha=1.0)
            try:
                prop = mesh.actor.GetProperty()
                prop.SetInterpolationToPBR()
                prop.SetRoughness(0.58)
                prop.SetMetallic(0.03)
            except Exception:
                logger.debug('Preview PBR material is unavailable', exc_info=True)
            return mesh

        def send_to_ald(self) -> None:
            if self.current_model is None or self.app_window is None:
                return
            self.app_window.current_model = self.current_model
            self.app_window._render_current_model("Region Designer", preview=True)
            brand_name = self.app_window.brand.display_name
            self._set_host_status(
                f"Region Designer model sent to {brand_name} viewport.",
            )

        def export_stl(self) -> None:
            self._sync_project_from_table()
            output = self.project.output or "ald_region_lattice.stl"
            mesh_format, path = select_mesh_export_path(self, output)
            if not mesh_format or not path:
                return
            if self.app_window is None or not hasattr(self.app_window, "_start_background_task"):
                show_error_box(self, "Region Designer", "Background task service is unavailable.")
                return
            project = deepcopy(self.project)
            self._start_region_export(project, path, mesh_format)

        def _start_region_export(self, project, path: str, mesh_format: str) -> None:
            """Dispatch Region Designer generation and export."""
            self.app_window._start_background_task(
                REGION_DESIGNER_EXPORT_TASK_ID,
                REGION_DESIGNER_EXPORT_STATUS,
                lambda: _generate_and_export_region_project(project, path, mesh_format),
                self._handle_region_exported,
                self._handle_region_export_failed,
            )

        def _handle_region_exported(self, path: str) -> None:
            """Publish a completed Region Designer export."""
            self.project.output = str(Path(path))
            self._set_host_status(f"Region mesh exported: {path}")
            if hasattr(self.app_window, "_show_export_notification"):
                self.app_window._show_export_notification(path)
            else:
                show_export_notification(self, path)

        def _handle_region_export_failed(self, reason: str) -> None:
            """Report a failed Region Designer background export."""
            show_error_box(self, "Region Designer", reason)

        def _set_host_status(self, text: str) -> None:
            status = getattr(self.app_window, "status", None)
            if status is not None:
                status.setText(text)

        def closeEvent(self, event) -> None:
            try:
                if self.preview_plotter is not None:
                    self.preview_plotter.close()
            except Exception:
                logger.debug('Preview plotter cleanup failed', exc_info=True)
            super().closeEvent(event)


def _generate_and_export_region_project(project, path: str, mesh_format: str) -> str:
    """Generate and write a Region Designer project in a worker."""
    from services.region_project_generation import generate_region_project

    model = generate_region_project(project, preview=False)
    export_mesh(path, model.vertices, model.faces, mesh_format)
    return path
