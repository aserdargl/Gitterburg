from __future__ import annotations

import logging
from copy import deepcopy

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QGraphicsPathItem,
    QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget, QDialog, QDialogButtonBox,
)

from constants import (
    C_BTN_GREEN, C_BTN_RED, C_BTN_BLUE, ACTION_BUTTON_HEIGHT, WINDOW_GEOMETRY_KEY_REGION_MERGE_DIALOG,
)
from services.region_project_domain import RegionProject, CAD_BOUNDARY_PADDING_MM, TransitionRecipe
from services.structure_family_visibility import VISIBLE_REGION_FAMILIES
from services.cad_region_mapping import normalized_preserved_shell_thickness
from services.merge_methods import (
    merge_method_options,
)
from services.file_dialog_history import get_open_file_names
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.window_size_state import bind_window_size_state
from ui_components.region_live_preview_constants import (
    REGION_LOCAL_GENERATE_KEY,
    REGION_LOCAL_LIVE_KEY,
)
from ui_components.custom_widgets import _NoScrollSlider, _EditableLabel
from ui_components.region_designer_dialog import (
    REGION_COLORS,
    REGION_INNER_GAP,
    TABLE_FAMILY_WIDTH,
    TABLE_STRUCTURE_WIDTH,
    RegionDesignerDialog,
    _LightPopupComboBox,
)

from ui_components.region_studio_widgets import RegionContactNode, RegionMergeLabel
from ui_components.region_feature_controls import RegionFeatureControls

from ui_components.region_studio_merge_card_mixin import RegionStudioMergeCardMixin
from ui_components.region_attachment_mixin import RegionAttachmentMixin


logger = logging.getLogger(__name__)

class RegionStudioContactsMixin(RegionAttachmentMixin, RegionStudioMergeCardMixin):
        def _region_studio_button(self, text: str, color: str, width: int) -> QPushButton:
            button = QPushButton(text)
            button.setFixedSize(width, 30)
            button.setStyleSheet(
                f"QPushButton {{ background: {color}; color: white; font-weight: 700; "
                "border-radius: 7px; padding: 0px; }}"
                "QPushButton:pressed { padding: 0px; }"
            )
            return button

        def _region_contact_state_button(self, text: str) -> QPushButton:
            button = QPushButton(text)
            button.setCheckable(True)
            button.setEnabled(False)
            button.setFixedSize(90, 25)
            self._region_contact_style_state_button(button)
            return button

        def _region_studio_import(self) -> None:
            paths = get_open_file_names(
                self.app,
                "Import Region Geometry",
                "",
                IMPORT_GEOMETRY_FILTER,
            )
            if not paths:
                return
            from services.region_project_mesh import create_project_from_stl_paths

            paths = tuple(paths)
            regions = deepcopy(self.app.region_studio_project.regions)

            def prepare():
                from services.import_preview_mesh import load_region_import_preview
                added = create_project_from_stl_paths(paths, start_index=len(regions) + 1)
                return added, load_region_import_preview(regions + added.regions)

            def commit(result):
                added, preview = result
                self.app.region_studio_project.regions.extend(added.regions)
                self._region_studio_refresh_table()
                self._region_contacts_refresh()
                self._commit_region_import_preview(preview)
                self.app.region_studio_status.setText(f"Imported {len(added.regions)} region(s) from {len(paths)} file(s).")
                self.app.status.setText(self.app.region_studio_status.text())

            self.app.submit_background("region-import", prepare, commit, status="Importing regions...")

        def _show_region_import_preview(self) -> None:
            """Prepare imported geometry without traversing the live viewport."""
            from services.import_preview_mesh import load_region_import_preview
            recipes = deepcopy(self.app.region_studio_project.regions)
            self.app.submit_background(
                "region-import", lambda: load_region_import_preview(recipes), self._commit_region_import_preview,
                status="Preparing region preview...",
            )

        def _commit_region_import_preview(self, preview) -> None:
            self.app._show_imported_mesh(preview.mesh, reset_camera=True, overlay_info=preview.overlay_info)

        def _region_studio_clear(self) -> None:
            self.app.cancel_background_key("region-import")
            self.app.stop_active_operations()
            self.app.region_live_preview_scheduler.cancel_all()
            self.app.region_studio_project = RegionProject()
            self._region_studio_refresh_table()
            self._region_contacts_refresh()
            if getattr(self.app, "current_mode", "") == "Region Studio":
                self.app._clear_current_model_state()
            self.app.region_studio_status.setText("No geometry imported.")
            self.app.status.setText("No geometry imported.")

        def _region_studio_refresh_table(self) -> None:
            self._region_studio_sanitize_transitions()
            layout = getattr(self.app, "region_studio_stack_layout", None)
            if layout is None:
                return
            self._region_studio_clear_layout(layout)
            self.app.region_studio_controls = []
            for index, recipe in enumerate(self.app.region_studio_project.regions):
                layout.addWidget(self._region_studio_region_card(index, recipe))
            if not self.app.region_studio_project.regions:
                empty = QLabel("Import geometry to create CAD regions.")
                empty.setProperty("role", "subtle")
                layout.addWidget(empty)
            layout.addStretch(1)

        def _region_studio_clear_layout(self, layout) -> None:
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
                elif item.layout():
                    self._region_studio_clear_layout(item.layout())

        def _region_studio_region_card(self, index: int, recipe) -> QFrame:
            card = QFrame()
            card.setObjectName("RegionCard")
            color = getattr(recipe, "color", None) or REGION_COLORS[index % len(REGION_COLORS)]
            recipe.color = color
            self._region_studio_apply_region_card_color({"card": card}, color)
            layout = QVBoxLayout(card)
            layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
            layout.setSpacing(2)

            family = _LightPopupComboBox()
            family_items = list(VISIBLE_REGION_FAMILIES)
            for key, label in family_items:
                family.addItem(label, key)
            RegionDesignerDialog._apply_ald_combo_style(family, TABLE_FAMILY_WIDTH)
            family.setCurrentIndex(max(0, family.findData(recipe.family)))
            structure = _LightPopupComboBox()
            RegionDesignerDialog._apply_ald_combo_style(structure, TABLE_STRUCTURE_WIDTH)

            title_row = QHBoxLayout()
            title_row.setContentsMargins(0, 0, 0, 0)
            title_row.setSpacing(5)
            color_chip = QPushButton("")
            color_chip.setFixedSize(20, 20)
            color_chip.setToolTip("Choose region color")
            color_chip.setStyleSheet(self._region_studio_color_chip_style(color))
            name = _EditableLabel(recipe.name)
            name.setFixedHeight(22)
            name.setFixedWidth(60)
            title_row.addWidget(color_chip)
            title_row.addWidget(name)
            add_btn = self._region_studio_button("Add", C_BTN_GREEN, 55)
            add_btn.setToolTip("Add a generated region on one global-axis side.")
            add_btn.clicked.connect(lambda _checked=False, i=index: self._region_studio_open_attachment(i))
            transparent_btn = QPushButton("Transp")
            invisible_btn = QPushButton("Hide")
            for button in (transparent_btn, invisible_btn):
                button.setCheckable(True)
                button.setFixedSize(55, 20)
                button.setToolTip("Toggle transparent / invisible state for this region.")
            title_row.addStretch(1)
            title_row.addWidget(add_btn)
            diagnostics = self._region_studio_diagnostics(recipe)
            split_btn = None
            if diagnostics.get("can_split"):
                split_btn = self._region_studio_button("Split", C_BTN_BLUE, 55)
                split_btn.clicked.connect(lambda _checked=False, i=index: self._region_studio_split_region(i))
                title_row.addWidget(split_btn)
            layout.addLayout(title_row)

            invisibility_row = QHBoxLayout()
            invisibility_row.setContentsMargins(25, 0, 0, 0)
            invisibility_row.setSpacing(5)
            invisibility_label = QLabel("Invisibility")
            invisibility_label.setProperty("role", "subtle")
            invisibility_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            invisibility_slider.setRange(0, 100)
            invisibility_slider.setFixedHeight(20)
            invisibility_value = QLabel("0%")
            invisibility_value.setFixedWidth(35)
            invisibility_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            invisibility_row.addWidget(invisibility_label)
            invisibility_row.addWidget(invisibility_slider, 1)
            invisibility_row.addWidget(invisibility_value)
            layout.addLayout(invisibility_row)

            diag_label = QLabel(diagnostics["label"])
            diag_label.setProperty("role", "subtle")
            diag_label.setToolTip(diagnostics["tooltip"])
            diag_label.setWordWrap(True)
            layout.addWidget(diag_label)

            selector_row = QHBoxLayout()
            selector_row.setContentsMargins(0, 0, 0, 0)
            selector_row.setSpacing(2)
            selector_row.addWidget(family)
            selector_row.addWidget(structure)
            selector_row.addSpacing(5)
            selector_row.addWidget(transparent_btn)
            selector_row.addWidget(invisible_btn)
            selector_row.addStretch(1)
            layout.addLayout(selector_row)

            basic_row = QHBoxLayout()
            basic_row.setContentsMargins(0, 0, 0, 0)
            basic_row.setSpacing(2)
            cell = self._region_studio_labeled_spin("Cell", 0.01, 500.0, recipe.cell, 2, 55, "Unit cell size for this region.")
            density = self._region_studio_density_thickness_control(recipe)
            mesh = self._region_studio_labeled_spin("Mesh", 0.001, 10.0, recipe.mesh, 3, 68, "Target mesh spacing in millimeters for this region.")
            wall = self._region_studio_labeled_spin(
                "Wall",
                0.0,
                500.0,
                normalized_preserved_shell_thickness(getattr(recipe, "preserve_shell_thickness", 0.0)),
                2,
                55,
                "Preserve a solid outer CAD wall while filling the inside with the selected structure. 0 disables it.",
            )
            for widget in (cell["box"], density["box"], mesh["box"], wall["box"]):
                basic_row.addWidget(widget, 0, Qt.AlignmentFlag.AlignTop)
            basic_row.addStretch(1)
            layout.addLayout(basic_row)

            feature = RegionFeatureControls(recipe)
            layout.addWidget(feature)

            params_widget = QWidget()
            params_layout = QVBoxLayout(params_widget)
            params_layout.setContentsMargins(0, 0, 0, 0)
            params_layout.setSpacing(2)
            layout.addWidget(params_widget)

            local_action_row = QHBoxLayout()
            local_action_row.setContentsMargins(0, 2, 0, 0)
            local_action_row.setSpacing(5)
            local_live_btn = QPushButton("Live")
            local_live_btn.setCheckable(True)
            local_live_btn.setFixedSize(50, 25)
            local_live_btn.setToolTip("Regenerate only this region after local parameter changes.")
            local_generate_btn = QPushButton("Generate")
            local_generate_btn.setFixedWidth(75)
            local_generate_btn.setFixedHeight(ACTION_BUTTON_HEIGHT)
            local_generate_btn.setToolTip("Regenerate only this region and replace it in the current CAD model.")
            local_generate_btn.setStyleSheet(self._region_studio_local_action_button_style(C_BTN_GREEN))
            local_action_row.addStretch(1)
            local_action_row.addWidget(local_live_btn)
            local_action_row.addWidget(local_generate_btn)
            layout.addLayout(local_action_row)

            control = {
                "name": name,
                "family": family,
                "structure": structure,
                "cell": cell["input"],
                "density": density["density"]["input"],
                "field_thickness": density["thickness"]["input"],
                "density_source": density["source"],
                "mesh": mesh["input"],
                "preserve_shell_thickness": wall["input"],
                "card": card,
                "color": color,
                "color_chip": color_chip,
                "transparent": transparent_btn,
                "hidden": invisible_btn,
                "invisibility": invisibility_slider,
                "invisibility_value": invisibility_value,
                "params_layout": params_layout,
                "params": {},
                "feature": feature,
                REGION_LOCAL_LIVE_KEY: local_live_btn,
                REGION_LOCAL_GENERATE_KEY: local_generate_btn,
            }
            name.editingFinished.connect(self._region_studio_update_merge_titles)
            color_chip.clicked.connect(lambda _checked=False, c=control: self._region_studio_show_color_menu(c))
            family.currentIndexChanged.connect(lambda _idx, c=control: self._region_studio_family_changed(c))
            structure.currentIndexChanged.connect(lambda _idx, c=control: self._region_studio_structure_changed(c))
            transparent_btn.clicked.connect(lambda _checked=False, c=control: self._region_studio_toggle_region_visibility(c, "transparent"))
            invisible_btn.clicked.connect(lambda _checked=False, c=control: self._region_studio_toggle_region_visibility(c, "hidden"))
            invisibility_slider.valueChanged.connect(lambda value, c=control: self._region_studio_invisibility_changed(c, value))
            local_live_btn.toggled.connect(lambda checked, c=control: self._region_studio_local_live_toggled(c, checked))
            local_generate_btn.clicked.connect(lambda _checked=False, c=control: self._region_studio_generate_single_region(c, preview=False))
            cell["input"].valueChanged.connect(lambda _value, c=control: self._region_studio_recompute_density_thickness(c))
            density["density"]["input"].valueChanged.connect(
                lambda _value, c=control: self._region_studio_recompute_density_thickness(c, "density")
            )
            density["thickness"]["input"].valueChanged.connect(
                lambda _value, c=control: self._region_studio_recompute_density_thickness(c, "thickness")
            )
            self._region_studio_update_region_live_button(local_live_btn, False)
            self._region_studio_set_structure_items(control, recipe.structure)
            self._region_studio_rebuild_region_parameters(control, getattr(recipe, "parameters", {}))
            transparent_btn.setChecked(bool(getattr(recipe, "transparent", False)))
            invisible_btn.setChecked(bool(getattr(recipe, "hidden", False)))
            invisibility_slider.setValue(self._region_studio_recipe_invisibility(recipe))
            self._region_studio_update_visibility_buttons(control)
            self._region_studio_register_live_controls(
                [
                    name,
                    family,
                    structure,
                    cell["input"],
                    density["density"]["input"],
                    density["thickness"]["input"],
                    mesh["input"],
                    wall["input"],
                    transparent_btn,
                    invisible_btn,
                    invisibility_slider,
                    *feature.input_widgets(),
                ]
            )
            self._region_studio_register_region_live_controls(control)
            self.app.region_studio_controls.append(control)
            return card

        def _region_studio_diagnostics(self, recipe) -> dict:
            from services.region_geometry_loader import region_geometry_cache_key

            cache_key = region_geometry_cache_key(recipe)
            cache = getattr(self.app, "_region_studio_diagnostics_cache", None)
            if cache is None:
                cache = {}
                self.app._region_studio_diagnostics_cache = cache
            cached = cache.get(cache_key)
            if cached is not None:
                return dict(cached)
            try:
                from services.region_project_mesh import mesh_region_recipe_diagnostics

                data = mesh_region_recipe_diagnostics(recipe)
            except Exception as exc:
                return {
                    "label": "Diag: unreadable mesh",
                    "tooltip": str(exc),
                    "can_split": False,
                }
            status = "Closed" if data["closed"] else "Check"
            label = (
                f"Diag: {status} | parts {data['split_components']} | "
                f"faces {data['faces']} | open {data['open_edges']} | non-manifold {data['nonmanifold_edges']}"
            )
            tooltip = (
                f"Connected components: {data['connected_components']}\n"
                f"Non-manifold-safe split components: {data['split_components']}\n"
                f"Points: {data['points']}\n"
                f"Faces: {data['faces']}\n"
                f"Open edges: {data['open_edges']}\n"
                f"Non-manifold edges: {data['nonmanifold_edges']}"
            )
            result = {
                "label": label,
                "tooltip": tooltip,
                "can_split": data["split_components"] > 1,
            }
            cache[cache_key] = dict(result)
            return result

        def _region_studio_split_region(self, index: int) -> None:
            self._region_studio_sync_project()
            project = self.app.region_studio_project
            if index < 0 or index >= len(project.regions):
                return
            original = project.regions[index]
            next_index = len(project.regions) + 1
            from services.region_project_mesh import split_region_recipe

            parts = split_region_recipe(original, start_index=next_index)
            if len(parts) <= 1:
                self.app.status.setText(f"{original.name} cannot be split further.")
                return
            old_name = original.name
            project.regions[index:index + 1] = parts
            project.transitions = [
                transition
                for transition in project.transitions
                if transition.left != old_name and transition.right != old_name
            ]
            positions = getattr(self.app, "region_contact_node_positions", {})
            positions.pop(old_name, None)
            self._region_studio_refresh_table()
            self._region_contacts_refresh()
            self.app.status.setText(f"{old_name} split into {len(parts)} region(s).")

        def _region_studio_sanitize_transitions(self) -> None:
            project = self.app.region_studio_project
            names = {region.name for region in project.regions}
            cleaned = []
            seen = set()
            for transition in getattr(project, "transitions", []):
                if transition.left not in names or transition.right not in names or transition.left == transition.right:
                    continue
                key = tuple(sorted((transition.left, transition.right)))
                if key in seen:
                    continue
                seen.add(key)
                cleaned.append(transition)
            project.transitions = cleaned

        def _region_contacts_refresh(self) -> None:
            self._region_studio_sanitize_transitions()
            scene = getattr(self.app, "region_contacts_scene", None)
            if scene is None:
                return
            scene.clear()
            self.app.region_studio_merge_controls = []
            self.app.region_contact_nodes = []
            self.app.region_contact_edges = []

            project = self.app.region_studio_project
            if len(project.regions) < 2:
                message = ("At least two regions are required for a contact." if project.regions
                           else "Import geometry in Region Studio first.")
                text = scene.addText(message)
                text.setTextWidth(260)
                text.setPos(18, 18)
                scene.setSceneRect(0, 0, text.textWidth() + 2 * text.x(), 430)
                return
            hint = scene.addText("Drag one region onto another to create a contact. Click M labels to edit merge settings.")
            hint.setDefaultTextColor(QColor("#6D6048"))
            hint.setPos(14, 10)
            self._region_contact_graph_build_nodes()
            self._region_contact_graph_build_edges()

        def _region_contact_graph_build_nodes(self) -> None:
            scene = self.app.region_contacts_scene
            project = self.app.region_studio_project
            positions = getattr(self.app, "region_contact_node_positions", {})
            width = 430
            top = 70
            gap_x = 85
            gap_y = 75
            for index, recipe in enumerate(project.regions):
                color = getattr(recipe, "color", None) or REGION_COLORS[index % len(REGION_COLORS)]
                node = RegionContactNode(
                    self,
                    index,
                    recipe.name,
                    color,
                    bool(getattr(recipe, "transparent", False)),
                    bool(getattr(recipe, "hidden", False)),
                    self._region_studio_recipe_invisibility(recipe),
                )
                saved = positions.get(recipe.name)
                if saved is not None:
                    pos = QPointF(float(saved[0]), float(saved[1]))
                else:
                    col = index % 3
                    row = index // 3
                    pos = QPointF(40 + col * gap_x, top + row * gap_y)
                    if index >= 6:
                        pos = QPointF(40 + (index % 4) * 75, top + row * 65)
                node.setPos(pos)
                scene.addItem(node)
                self.app.region_contact_nodes.append(node)
            scene.setSceneRect(0, 0, max(width, 120 + len(project.regions) * 40), max(430, top + ((len(project.regions) + 2) // 3) * gap_y + 80))

        def _region_contact_graph_build_edges(self) -> None:
            scene = self.app.region_contacts_scene
            nodes_by_name = {node.region_name: node for node in getattr(self.app, "region_contact_nodes", [])}
            for index, transition in enumerate(self.app.region_studio_project.transitions):
                left = nodes_by_name.get(transition.left)
                right = nodes_by_name.get(transition.right)
                if left is None or right is None:
                    continue
                path = QGraphicsPathItem()
                path.setPen(QPen(QColor("#24496F"), 2.0))
                path.setZValue(-1)
                label = RegionMergeLabel(self, index)
                scene.addItem(path)
                scene.addItem(label)
                self.app.region_contact_edges.append({
                    "path": path,
                    "label": label,
                    "left": left,
                    "right": right,
                    "key": self._region_contact_transition_key(transition),
                })
            self._region_contact_graph_update_edges()
            self._region_contact_selection_changed()

        @staticmethod
        def _region_contact_transition_key(transition: TransitionRecipe) -> tuple[str, str]:
            return tuple(sorted((str(transition.left), str(transition.right))))

        def _region_contact_label_moved(self, index: int, pos: QPointF) -> None:
            transitions = getattr(self.app.region_studio_project, "transitions", [])
            if not (0 <= index < len(transitions)):
                return
            positions = getattr(self.app, "region_contact_label_positions", {})
            positions[self._region_contact_transition_key(transitions[index])] = (float(pos.x()), float(pos.y()))
            self.app.region_contact_label_positions = positions

        def _region_contact_selected_recipe(self):
            scene = getattr(self.app, "region_contacts_scene", None)
            if scene is None:
                return None
            try:
                selected = [
                    item for item in scene.selectedItems()
                    if isinstance(item, RegionContactNode)
                ]
            except RuntimeError:
                return None
            if not selected:
                return None
            name = selected[0].region_name
            for recipe in self.app.region_studio_project.regions:
                if recipe.name == name:
                    return recipe
            return None

        def _region_contact_selection_changed(self) -> None:
            recipe = self._region_contact_selected_recipe()
            for attr, button_name in (
                ("transparent", "region_contact_transparent_btn"),
                ("hidden", "region_contact_hidden_btn"),
            ):
                button = getattr(self.app, button_name, None)
                if button is None:
                    continue
                try:
                    button.setEnabled(recipe is not None)
                    button.blockSignals(True)
                    button.setChecked(bool(getattr(recipe, attr, False)) if recipe is not None else False)
                    button.blockSignals(False)
                    self._region_contact_style_state_button(button)
                except RuntimeError:
                    return
            slider = getattr(self.app, "region_contact_invisibility_slider", None)
            value_label = getattr(self.app, "region_contact_invisibility_value", None)
            if slider is not None:
                try:
                    slider.setEnabled(recipe is not None)
                    slider.blockSignals(True)
                    value = self._region_studio_recipe_invisibility(recipe) if recipe is not None else 0
                    slider.setValue(value)
                    slider.blockSignals(False)
                    if value_label is not None:
                        value_label.setText(f"{value}%")
                except RuntimeError:
                    return

        def _region_contact_style_state_button(self, button: QPushButton) -> None:
            if button.isChecked():
                button.setStyleSheet(
                    f"QPushButton {{ background: {C_BTN_RED}; color: white; border: 1px solid {C_BTN_RED}; "
                    "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }}"
                    "QPushButton:pressed { padding: 0px; }"
                )
            else:
                button.setStyleSheet(
                    "QPushButton { background: #F7F4E8; color: #1E2E4A; border: 1px solid #B8C3D1; "
                    "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }"
                    "QPushButton:disabled { background: #F1F5F9; color: #94A3B8; border: 1px solid #E2E8F0; }"
                    "QPushButton:pressed { padding: 0px; }"
                )

        def _region_contact_toggle_selected(self, mode: str) -> None:
            recipe = self._region_contact_selected_recipe()
            if recipe is None:
                self._region_contact_selection_changed()
                return
            if mode == "hidden":
                recipe.hidden = not bool(getattr(recipe, "hidden", False))
                if recipe.hidden:
                    recipe.transparent = False
                    recipe.invisibility = 100
                else:
                    recipe.invisibility = 0
            elif mode == "transparent":
                recipe.transparent = not bool(getattr(recipe, "transparent", False))
                if recipe.transparent:
                    recipe.hidden = False
                    recipe.invisibility = max(1, min(99, int(getattr(recipe, "invisibility", 70) or 70)))
                else:
                    recipe.invisibility = 0
            self._region_contacts_refresh()
            self._region_studio_refresh_table()
            self._region_studio_refresh_current_region_render()
            self.app.schedule_live_preview("Contacts")

        def _region_contact_invisibility_changed(self, value: int) -> None:
            recipe = self._region_contact_selected_recipe()
            if recipe is None:
                self._region_contact_selection_changed()
                return
            self._region_studio_apply_invisibility_to_recipe(recipe, int(value))
            value_label = getattr(self.app, "region_contact_invisibility_value", None)
            if value_label is not None:
                value_label.setText(f"{int(value)}%")
            self._region_contact_selection_changed()
            self._region_contact_update_selected_node_opacity(recipe)
            self._region_studio_update_controls_for_recipe(recipe)
            self._region_studio_refresh_current_region_render()
            self.app.schedule_live_preview("Contacts")

        def _region_contact_update_selected_node_opacity(self, recipe) -> None:
            scene = getattr(self.app, "region_contacts_scene", None)
            if scene is None:
                return
            opacity = max(0.0, min(1.0, (100.0 - float(self._region_studio_recipe_invisibility(recipe))) / 100.0))
            for item in scene.selectedItems():
                if isinstance(item, RegionContactNode) and item.region_name == recipe.name:
                    item.setOpacity(opacity)

        def _region_studio_update_controls_for_recipe(self, recipe) -> None:
            controls = getattr(self.app, "region_studio_controls", [])
            regions = getattr(self.app.region_studio_project, "regions", [])
            for index, candidate in enumerate(regions):
                if candidate is not recipe or index >= len(controls):
                    continue
                control = controls[index]
                value = self._region_studio_recipe_invisibility(recipe)
                for key, state in (("transparent", bool(getattr(recipe, "transparent", False))), ("hidden", bool(getattr(recipe, "hidden", False)))):
                    button = control.get(key)
                    if button is not None:
                        button.blockSignals(True)
                        button.setChecked(state)
                        button.blockSignals(False)
                slider = control.get("invisibility")
                if slider is not None:
                    slider.blockSignals(True)
                    slider.setValue(value)
                    slider.blockSignals(False)
                self._region_studio_update_visibility_buttons(control)
                return

        def _region_contact_graph_update_edges(self) -> None:
            edges = getattr(self.app, "region_contact_edges", [])
            positions = getattr(self.app, "region_contact_node_positions", {})
            for node in getattr(self.app, "region_contact_nodes", []):
                positions[node.region_name] = (float(node.pos().x()), float(node.pos().y()))
            self.app.region_contact_node_positions = positions
            label_positions = getattr(self.app, "region_contact_label_positions", {})
            for edge in edges:
                left = edge["left"].sceneBoundingRect().center()
                right = edge["right"].sceneBoundingRect().center()
                label = edge["label"]
                default_pos = QPointF((left.x() + right.x()) * 0.5 - 18, (left.y() + right.y()) * 0.5 - 11)
                saved = label_positions.get(edge.get("key"))
                if saved is not None:
                    label_pos = QPointF(float(saved[0]), float(saved[1]))
                else:
                    label_pos = default_pos
                label._updating_position = True
                label.setPos(label_pos)
                label._updating_position = False
                label_center = label.sceneBoundingRect().center()
                path = QPainterPath(left)
                control_left = QPointF((left.x() + label_center.x()) * 0.5, label_center.y())
                control_right = QPointF((right.x() + label_center.x()) * 0.5, label_center.y())
                path.quadTo(control_left, label_center)
                path.quadTo(control_right, right)
                edge["path"].setPath(path)

        def _region_contact_node_released(self, node: RegionContactNode, start_pos: QPointF) -> None:
            self._region_contact_graph_update_edges()
            for other in getattr(self.app, "region_contact_nodes", []):
                if other is node:
                    continue
                if not node.sceneBoundingRect().intersects(other.sceneBoundingRect()):
                    continue
                positions = getattr(self.app, "region_contact_node_positions", {})
                positions[node.region_name] = (float(start_pos.x()), float(start_pos.y()))
                self.app.region_contact_node_positions = positions
                if not self._region_contact_add_pair(node.region_name, other.region_name):
                    node.setPos(start_pos)
                    self._region_contact_graph_update_edges()
                return

        def _region_contact_add_pair(self, left_name: str, right_name: str) -> bool:
            if left_name == right_name:
                return False
            project = self.app.region_studio_project
            existing = {tuple(sorted((transition.left, transition.right))) for transition in project.transitions}
            key = tuple(sorted((left_name, right_name)))
            if key in existing:
                return False
            project.transitions.append(
                TransitionRecipe(
                    left=left_name,
                    right=right_name,
                    contact_tolerance=float(getattr(project, "contact_tolerance", CAD_BOUNDARY_PADDING_MM)),
                )
            )
            self._region_contacts_refresh()
            self.app.schedule_live_preview("Contacts")
            return True

        def _region_studio_add_contact(self) -> None:
            self._region_studio_sync_region_cards_only()
            project = self.app.region_studio_project
            if len(project.regions) < 2:
                return
            existing = {tuple(sorted((transition.left, transition.right))) for transition in project.transitions}
            for left_index, left in enumerate(project.regions):
                for right in project.regions[left_index + 1:]:
                    key = tuple(sorted((left.name, right.name)))
                    if key not in existing:
                        project.transitions.append(
                            TransitionRecipe(
                                left=left.name,
                                right=right.name,
                                contact_tolerance=float(getattr(project, "contact_tolerance", CAD_BOUNDARY_PADDING_MM)),
                            )
                        )
                        self._region_contacts_refresh()
                        self.app.schedule_live_preview("Contacts" if self.app.current_mode == "Contacts" else "Region Studio")
                        return

        def _region_studio_open_merge_dialog(self, index: int) -> None:
            project = self.app.region_studio_project
            if index < 0 or index >= len(project.transitions):
                return
            transition = project.transitions[index]
            dialog = QDialog(self.app)
            dialog.setWindowTitle(f"M{index + 1} Merge Settings")
            dialog.setMinimumWidth(430)
            dialog.setModal(False)
            dialog.setWindowModality(Qt.WindowModality.NonModal)
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            bind_window_size_state(dialog, WINDOW_GEOMETRY_KEY_REGION_MERGE_DIALOG)
            dialogs = getattr(self.app, "_region_merge_dialogs", [])
            dialogs.append(dialog)
            self.app._region_merge_dialogs = dialogs
            dialog.destroyed.connect(lambda _obj=None, dlg=dialog: dialogs.remove(dlg) if dlg in dialogs else None)
            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(6)

            pair = QLabel(f"M{index + 1}: {transition.left} - {transition.right}")
            pair.setProperty("role", "heading")
            layout.addWidget(pair)

            top_row = QHBoxLayout()
            top_row.setContentsMargins(0, 0, 0, 0)
            top_row.setSpacing(4)
            method = _LightPopupComboBox()
            for display_name in merge_method_options():
                method.addItem(self._merge_method_short_label(display_name), display_name)
            RegionDesignerDialog._apply_ald_combo_style(method, 190)
            selected_index = method.findData(transition.method)
            method.setCurrentIndex(selected_index if selected_index >= 0 else 0)
            method_box = self._region_studio_labeled_combo(
                "Merge",
                "type",
                method,
                190,
                "Merge method for this contact pair.",
            )
            tolerance = self._region_studio_labeled_spin(
                "Tol.",
                0.0,
                1.0,
                getattr(transition, "contact_tolerance", CAD_BOUNDARY_PADDING_MM),
                2,
                55,
                "Penetration tolerance for this contact pair only.",
            )
            tolerance["input"].setSingleStep(0.01)
            penetrating = self._region_studio_penetration_combo(transition)
            penetrating_box = self._region_studio_labeled_combo(
                "Part",
                "penetrate",
                penetrating,
                90,
                "Which region should extend into the other one.",
            )
            top_row.addWidget(method_box["box"])
            top_row.addWidget(tolerance["box"])
            top_row.addWidget(penetrating_box["box"])
            top_row.addStretch(1)
            layout.addLayout(top_row)
            interphase_controls = self._region_studio_interphase_controls(transition)
            layout.addWidget(interphase_controls["row"])

            description = QLabel("")
            description.setWordWrap(True)
            description.setProperty("role", "subtle")
            layout.addWidget(description)

            params_widget = QWidget()
            params_layout = QVBoxLayout(params_widget)
            params_layout.setContentsMargins(0, 0, 0, 0)
            params_layout.setSpacing(2)
            layout.addWidget(params_widget)

            control = {
                "method": method,
                "params": {},
                "params_layout": params_layout,
                "description": description,
                "transition": transition,
                "tolerance": tolerance["input"],
                "penetrating": penetrating,
                "interphase_enabled": interphase_controls["enabled"],
                "interphase_thickness": interphase_controls["thickness"],
                "interphase_family": interphase_controls["family"],
                "interphase_structure": interphase_controls["structure"],
                "interphase_cell": interphase_controls["cell"],
                "interphase_density": interphase_controls["density"],
                "interphase_shape": interphase_controls["shape"],
                "interphase_size": interphase_controls["size"],
                "interphase_material_name": interphase_controls["material_name"],
                "interphase_elastic_modulus": interphase_controls["elastic_modulus"],
                "interphase_poisson_ratio": interphase_controls["poisson_ratio"],
            }
            method.currentIndexChanged.connect(lambda _idx, ctl=control: self._region_studio_rebuild_merge_parameters(ctl))
            self._region_studio_rebuild_merge_parameters(control)

            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            generate_btn = buttons.addButton("Generate", QDialogButtonBox.ButtonRole.ActionRole)
            generate_btn.setFixedWidth(80)
            generate_btn.setFixedHeight(ACTION_BUTTON_HEIGHT)
            generate_btn.setStyleSheet(
                f"QPushButton {{ background: {C_BTN_GREEN}; color: white; border: 1px solid #2F5E2B; "
                "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }}"
                "QPushButton:hover { border: 1px solid #1F3E1D; }"
                "QPushButton:pressed { padding: 0px; }"
            )
            remove_btn = buttons.addButton("Remove", QDialogButtonBox.ButtonRole.DestructiveRole)
            layout.addWidget(buttons)

            def generate_merge_change() -> None:
                if self._region_studio_process_running():
                    self.app.status.setText("Region generation already running.")
                    return
                self._region_studio_apply_merge_control_to_transition(control, transition)
                self._region_contacts_refresh()
                generate_btn.setEnabled(False)
                self._region_studio_generate_async(preview=False)

                def reenable_generate_button() -> None:
                    try:
                        generate_btn.setEnabled(True)
                    except RuntimeError:
                        logger.debug('Generate button was deleted before delayed re-enable', exc_info=True)

                QTimer.singleShot(1200, reenable_generate_button)

            def accept_merge_settings() -> None:
                self._region_studio_apply_merge_control_to_transition(control, transition)
                self._region_contacts_refresh()
                self.app.schedule_live_preview("Contacts" if self.app.current_mode == "Contacts" else "Region Studio")
                dialog.accept()

            generate_btn.clicked.connect(generate_merge_change)
            remove_btn.clicked.connect(lambda: (self._region_studio_remove_contact(index), dialog.reject()))
            buttons.accepted.connect(accept_merge_settings)
            buttons.rejected.connect(dialog.reject)
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
