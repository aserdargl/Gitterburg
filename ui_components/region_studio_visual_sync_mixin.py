from __future__ import annotations

import copy

from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QColorDialog, QComboBox, QLabel, QLineEdit, QMenu, QPushButton,
)

from constants import C_BORDER
from services.mesh_exporter import export_mesh
from services.region_project_domain import CAD_BOUNDARY_PADDING_MM, TransitionRecipe
from services.mesh_spacing import normalized_mesh_spacing
from services.model_service_constants import (
    DEFAULT_FIELD_THICKNESS_MM,
    DENSITY_CONTROL_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.cad_region_mapping import normalized_preserved_shell_thickness
from services.structure_item_catalog import structure_items_for_family
from .custom_widgets import _NoScrollSlider
from .button_styles import compact_toggle_button_style, menu_popup_style
from .mesh_export_dialog import select_mesh_export_path
from .region_designer_dialog import (
    C_BG_PANEL,
    REGION_COLORS,
)


def _export_region_project(project, path: str, mesh_format: str) -> str:
    """Generate and write a Region Studio mesh outside the UI thread."""
    from services.region_project_generation import generate_region_project

    model = generate_region_project(project, preview=False)
    export_mesh(path, model.vertices, model.faces, mesh_format)
    return path


class RegionStudioVisualSyncMixin:
            def _region_studio_opacity_button_style(self, active: bool) -> str:
                return compact_toggle_button_style(active)

            def _region_studio_toggle_opacity_slider(
                self,
                button: QPushButton,
                slider: _NoScrollSlider,
                value_label: QLabel,
                active: bool,
            ) -> None:
                slider.setVisible(bool(active))
                value_label.setVisible(bool(active))
                button.setStyleSheet(self._region_studio_opacity_button_style(bool(active)))

            def _region_studio_card_opacity_changed(self, value: int, value_label: QLabel | None = None) -> None:
                self.app.region_card_alpha = int(max(0, min(120, int(value))))
                if value_label is not None:
                    value_label.setText(str(int(self.app.region_card_alpha)))
                for control in getattr(self.app, "region_studio_controls", []):
                    self._region_studio_apply_region_card_color(control, str(control.get("color") or "#FFFFFF"))

            def _region_studio_card_background(self, color: str) -> str:
                qcolor = QColor(color if color else C_BG_PANEL)
                if not qcolor.isValid():
                    qcolor = QColor(C_BG_PANEL)
                alpha = int(max(0, min(120, int(getattr(self.app, "region_card_alpha", 62)))))
                return f"rgba({qcolor.red()}, {qcolor.green()}, {qcolor.blue()}, {alpha})"

            @staticmethod
            def _region_studio_card_border(color: str) -> str:
                qcolor = QColor(color if color else C_BORDER)
                if not qcolor.isValid():
                    qcolor = QColor(C_BORDER)
                return qcolor.darker(150).name()

            @staticmethod
            def _region_studio_color_chip_style(color: str) -> str:
                qcolor = QColor(color if color else "#FFFFFF")
                if not qcolor.isValid():
                    qcolor = QColor("#FFFFFF")
                return (
                    f"QPushButton {{ background: {qcolor.name()}; border: 2px solid #42546A; "
                    "border-radius: 4px; padding: 0px; }}"
                    "QPushButton:hover { border: 2px solid #111827; padding: 0px; }"
                    "QPushButton:pressed { padding: 0px; }"
                )

            @staticmethod
            def _region_studio_color_icon(color: str) -> QIcon:
                pixmap = QPixmap(16, 16)
                qcolor = QColor(color)
                pixmap.fill(qcolor if qcolor.isValid() else QColor("#FFFFFF"))
                return QIcon(pixmap)

            def _region_studio_apply_region_card_color(self, control: dict, color: str) -> None:
                qcolor = QColor(color if color else "#FFFFFF")
                if not qcolor.isValid():
                    qcolor = QColor("#FFFFFF")
                card = control.get("card")
                if card is not None:
                    card.setStyleSheet(
                        f"QFrame#RegionCard {{ background: {self._region_studio_card_background(qcolor.name())}; "
                        f"border: 1px solid {self._region_studio_card_border(qcolor.name())}; border-radius: 16px; }}"
                        "QFrame#RegionCard QLabel { color: #000000; }"
                        "QFrame#RegionCard QLineEdit { color: #000000; }"
                        "QFrame#RegionCard QDoubleSpinBox { color: #000000; }"
                    )
                chip = control.get("color_chip")
                if chip is not None:
                    chip.setStyleSheet(self._region_studio_color_chip_style(qcolor.name()))
                control["color"] = qcolor.name()

            def _region_studio_show_color_menu(self, control: dict) -> None:
                chip = control.get("color_chip")
                if chip is None:
                    return
                menu = QMenu(chip)
                menu.setStyleSheet(
                    menu_popup_style(
                        bg="#FFFFFF",
                        text="#18212F",
                        border="#D5DFEA",
                        selected="#DEE4D6",
                        selected_text="#0F172A",
                        hover="#E8F0FA",
                        item_height=20,
                    )
                )
                for color in REGION_COLORS:
                    action = menu.addAction(self._region_studio_color_icon(color), color)
                    action.setData(color)
                menu.addSeparator()
                custom_action = menu.addAction("Custom...")
                custom_action.setData("__custom__")
                chosen = menu.exec(chip.mapToGlobal(chip.rect().bottomLeft()))
                if chosen is None:
                    return
                value = chosen.data()
                if value == "__custom__":
                    selected = QColorDialog.getColor(QColor(control.get("color") or "#FFFFFF"), self.app, "Choose region color")
                    if not selected.isValid():
                        return
                    value = selected.name()
                if not value:
                    return
                self._region_studio_apply_region_card_color(control, str(value))
                self._region_studio_sync_region_cards_only()
                self._region_contacts_refresh()
                self._region_studio_refresh_current_region_render()
                self.app.schedule_live_preview("Region Studio")

            def _region_studio_toggle_region_visibility(self, control: dict, mode: str) -> None:
                if mode == "hidden" and control["hidden"].isChecked():
                    control["transparent"].setChecked(False)
                    control["invisibility"].setValue(100)
                elif mode == "hidden":
                    control["invisibility"].setValue(0)
                elif mode == "transparent" and control["transparent"].isChecked():
                    control["hidden"].setChecked(False)
                    current = int(control["invisibility"].value())
                    control["invisibility"].setValue(current if 0 < current < 100 else 70)
                elif mode == "transparent":
                    control["invisibility"].setValue(0)
                self._region_studio_update_visibility_buttons(control)
                self._region_studio_sync_region_cards_only()
                self._region_contacts_refresh()
                self._region_studio_refresh_current_region_render()

            def _region_studio_invisibility_changed(self, control: dict, value: int) -> None:
                value = int(max(0, min(100, value)))
                control["hidden"].blockSignals(True)
                control["transparent"].blockSignals(True)
                control["hidden"].setChecked(value >= 100)
                control["transparent"].setChecked(0 < value < 100)
                control["hidden"].blockSignals(False)
                control["transparent"].blockSignals(False)
                self._region_studio_update_visibility_buttons(control)
                self._region_studio_sync_region_cards_only()
                self._region_contacts_refresh()
                self._region_studio_refresh_current_region_render()

            @staticmethod
            def _region_studio_recipe_invisibility(recipe) -> int:
                if recipe is None:
                    return 0
                if hasattr(recipe, "invisibility"):
                    value = int(max(0, min(100, int(getattr(recipe, "invisibility", 0)))))
                    if value > 0:
                        return value
                if bool(getattr(recipe, "hidden", False)):
                    return 100
                if bool(getattr(recipe, "transparent", False)):
                    return 70
                return 0

            @staticmethod
            def _region_studio_apply_invisibility_to_recipe(recipe, value: int) -> None:
                value = int(max(0, min(100, value)))
                recipe.invisibility = value
                recipe.hidden = value >= 100
                recipe.transparent = 0 < value < 100

            def _region_studio_update_visibility_buttons(self, control: dict) -> None:
                value = int(control.get("invisibility").value()) if control.get("invisibility") is not None else 0
                value_label = control.get("invisibility_value")
                if value_label is not None:
                    value_label.setText(f"{value}%")
                for key, label in (("transparent", "Transp"), ("hidden", "Hide")):
                    button = control.get(key)
                    if button is None:
                        continue
                    button.setStyleSheet(compact_toggle_button_style(button.isChecked(), danger=True))
                    button.setText(label)

            def _region_studio_refresh_current_region_render(self) -> None:
                model = getattr(self.app, "current_model", None)
                overlay = getattr(model, "overlay_info", None)
                if not isinstance(overlay, dict) or overlay.get("mode") != "regions":
                    return
                recipes = {recipe.name: recipe for recipe in self.app.region_studio_project.regions}
                for region in overlay.get("regions", []):
                    recipe = recipes.get(region.get("name"))
                    if recipe is None:
                        continue
                    region["transparent"] = bool(getattr(recipe, "transparent", False))
                    region["hidden"] = bool(getattr(recipe, "hidden", False))
                    region["invisibility"] = self._region_studio_recipe_invisibility(recipe)
                if getattr(self.app, "current_mesh", None) is not None:
                    self.app.apply_render_settings(reset_camera=False)

            def _region_studio_structures(self, family: str) -> list[str]:
                return structure_items_for_family(family)

            def _region_studio_sync_region_cards_only(self) -> None:
                for index, recipe in enumerate(self.app.region_studio_project.regions):
                    if index >= len(self.app.region_studio_controls):
                        continue
                    control = self.app.region_studio_controls[index]
                    name_widget = control.get("name")
                    if isinstance(name_widget, QLineEdit) and name_widget.text().strip():
                        old_name = recipe.name
                        recipe.name = name_widget.text().strip()
                        if recipe.name != old_name:
                            for transition in self.app.region_studio_project.transitions:
                                if transition.left == old_name:
                                    transition.left = recipe.name
                                if transition.right == old_name:
                                    transition.right = recipe.name
                            positions = getattr(self.app, "region_contact_node_positions", {})
                            if old_name in positions:
                                positions[recipe.name] = positions.pop(old_name)
                            label_positions = getattr(self.app, "region_contact_label_positions", {})
                            for key in list(label_positions.keys()):
                                if old_name not in key:
                                    continue
                                updated_key = tuple(sorted((recipe.name if part == old_name else part) for part in key))
                                label_positions[updated_key] = label_positions.pop(key)
                    recipe.family = control["family"].currentData() or "solid"
                    recipe.structure = "Solid" if recipe.family == "solid" else control["structure"].currentText()
                    recipe.cell = float(control["cell"].value())
                    recipe.thickness_control_mode = self._region_studio_control_thickness_mode(control)
                    recipe.density = self._region_studio_control_density(control)
                    recipe.field_thickness = self._region_studio_control_field_thickness(control)
                    recipe.mesh = normalized_mesh_spacing(control["mesh"].value())
                    recipe.preserve_shell_thickness = self._region_studio_control_preserved_shell_thickness(control)
                    recipe.color = str(control.get("color") or getattr(recipe, "color", "") or REGION_COLORS[index % len(REGION_COLORS)])
                    recipe.transparent = bool(control.get("transparent").isChecked()) if control.get("transparent") is not None else bool(getattr(recipe, "transparent", False))
                    recipe.hidden = bool(control.get("hidden").isChecked()) if control.get("hidden") is not None else bool(getattr(recipe, "hidden", False))
                    recipe.invisibility = int(control.get("invisibility").value()) if control.get("invisibility") is not None else self._region_studio_recipe_invisibility(recipe)
                    recipe.parameters = self._region_studio_collect_region_parameters(control)

            @staticmethod
            def _region_studio_control_preserved_shell_thickness(control: dict) -> float:
                widget = control.get("preserve_shell_thickness")
                if hasattr(widget, "value"):
                    return normalized_preserved_shell_thickness(widget.value())
                return 0.0

            @staticmethod
            def _region_studio_control_thickness_mode(control: dict) -> str:
                widget = control.get("density_mode")
                mode = widget.property(THICKNESS_CONTROL_MODE_KEY) if widget is not None else DENSITY_CONTROL_MODE
                return THICKNESS_CONTROL_MODE if str(mode) == THICKNESS_CONTROL_MODE else DENSITY_CONTROL_MODE

            @staticmethod
            def _region_studio_control_density(control: dict) -> float:
                if RegionStudioVisualSyncMixin._region_studio_control_thickness_mode(control) == DENSITY_CONTROL_MODE:
                    return float(control["density"].value())
                return float(control.get("density_control", {}).get("density_value", 30.0))

            @staticmethod
            def _region_studio_control_field_thickness(control: dict) -> float:
                if RegionStudioVisualSyncMixin._region_studio_control_thickness_mode(control) == THICKNESS_CONTROL_MODE:
                    return float(control["density"].value())
                return float(control.get("density_control", {}).get(FIELD_THICKNESS_KEY, DEFAULT_FIELD_THICKNESS_MM))

            def _region_studio_apply_merge_control_to_transition(self, control: dict, transition: TransitionRecipe) -> None:
                left_widget = control.get("left")
                right_widget = control.get("right")
                if isinstance(left_widget, QComboBox):
                    transition.left = left_widget.currentData() or left_widget.currentText()
                if isinstance(right_widget, QComboBox):
                    transition.right = right_widget.currentData() or right_widget.currentText()
                method_widget = control.get("method")
                if method_widget is not None:
                    transition.method = method_widget.currentData() or method_widget.currentText()
                params = {}
                for key, widget in control.get("params", {}).items():
                    if isinstance(widget, QComboBox):
                        params[key] = widget.currentData() if widget.currentData() is not None else widget.currentText()
                    elif hasattr(widget, "value"):
                        params[key] = float(widget.value())
                penetrating_widget = control.get("penetrating")
                if isinstance(penetrating_widget, QComboBox):
                    params["penetrating_region"] = penetrating_widget.currentData() or penetrating_widget.currentText()
                transition.parameters = params
                if "blend_width" in params:
                    transition.width = float(params["blend_width"])
                if "blend_strength" in params:
                    transition.strength = float(params["blend_strength"])
                elif "smoothness" in params:
                    transition.strength = float(params["smoothness"])
                tolerance_widget = control.get("tolerance")
                transition.contact_tolerance = (
                    float(tolerance_widget.value())
                    if hasattr(tolerance_widget, "value")
                    else float(getattr(transition, "contact_tolerance", CAD_BOUNDARY_PADDING_MM))
                )
                interphase_enabled = control.get("interphase_enabled")
                if isinstance(interphase_enabled, QPushButton):
                    transition.interphase_enabled = bool(interphase_enabled.isChecked())
                interphase_thickness = control.get("interphase_thickness")
                if hasattr(interphase_thickness, "value"):
                    transition.interphase_thickness = float(interphase_thickness.value())
                interphase_family = control.get("interphase_family")
                if isinstance(interphase_family, QComboBox):
                    transition.interphase_family = str(interphase_family.currentData() or interphase_family.currentText()).lower()
                interphase_structure = control.get("interphase_structure")
                if isinstance(interphase_structure, QComboBox):
                    transition.interphase_structure = interphase_structure.currentData() or interphase_structure.currentText()
                interphase_cell = control.get("interphase_cell")
                if hasattr(interphase_cell, "value"):
                    transition.interphase_cell = float(interphase_cell.value())
                interphase_density = control.get("interphase_density")
                if hasattr(interphase_density, "value"):
                    transition.interphase_density = float(interphase_density.value())
                interphase_shape = control.get("interphase_shape")
                if isinstance(interphase_shape, QComboBox):
                    transition.interphase_shape = interphase_shape.currentData() or interphase_shape.currentText()
                interphase_size = control.get("interphase_size")
                if hasattr(interphase_size, "value"):
                    transition.interphase_size = float(interphase_size.value())
                material_name = control.get("interphase_material_name")
                if isinstance(material_name, QLineEdit):
                    transition.interphase_material_name = material_name.text().strip() or "Interphase"
                elastic_modulus = control.get("interphase_elastic_modulus")
                if hasattr(elastic_modulus, "value"):
                    transition.interphase_elastic_modulus = float(elastic_modulus.value())
                poisson_ratio = control.get("interphase_poisson_ratio")
                if hasattr(poisson_ratio, "value"):
                    transition.interphase_poisson_ratio = float(poisson_ratio.value())

            def _region_studio_sync_project(self) -> None:
                self._region_studio_sync_region_cards_only()
                self._region_studio_sanitize_transitions()
                self._region_studio_update_merge_titles()
                merge_controls = getattr(self.app, "region_studio_merge_controls", [])
                for index, transition in enumerate(self.app.region_studio_project.transitions):
                    if index >= len(merge_controls):
                        continue
                    self._region_studio_apply_merge_control_to_transition(merge_controls[index], transition)
                self._region_studio_sanitize_transitions()
                tolerances = [float(getattr(transition, "contact_tolerance", CAD_BOUNDARY_PADDING_MM)) for transition in self.app.region_studio_project.transitions]
                self.app.region_studio_project.contact_tolerance = max(tolerances) if tolerances else CAD_BOUNDARY_PADDING_MM
                for index, recipe in enumerate(self.app.region_studio_project.regions):
                    recipe.contact_tolerance = (
                        max(
                            [
                                float(transition.contact_tolerance)
                                for transition in self.app.region_studio_project.transitions
                                if transition.left == recipe.name or transition.right == recipe.name
                            ] or [0.0]
                        )
                    )

            def _region_studio_generate(self, preview: bool) -> None:
                self._region_studio_generate_async(preview=preview)

            def _region_studio_export(self) -> None:
                """Choose a surface format and export the committed region project."""
                self._region_studio_export_as(None)

            def _region_studio_export_as(self, mesh_format: str | None) -> None:
                if not self.app.region_studio_project.regions:
                    self.app.status.setText("Import geometry first.")
                    return
                self._region_studio_sync_project()
                mesh_format, path = select_mesh_export_path(self.app, "region_studio_output.stl", mesh_format=mesh_format)
                if not mesh_format or not path:
                    return
                self._start_region_studio_mesh_export(path, mesh_format)

            def _start_region_studio_mesh_export(self, path: str, mesh_format: str) -> None:
                project = copy.deepcopy(self.app.region_studio_project)
                self.app._start_background_task(
                    "region-studio-mesh-export",
                    "Exporting Region Studio mesh...",
                    lambda: _export_region_project(project, path, mesh_format),
                    self._handle_region_studio_exported,
                    self._handle_region_studio_export_failed,
                )

            def _handle_region_studio_exported(self, path: object) -> None:
                """Show completed Region Studio export feedback in the UI thread."""
                self.app.status.setText(f"Region mesh exported: {path}")
                if hasattr(self.app, "_show_export_notification"):
                    self.app._show_export_notification(str(path))

            def _handle_region_studio_export_failed(self, reason: str) -> None:
                """Show Region Studio export errors after worker cleanup."""
                self.app._report_error(
                    "Region mesh export failed: {reason}",
                    "Region Studio Export",
                    "Region mesh could not be exported.",
                    reason,
                )
