from __future__ import annotations


from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget,
)

from constants import (
    C_BTN_RED, C_BORDER,
)
from services.region_project import (
    TransitionRecipe,
    SOLIDWORKS_BOUNDARY_PADDING_MM,
)
from services.merge_methods import (
    merge_method_options,
)
from .region_designer_dialog import (
    C_BG_PANEL,
    MERGE_METHOD_WIDTH,
    REGION_INNER_GAP,
    RegionDesignerDialog,
    _LightPopupComboBox,
)


class RegionStudioMergeCardMixin:
            def _region_studio_merge_card(self, index: int, transition: TransitionRecipe) -> QFrame:
                card = QFrame()
                card.setObjectName("MergeCard")
                card.setStyleSheet(
                    f"QFrame#MergeCard {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 16px; }}"
                )
                layout = QVBoxLayout(card)
                layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
                layout.setSpacing(2)

                title_row = QHBoxLayout()
                title_row.setContentsMargins(0, 0, 0, 0)
                title_row.setSpacing(2)
                title = QLabel(f"C{index + 1}")
                title_row.addWidget(title)
                left_combo = _LightPopupComboBox()
                right_combo = _LightPopupComboBox()
                for combo, current in ((left_combo, transition.left), (right_combo, transition.right)):
                    for region in self.app.region_studio_project.regions:
                        combo.addItem(region.name, region.name)
                    found = combo.findData(current)
                    combo.setCurrentIndex(found if found >= 0 else 0)
                    RegionDesignerDialog._apply_ald_combo_style(combo, 60)
                    title_row.addWidget(combo)
                method = _LightPopupComboBox()
                for display_name in merge_method_options():
                    method.addItem(self._merge_method_short_label(display_name), display_name)
                RegionDesignerDialog._apply_ald_combo_style(method, MERGE_METHOD_WIDTH)
                selected_index = method.findData(transition.method)
                method.setCurrentIndex(selected_index if selected_index >= 0 else 0)
                method_box = self._region_studio_labeled_combo(
                    "Merge",
                    "type",
                    method,
                    MERGE_METHOD_WIDTH,
                    "Merge method for this contact pair.",
                )
                title_row.addWidget(method_box["box"])
                tolerance = self._region_studio_labeled_spin(
                    "Tol.",
                    0.0,
                    1.0,
                    getattr(transition, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM),
                    2,
                    55,
                    "Penetration tolerance for this contact pair only.",
                )
                tolerance["input"].setSingleStep(0.01)
                title_row.addWidget(tolerance["box"])
                penetrating = self._region_studio_penetration_combo(transition)
                penetrating_box = self._region_studio_labeled_combo(
                    "Part",
                    "penetrate",
                    penetrating,
                    90,
                    "Which region should extend into the other one.",
                )
                title_row.addWidget(penetrating_box["box"])
                remove_btn = self._region_studio_button("Remove", C_BTN_RED, 70)
                remove_btn.clicked.connect(lambda _checked=False, i=index: self._region_studio_remove_contact(i))
                title_row.addWidget(remove_btn)
                layout.addLayout(title_row)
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
                    "title": title,
                    "left": left_combo,
                    "right": right_combo,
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
                left_combo.currentIndexChanged.connect(lambda _idx: self._region_studio_update_merge_titles())
                right_combo.currentIndexChanged.connect(lambda _idx: self._region_studio_update_merge_titles())
                self._region_studio_register_live_controls(
                    [
                        left_combo,
                        right_combo,
                        method,
                        tolerance["input"],
                        penetrating,
                        interphase_controls["enabled"],
                        interphase_controls["thickness"],
                        interphase_controls["family"],
                        interphase_controls["structure"],
                        interphase_controls["cell"],
                        interphase_controls["density"],
                        interphase_controls["shape"],
                        interphase_controls["size"],
                        interphase_controls["material_name"],
                        interphase_controls["elastic_modulus"],
                        interphase_controls["poisson_ratio"],
                    ],
                    "Contacts" if self.app.current_mode == "Contacts" else "Region Studio",
                )
                self.app.region_studio_merge_controls.append(control)
                self._region_studio_rebuild_merge_parameters(control)
                return card

            def _region_studio_update_merge_titles(self) -> None:
                project = self.app.region_studio_project
                controls = getattr(self.app, "region_studio_controls", [])
                names = []
                for index, recipe in enumerate(project.regions):
                    name = recipe.name
                    if index < len(controls):
                        widget = controls[index].get("name")
                        if isinstance(widget, QLineEdit) and widget.text().strip():
                            name = widget.text().strip()
                            recipe.name = name
                    names.append(name)
                for index, transition in enumerate(project.transitions):
                    merge_controls = getattr(self.app, "region_studio_merge_controls", [])
                    if index < len(merge_controls):
                        left_combo = merge_controls[index].get("left")
                        right_combo = merge_controls[index].get("right")
                        if isinstance(left_combo, QComboBox):
                            transition.left = left_combo.currentData() or left_combo.currentText()
                        if isinstance(right_combo, QComboBox):
                            transition.right = right_combo.currentData() or right_combo.currentText()
                        title = merge_controls[index].get("title")
                        if isinstance(title, QLabel):
                            title.setText(f"C{index + 1}")

            def _region_studio_remove_contact(self, index: int) -> None:
                self._region_studio_sync_region_cards_only()
                if 0 <= index < len(self.app.region_studio_project.transitions):
                    del self.app.region_studio_project.transitions[index]
                self._region_contacts_refresh()
                self.app.schedule_live_preview("Contacts" if self.app.current_mode == "Contacts" else "Region Studio")
