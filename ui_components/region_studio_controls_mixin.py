from __future__ import annotations


from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)

from constants import (
    C_BTN_GREEN, C_BTN_RED, C_BORDER,
)
from services.region_project_domain import DEFAULT_STRUCTURE_BY_FAMILY, TransitionRecipe
from services.structure_family_visibility import VISIBLE_REGION_FAMILIES
from services.merge_methods import (
    merge_method_by_display_name,
)
from services.merge_parameter_presentation import (
    compact_merge_parameter_label,
    merge_parameter_detail,
    merge_parameter_equation_symbol,
)
from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.structure_item_catalog import canonical_structure_item
from ui_components.structure_combo_tooltips import apply_structure_item_tooltips
from services.model_service_constants import (
    DEFAULT_FIELD_THICKNESS_MM,
    DENSITY_CONTROL_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from .region_designer_dialog import (
    MERGE_CHOICE_WIDTH,
    MERGE_INPUT_WIDTH,
    MERGE_PARAMS_PER_ROW,
    RegionDesignerDialog,
    _LightPopupComboBox,
)
from .button_styles import density_thickness_mode_button_style


from .region_studio_visual_sync_mixin import RegionStudioVisualSyncMixin

class RegionStudioControlsMixin(RegionStudioVisualSyncMixin):
        def _region_studio_rebuild_merge_parameters(self, control: dict) -> None:
            layout = control["params_layout"]
            self._region_studio_clear_layout(layout)
            control["params"] = {}

            transition = control["transition"]
            display_name = control["method"].currentData() or control["method"].currentText()
            method = merge_method_by_display_name(display_name)
            control["description"].setText(method.short_description)
            saved = dict(getattr(transition, "parameters", {}) or {})

            definitions = method.parameter_definitions()
            if not definitions:
                empty = QLabel("No numeric parameters for this merge method.")
                empty.setProperty("role", "subtle")
                layout.addWidget(empty)
                return

            row_layout = None
            for parameter_index, parameter in enumerate(definitions):
                if parameter_index % MERGE_PARAMS_PER_ROW == 0:
                    if parameter_index > 0:
                        separator = QFrame()
                        separator.setFrameShape(QFrame.Shape.HLine)
                        separator.setFixedHeight(1)
                        separator.setStyleSheet(f"background: {C_BORDER}; border: none;")
                        layout.addWidget(separator)
                    row_widget = QWidget()
                    row_layout = QHBoxLayout(row_widget)
                    row_layout.setContentsMargins(0, 0, 0, 0)
                    row_layout.setSpacing(2)
                    row_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
                    layout.addWidget(row_widget)

                param_box = QWidget()
                param_box.setFixedWidth(MERGE_CHOICE_WIDTH if parameter.kind == "choice" else MERGE_INPUT_WIDTH)
                param_layout = QVBoxLayout(param_box)
                param_layout.setContentsMargins(0, 0, 0, 0)
                param_layout.setSpacing(1)

                label = QLabel(self._region_studio_compact_param_label(parameter.key, parameter.label))
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setFixedHeight(16)
                param_layout.addWidget(label)
                label.setToolTip(self._region_studio_parameter_tooltip(parameter))

                range_label = QLabel(merge_parameter_equation_symbol(parameter))
                range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                range_label.setProperty("role", "subtle")
                range_label.setFixedHeight(12)
                range_label.setToolTip(self._region_studio_parameter_tooltip(parameter))
                value = saved.get(parameter.key, parameter.default)
                if parameter.kind == "choice":
                    widget = _LightPopupComboBox()
                    widget.addItems(list(parameter.options))
                    widget.setCurrentText(str(value))
                    RegionDesignerDialog._apply_ald_combo_style(widget, MERGE_CHOICE_WIDTH)
                else:
                    widget = QDoubleSpinBox()
                    widget.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
                    widget.setStyleSheet(RegionDesignerDialog._spin_style())
                    widget.setFixedWidth(MERGE_INPUT_WIDTH)
                    widget.setDecimals(0 if parameter.kind == "int" else min(max(int(parameter.decimals), 0), 2))
                    widget.setRange(
                        float(parameter.minimum if parameter.minimum is not None else -9999.0),
                        float(parameter.maximum if parameter.maximum is not None else 9999.0),
                    )
                    widget.setSingleStep(1.0 if parameter.kind == "int" else 0.01)
                    widget.setValue(float(value))
                    widget.setMinimumHeight(22)
                    widget.setMaximumHeight(22)
                widget.setToolTip(self._region_studio_parameter_tooltip(parameter))
                param_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
                param_layout.addWidget(range_label)
                if row_layout is not None:
                    row_layout.addWidget(param_box)
                control["params"][parameter.key] = widget
                self.app.register_live_preview_widget(widget, "Contacts" if self.app.current_mode == "Contacts" else "Region Studio")

        def _region_studio_penetration_combo(self, transition: TransitionRecipe) -> QComboBox:
            combo = _LightPopupComboBox()
            combo.addItem("Auto Small", "auto_small")
            combo.addItem("Left", "left")
            combo.addItem("Right", "right")
            combo.addItem("Both", "both")
            selected = str((getattr(transition, "parameters", {}) or {}).get("penetrating_region", "auto_small"))
            found = combo.findData(selected)
            combo.setCurrentIndex(found if found >= 0 else 0)
            RegionDesignerDialog._apply_ald_combo_style(combo, 90)
            combo.setFixedSize(90, 22)
            combo.setToolTip("Auto Small uses the smaller bounding-box region. Left/Right refer to the contact pair order.")
            return combo

        def _region_studio_interphase_controls(self, transition: TransitionRecipe) -> dict:
            container = QWidget()
            outer = QVBoxLayout(container)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(3)

            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(3)
            outer.addWidget(row)

            enabled = QPushButton("Interphase")
            enabled.setCheckable(True)
            enabled.setFixedSize(85, 25)
            enabled.setToolTip("Add a separate interphase material band between this contact pair.")
            enabled.setChecked(bool(getattr(transition, "interphase_enabled", False)))

            panel = QFrame()
            panel.setObjectName("CADInterphasePanel")
            panel.setStyleSheet(
                "QFrame#CADInterphasePanel { background: rgba(246, 200, 95, 0.24); "
                "border: 1px solid rgba(166, 119, 24, 0.34); border-radius: 5px; }"
                "QFrame#CADInterphasePanel QLabel { background: transparent; color: #2F2817; }"
            )
            grid = QGridLayout(panel)
            grid.setContentsMargins(5, 4, 5, 4)
            grid.setHorizontalSpacing(5)
            grid.setVerticalSpacing(2)
            outer.addWidget(panel)

            def small_label(text: str) -> QLabel:
                label = QLabel(text)
                label.setStyleSheet("font-size: 10px; font-weight: 700; border: none; background: transparent;")
                return label

            thickness = QDoubleSpinBox()
            thickness.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
            thickness.setRange(0.0, 5.0)
            thickness.setDecimals(2)
            thickness.setSingleStep(0.05)
            thickness.setValue(float(getattr(transition, "interphase_thickness", 0.25)))
            thickness.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thickness.setStyleSheet(RegionDesignerDialog._spin_style())
            thickness.setFixedSize(55, 22)
            thickness.setToolTip("Physical thickness of the generated interphase material.")
            unit_label = QLabel("mm")
            unit_label.setProperty("role", "subtle")
            thickness_box = QWidget()
            thickness_box_layout = QHBoxLayout(thickness_box)
            thickness_box_layout.setContentsMargins(0, 0, 0, 0)
            thickness_box_layout.setSpacing(2)
            thickness_box_layout.addWidget(thickness)
            thickness_box_layout.addWidget(unit_label)

            shape = _LightPopupComboBox()
            shape.addItem("Box", "box")
            shape.addItem("Square", "square")
            shape.addItem("Circular", "circular")
            selected_shape = str(getattr(transition, "interphase_shape", "box") or "box").lower()
            shape.setCurrentIndex(max(0, shape.findData(selected_shape)))
            RegionDesignerDialog._apply_ald_combo_style(shape, 90)
            shape.setFixedSize(90, 22)
            shape.setToolTip("Interphase cross-section shape. Box uses the contact overlap; Square/Circular can use a custom side or diameter.")

            size = QDoubleSpinBox()
            size.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
            size.setRange(0.0, 9999.0)
            size.setDecimals(2)
            size.setSingleStep(0.05)
            size.setValue(float(getattr(transition, "interphase_size", 0.0)))
            size.setAlignment(Qt.AlignmentFlag.AlignCenter)
            size.setStyleSheet(RegionDesignerDialog._spin_style())
            size.setFixedSize(55, 22)
            size.setToolTip("Side/diameter in mm. 0 uses the detected contact overlap.")

            family = _LightPopupComboBox()
            for family_key, family_label in VISIBLE_REGION_FAMILIES:
                family.addItem(family_label, family_key)
            family.setCurrentIndex(max(0, family.findData(str(getattr(transition, "interphase_family", "solid")).lower())))
            RegionDesignerDialog._apply_ald_combo_style(family, 95)
            family.setFixedSize(95, 22)
            family.setToolTip("Interphase material family.")

            structure = _LightPopupComboBox()
            RegionDesignerDialog._apply_ald_combo_style(structure, 140)
            structure.setFixedSize(140, 22)
            structure.setToolTip("Interphase structure.")

            cell = QDoubleSpinBox()
            cell.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
            cell.setRange(0.001, 9999.0)
            cell.setDecimals(3)
            cell.setSingleStep(0.1)
            cell.setValue(float(getattr(transition, "interphase_cell", 1.0)))
            cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setStyleSheet(RegionDesignerDialog._spin_style())
            cell.setFixedSize(55, 22)
            cell.setToolTip("Interphase unit cell size.")

            density = QDoubleSpinBox()
            density.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
            density.setRange(0.1, 99.9)
            density.setDecimals(2)
            density.setSingleStep(1.0)
            density.setValue(float(getattr(transition, "interphase_density", 30.0)))
            density.setAlignment(Qt.AlignmentFlag.AlignCenter)
            density.setStyleSheet(RegionDesignerDialog._spin_style())
            density.setFixedSize(55, 22)
            density.setToolTip("Interphase relative density.")

            material_name = QLineEdit(str(getattr(transition, "interphase_material_name", "Interphase") or "Interphase"))
            material_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            material_name.setStyleSheet(self.app._global_line_edit_style())
            material_name.setFixedSize(95, 22)
            material_name.setToolTip("Material label stored with this interphase.")

            elastic_modulus = QDoubleSpinBox()
            elastic_modulus.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
            elastic_modulus.setRange(0.0, 1_000_000.0)
            elastic_modulus.setDecimals(0)
            elastic_modulus.setSingleStep(100.0)
            elastic_modulus.setValue(float(getattr(transition, "interphase_elastic_modulus", 0.0)))
            elastic_modulus.setAlignment(Qt.AlignmentFlag.AlignCenter)
            elastic_modulus.setStyleSheet(RegionDesignerDialog._spin_style())
            elastic_modulus.setFixedSize(70, 22)
            elastic_modulus.setToolTip("Elastic modulus in MPa. 0 means unspecified.")

            poisson_ratio = QDoubleSpinBox()
            poisson_ratio.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
            poisson_ratio.setRange(0.0, 0.49)
            poisson_ratio.setDecimals(2)
            poisson_ratio.setSingleStep(0.01)
            poisson_ratio.setValue(float(getattr(transition, "interphase_poisson_ratio", 0.30)))
            poisson_ratio.setAlignment(Qt.AlignmentFlag.AlignCenter)
            poisson_ratio.setStyleSheet(RegionDesignerDialog._spin_style())
            poisson_ratio.setFixedSize(55, 22)
            poisson_ratio.setToolTip("Poisson ratio for material metadata.")

            grid.addWidget(small_label("Thickness"), 0, 0)
            grid.addWidget(thickness_box, 0, 1, 1, 2)
            grid.addWidget(small_label("Shape"), 0, 3)
            grid.addWidget(shape, 0, 4)
            grid.addWidget(small_label("Size"), 0, 5)
            grid.addWidget(size, 0, 6)
            grid.addWidget(small_label("Structure"), 1, 0)
            grid.addWidget(structure, 1, 1, 1, 2)
            grid.addWidget(small_label("Type"), 1, 3)
            grid.addWidget(family, 1, 4)
            grid.addWidget(small_label("Cell"), 1, 5)
            grid.addWidget(cell, 1, 6)
            grid.addWidget(small_label("Density"), 1, 7)
            grid.addWidget(density, 1, 8)
            grid.addWidget(small_label("Material"), 2, 0)
            grid.addWidget(material_name, 2, 1, 1, 2)
            grid.addWidget(small_label("E MPa"), 2, 3)
            grid.addWidget(elastic_modulus, 2, 4)
            grid.addWidget(small_label("Nu"), 2, 5)
            grid.addWidget(poisson_ratio, 2, 6)
            grid.setColumnStretch(7, 1)

            def sync_structure_items() -> None:
                fam = family.currentData() or "solid"
                items = self._region_studio_structures(str(fam))
                current = structure.currentData() or structure.currentText() or str(getattr(transition, "interphase_structure", "Gyroid"))
                structure.blockSignals(True)
                structure.clear()
                for item in items:
                    structure.addItem(item, item)
                found = structure.findText(str(current))
                if found < 0:
                    found = structure.findText(str(getattr(transition, "interphase_structure", "")))
                structure.setCurrentIndex(found if found >= 0 else 0)
                structure.blockSignals(False)
                structured = fam != "solid"
                structure.setEnabled(structured)
                cell.setEnabled(structured)
                density.setEnabled(structured)

            def sync(_checked: bool | None = None) -> None:
                active = enabled.isChecked()
                enabled.setStyleSheet(
                    f"QPushButton {{ background: {C_BTN_GREEN if active else C_BTN_RED}; color: white; "
                    "border: 1px solid rgba(0,0,0,0.20); border-radius: 5px; padding: 0px; "
                    "font-size: 10px; font-weight: 700; }}"
                    "QPushButton:pressed { padding: 0px; }"
                )
                panel.setVisible(active)
                thickness.setEnabled(active)
                shape.setEnabled(active)
                size.setEnabled(active and shape.currentData() != "box")
                family.setEnabled(active)
                material_name.setEnabled(active)
                elastic_modulus.setEnabled(active)
                poisson_ratio.setEnabled(active)
                sync_structure_items()

            enabled.toggled.connect(sync)
            family.currentIndexChanged.connect(sync)
            shape.currentIndexChanged.connect(sync)
            for widget in (thickness, structure, cell, density, shape, size, material_name, elastic_modulus, poisson_ratio):
                self.app.register_live_preview_widget(widget, "Contacts" if self.app.current_mode == "Contacts" else "Region Studio")
            sync()

            layout.addWidget(enabled)
            layout.addStretch(1)
            return {
                "row": container,
                "enabled": enabled,
                "thickness": thickness,
                "family": family,
                "structure": structure,
                "cell": cell,
                "density": density,
                "shape": shape,
                "size": size,
                "material_name": material_name,
                "elastic_modulus": elastic_modulus,
                "poisson_ratio": poisson_ratio,
            }

        @staticmethod
        def _region_studio_compact_param_label(key: str, label: str) -> str:
            return compact_merge_parameter_label(key, label)

        @staticmethod
        def _region_studio_parameter_tooltip(parameter) -> str:
            pieces = [parameter.label]
            range_text = RegionDesignerDialog._parameter_range_text(parameter)
            if range_text:
                pieces.append(f"Min-max: {range_text}")
            detail = merge_parameter_detail(parameter)
            if detail:
                pieces.append(detail)
            return "\n".join(pieces)

        def _region_studio_labeled_spin(
            self,
            label: str,
            minimum: float,
            maximum: float,
            value: float,
            decimals: int,
            width: int,
            tooltip: str,
        ) -> dict:
            box = QWidget()
            box.setFixedWidth(width)
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(0, 0, 0, 0)
            box_layout.setSpacing(1)
            name = QLabel(label)
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name.setFixedHeight(16)
            name.setToolTip(tooltip)
            range_label = QLabel(f"{minimum:g}-{maximum:g}")
            range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            range_label.setProperty("role", "subtle")
            range_label.setFixedHeight(12)
            range_label.setToolTip(tooltip)
            spin = self._region_studio_spin(minimum, maximum, value, decimals)
            spin.setFixedSize(width, 22)
            spin.setToolTip(tooltip)
            box_layout.addWidget(name)
            box_layout.addWidget(spin)
            box_layout.addWidget(range_label)
            return {"box": box, "input": spin, "label": name, "range_label": range_label}

        def _region_studio_density_thickness_control(self, recipe) -> dict:
            """Build the CAD region density/thickness control."""
            mode = str(getattr(recipe, THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE))
            is_density = mode != THICKNESS_CONTROL_MODE
            control = self._region_studio_labeled_spin(
                "Density" if is_density else "Thickness",
                0.1 if is_density else 0.01,
                99.9 if is_density else 500.0,
                float(
                    getattr(recipe, "density", 30.0)
                    if is_density
                    else getattr(recipe, FIELD_THICKNESS_KEY, DEFAULT_FIELD_THICKNESS_MM)
                ),
                1 if is_density else 2,
                82,
                "Target relative density percentage or physical wall thickness.",
            )
            mode_button = self._region_studio_density_thickness_button(is_density)
            control["box"].layout().addWidget(mode_button)
            control["box"].setFixedWidth(82)
            control["mode"] = mode_button
            control["density_value"] = float(getattr(recipe, "density", 30.0))
            control[FIELD_THICKNESS_KEY] = float(getattr(recipe, FIELD_THICKNESS_KEY, DEFAULT_FIELD_THICKNESS_MM))
            self._region_studio_set_density_thickness_state(control, is_density)
            return control

        def _region_studio_density_thickness_button(self, is_density: bool) -> QPushButton:
            """Create the CAD density/thickness mode button."""
            button = QPushButton("Density" if is_density else "Thickness")
            button.setCheckable(True)
            button.setChecked(is_density)
            button.setFixedSize(82, 16)
            button.setToolTip("Toggle density percentage or physical thickness in millimeters.")
            button.setProperty(THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE if is_density else THICKNESS_CONTROL_MODE)
            button.setStyleSheet(density_thickness_mode_button_style(is_density, 9))
            return button

        def _region_studio_set_density_thickness_state(self, control: dict, is_density: bool) -> None:
            """Apply CAD density/thickness limits and labels."""
            spin = control["input"]
            spin.setRange(0.1 if is_density else 0.01, 99.9 if is_density else 500.0)
            spin.setDecimals(1 if is_density else 2)
            spin.setSuffix("%" if is_density else " mm")
            control["label"].setText("Density" if is_density else "Thickness")
            control["range_label"].setText("0.1-99.9" if is_density else "0.01-500")
            control["mode"].setText("Density" if is_density else "Thickness")
            control["mode"].setStyleSheet(density_thickness_mode_button_style(is_density, 9))

        def _region_studio_toggle_density_thickness(self, control: dict, is_density: bool) -> None:
            """Switch CAD region density/thickness mode without losing either value."""
            old_is_density = control.get("mode").property(THICKNESS_CONTROL_MODE_KEY) != THICKNESS_CONTROL_MODE
            if old_is_density:
                control["density_value"] = float(control["input"].value())
            else:
                control[FIELD_THICKNESS_KEY] = float(control["input"].value())
            self._region_studio_set_density_thickness_state(control, is_density)
            control["input"].setValue(control["density_value"] if is_density else control[FIELD_THICKNESS_KEY])
            control["mode"].setProperty(THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE if is_density else THICKNESS_CONTROL_MODE)

        def _region_studio_labeled_combo(
            self,
            label: str,
            range_text: str,
            combo: QComboBox,
            width: int,
            tooltip: str,
        ) -> dict:
            box = QWidget()
            box.setFixedWidth(width)
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(0, 0, 0, 0)
            box_layout.setSpacing(1)
            name = QLabel(label)
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name.setFixedHeight(16)
            name.setToolTip(tooltip)
            range_label = QLabel(range_text)
            range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            range_label.setProperty("role", "subtle")
            range_label.setFixedHeight(12)
            range_label.setToolTip(tooltip)
            combo.setFixedSize(width, 22)
            combo.setToolTip(tooltip)
            box_layout.addWidget(name)
            box_layout.addWidget(combo)
            box_layout.addWidget(range_label)
            return {"box": box, "input": combo, "label": name, "range_label": range_label}

        def _region_studio_spin(self, minimum: float, maximum: float, value: float, decimals: int) -> QDoubleSpinBox:
            spin = QDoubleSpinBox()
            spin.setLocale(QLocale(QLocale.C))
            spin.setRange(minimum, maximum)
            spin.setDecimals(decimals)
            spin.setValue(float(value))
            spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            spin.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            spin.setFixedSize(75, 25)
            spin.setStyleSheet("QDoubleSpinBox { background: white; border: 1px solid #B8C3D1; border-radius: 4px; padding: 0px; }")
            return spin

        def _region_studio_set_structure_items(self, control: dict, current: str | None = None) -> None:
            family = control["family"].currentData() or "solid"
            items = self._region_studio_structures(family)
            combo = control["structure"]
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(items)
            RegionDesignerDialog._apply_combo_item_roles(combo)
            apply_structure_item_tooltips(combo)
            target = canonical_structure_item(current or DEFAULT_STRUCTURE_BY_FAMILY.get(family, items[0]))
            combo.setCurrentIndex(max(0, combo.findText(target)))
            combo.blockSignals(False)
            self._region_studio_apply_solid_state(control)

        def _region_studio_family_changed(self, control: dict) -> None:
            self._region_studio_set_structure_items(control)
            self._region_studio_rebuild_region_parameters(control, {})

        def _region_studio_structure_changed(self, control: dict) -> None:
            saved = self._region_studio_collect_region_parameters(control)
            self._region_studio_rebuild_region_parameters(control, saved)

        def _region_studio_apply_solid_state(self, control: dict) -> None:
            is_solid = control["family"].currentData() == "solid"
            control["structure"].setEnabled(not is_solid)
            for key in ("cell", "density", "mesh"):
                control[key].setEnabled(not is_solid)
            self._region_studio_update_quick_buttons(control)

        def _region_studio_rebuild_region_parameters(self, control: dict, saved: dict | None = None) -> None:
            layout = control.get("params_layout")
            if layout is None:
                return
            self._region_studio_clear_layout(layout)
            control["params"] = {}
            definitions = self._region_studio_parameter_definitions(control)
            if not definitions:
                return
            saved_values = dict(saved or {})
            row_layout = None
            for parameter_index, definition in enumerate(definitions):
                if parameter_index % MERGE_PARAMS_PER_ROW == 0:
                    if parameter_index > 0:
                        separator = QFrame()
                        separator.setFrameShape(QFrame.Shape.HLine)
                        separator.setFixedHeight(1)
                        separator.setStyleSheet(f"background: {C_BORDER}; border: none;")
                        layout.addWidget(separator)
                    row_widget = QWidget()
                    row_layout = QHBoxLayout(row_widget)
                    row_layout.setContentsMargins(0, 0, 0, 0)
                    row_layout.setSpacing(2)
                    row_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
                    layout.addWidget(row_widget)
                value = saved_values.get(definition["key"], definition["default"])
                if definition.get("kind") == "bool":
                    param = self._region_studio_bool_parameter(definition, bool(value))
                elif definition.get("kind") == "choice":
                    param = self._region_studio_choice_parameter(definition, str(value))
                else:
                    param = self._region_studio_labeled_spin(
                        definition["label"],
                        definition["minimum"],
                        definition["maximum"],
                        value,
                        definition.get("decimals", 2),
                        definition.get("width", 55),
                        definition.get("tooltip", ""),
                )
                if row_layout is not None:
                    row_layout.addWidget(param["box"])
                control["params"][definition["key"]] = param["input"]
                self.app.register_live_preview_widget(param["input"], "Region Studio")
                self._region_studio_connect_region_live_widget(param["input"], control)

        def _region_studio_parameter_definitions(self, control: dict) -> list[dict]:
            family = str(control["family"].currentData() or "").lower()
            if family != "porous":
                return []
            structure = control["structure"].currentText()
            if structure == "Voronoi Cell":
                return [
                    {"key": "seed_count", "label": "Seeds", "default": 24, "minimum": 4, "maximum": 500, "decimals": 0, "width": 50, "tooltip": "Number of porous seed points."},
                    {"key": "random_seed", "label": "Seed ID", "default": 42, "minimum": 0, "maximum": 999999, "decimals": 0, "width": 65, "tooltip": "Random seed for repeatable porous patterns."},
                ]
            if structure == "Advanced Voronoi":
                return [
                    {"key": "seed_count", "label": "Seeds", "default": 32, "minimum": 4, "maximum": 500, "decimals": 0, "width": 50, "tooltip": "Number of porous seed points."},
                    {"key": "random_seed", "label": "Seed ID", "default": 42, "minimum": 0, "maximum": 999999, "decimals": 0, "width": 65, "tooltip": "Random seed for repeatable porous patterns."},
                    {"key": "weight_scale", "label": "Weight", "default": 0.35, "minimum": 0.0, "maximum": 2.0, "decimals": 2, "width": 55, "tooltip": "Weighted Voronoi influence strength."},
                    {"key": "centroidal_iterations", "label": "Iter.", "default": 2, "minimum": 0, "maximum": 20, "decimals": 0, "width": 50, "tooltip": "Centroidal relaxation iterations."},
                    {"key": "weighted_voronoi", "label": "Weighted", "default": True, "kind": "bool", "tooltip": "Enable weighted Voronoi behavior."},
                    {"key": "centroidal_voronoi", "label": "Centroid", "default": True, "kind": "bool", "tooltip": "Enable centroidal Voronoi relaxation."},
                ]
            if structure == "Stochastic Foam":
                return [
                    {"key": "foam_sigma", "label": "Sigma", "default": 1.6, "minimum": 0.1, "maximum": 10.0, "decimals": 2, "width": 55, "tooltip": "Smoothing scale for stochastic foam."},
                    {"key": "random_seed", "label": "Seed ID", "default": 42, "minimum": 0, "maximum": 999999, "decimals": 0, "width": 65, "tooltip": "Random seed for repeatable porous patterns."},
                ]
            if structure in ADVANCED_POROUS_MODES:
                definitions = []
                for parameter in get_advanced_porous_generator(structure).parameter_definitions():
                    if parameter.choices:
                        definitions.append(self._region_studio_choice_definition(parameter))
                        continue
                    minimum, maximum, decimals, width = self._region_studio_advanced_parameter_range(parameter.key)
                    definitions.append({
                        "key": parameter.key,
                        "label": self._region_studio_short_parameter_label(parameter.key, parameter.label),
                        "default": parameter.default,
                        "minimum": minimum,
                        "maximum": maximum,
                        "decimals": decimals,
                        "width": width,
                        "tooltip": f"{parameter.label} {parameter.unit}".strip(),
                    })
                return definitions
            return []

        def _region_studio_choice_definition(self, parameter) -> dict:
            return {
                "key": parameter.key,
                "label": self._region_studio_short_parameter_label(parameter.key, parameter.label),
                "default": parameter.default,
                "kind": "choice",
                "choices": parameter.choices,
                "width": 110,
                "tooltip": parameter.label,
            }

        def _region_studio_advanced_parameter_range(self, key: str) -> tuple[float, float, int, int]:
            key_l = key.lower()
            if "random_seed" in key_l:
                return 0, 999999, 0, 65
            if "iteration" in key_l:
                return 1, 240, 0, 55
            if "grid_tile_count" in key_l:
                return 2, 24, 0, 55
            if "tile_size" in key_l:
                return 2, 32, 0, 55
            if "grid_size" in key_l:
                return 8, 120, 0, 55
            if "target_porosity" in key_l:
                return 5, 95, 0, 60
            if "threshold" in key_l or "bias" in key_l:
                return -1.0, 1.0, 2, 55
            if "feed" in key_l or "kill" in key_l:
                return 0.001, 0.12, 4, 60
            if key_l in {"du", "dv", "mobility", "epsilon"}:
                return 0.01, 3.0, 2, 55
            if "time_step" in key_l:
                return 0.01, 2.0, 2, 55
            if "noise" in key_l:
                return 0.0, 0.35, 3, 55
            if "sigma" in key_l or "correlation_length" in key_l or "target_pore_size" in key_l:
                return 0.1, 10.0, 2, 60
            return 0.0, 10.0, 2, 55

        def _region_studio_bool_parameter(self, definition: dict, value: bool) -> dict:
            box = QWidget()
            box.setFixedWidth(65)
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(0, 0, 0, 0)
            box_layout.setSpacing(1)
            label = QLabel(definition["label"])
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setFixedHeight(16)
            label.setToolTip(definition.get("tooltip", ""))
            range_label = QLabel("off-on")
            range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            range_label.setProperty("role", "subtle")
            range_label.setFixedHeight(12)
            combo = _LightPopupComboBox()
            combo.addItem("Off", False)
            combo.addItem("On", True)
            combo.setCurrentIndex(1 if value else 0)
            RegionDesignerDialog._apply_ald_combo_style(combo, 65)
            combo.setFixedSize(65, 22)
            combo.setToolTip(definition.get("tooltip", ""))
            box_layout.addWidget(label)
            box_layout.addWidget(combo)
            box_layout.addWidget(range_label)
            return {"box": box, "input": combo}

        def _region_studio_choice_parameter(self, definition: dict, value: str) -> dict:
            width = int(definition.get("width", 110))
            combo = _LightPopupComboBox()
            combo.addItems(list(definition.get("choices", ())))
            combo.setCurrentIndex(max(0, combo.findText(value)))
            RegionDesignerDialog._apply_ald_combo_style(combo, width)
            combo.setFixedSize(width, 22)
            combo.setToolTip(definition.get("tooltip", ""))
            return self._region_studio_choice_box(definition, combo, width)

        def _region_studio_choice_box(self, definition: dict, combo, width: int) -> dict:
            box = QWidget()
            box.setFixedWidth(width)
            layout = QVBoxLayout(box)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(1)
            label = QLabel(definition["label"])
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setToolTip(definition.get("tooltip", ""))
            layout.addWidget(label)
            layout.addWidget(combo)
            return {"box": box, "input": combo}

        def _region_studio_collect_region_parameters(self, control: dict) -> dict:
            parameters = {}
            for key, widget in control.get("params", {}).items():
                if isinstance(widget, QComboBox):
                    data = widget.currentData()
                    parameters[key] = data if data is not None else widget.currentText()
                elif isinstance(widget, QDoubleSpinBox):
                    value = widget.value()
                    parameters[key] = int(round(value)) if widget.decimals() == 0 else float(value)
            return parameters
