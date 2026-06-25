from __future__ import annotations


from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QMenu,
    QPushButton,
    QTableWidgetItem,
    QWidgetAction,
    QWidget,
)
from services.file_dialog_history import get_open_file_name, get_open_file_names, get_save_file_name
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.mesh_spacing import (
    mesh_spacing_from_mm,
    mesh_spacing_text,
    mesh_spacing_unit_range,
    normalized_mesh_spacing,
)

from services.region_project_domain import DEFAULT_STRUCTURE_BY_FAMILY, CAD_BOUNDARY_PADDING_MM
from services.region_project_repository import load_region_project, save_region_project
from services.structure_item_catalog import structure_items_for_family
from ui_components.custom_widgets import _fit_combo_popup_width
from constants import (
    AUXETIC_ITEMS,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    C_BTN_RED,
    EXPERIMENTAL_REFERENCE_SUFFIX,
    MESH_INPUT_DEFAULT_POINTS,
    LATTICE_ITEMS,
    POROUS_ITEMS,
    TPMS_ITEMS,
)
from core.libraries import AUXETIC_FUNCTIONS, LATTICE_FUNCTIONS, TPMS_FUNCTIONS
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from ui_components.button_styles import (
    menu_popup_style,
)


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
                pass


def _structure_key(label: str) -> str:
    text = str(label or "").strip()
    if text.endswith(EXPERIMENTAL_REFERENCE_SUFFIX):
        text = text[: -len(EXPERIMENTAL_REFERENCE_SUFFIX)]
    return text


def _merged_structure_items(*groups) -> list[str]:
    items: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for item in group:
            key = _structure_key(item)
            if not key or key in seen:
                continue
            items.append(str(item))
            seen.add(key)
    return items


STRUCTURES_BY_FAMILY: dict[str, list[str]] = {
    "solid": ["Solid"],
    "tpms": _merged_structure_items(TPMS_ITEMS, TPMS_FUNCTIONS.keys()),
    "lattice": _merged_structure_items(LATTICE_ITEMS, LATTICE_FUNCTIONS.keys()),
    "porous": _merged_structure_items(POROUS_ITEMS, ADVANCED_POROUS_MODES),
    "auxetic": _merged_structure_items(AUXETIC_ITEMS, AUXETIC_FUNCTIONS.keys()),
}
FAMILY_LABELS = {
    "solid": "Solid",
    "tpms": "TPMS",
    "lattice": "LATTICE",
    "porous": "POROUS",
    "auxetic": "AUXETIC",
}

class RegionDesignerTableMixin:
        @staticmethod
        def _spin_style() -> str:
            return (
                f"QDoubleSpinBox {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border: 1px solid {ALD_FIELD_BORDER}; "
                "border-radius: 4px; padding: 0px; font-size: 10pt; min-height: 20px; max-height: 20px; }"
                f"QDoubleSpinBox:focus {{ background: #FCFDFF; border: 1px solid {ALD_FIELD_FOCUS}; }}"
                "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; border: none; }"
            )

        @staticmethod
        def _short_method_name(display_name: str) -> str:
            mapping = {
                "Linear Interpolation (Lerp)": "Linear",
                "Hermite Interpolation / Smoothstep": "Smoothstep",
                "Polynomial Smooth Boolean / IQ Smooth Min": "IQ Smooth Min",
                "Threshold Grading": "Threshold",
                "Gaussian Local Transition": "Gaussian",
                "Periodic / Sinusoidal Transition": "Periodic",
                "R-Function Based Merge": "R-Function",
                "Boolean Union": "Union",
                "Boolean Intersection": "Intersection",
                "Boolean Difference": "Difference",
                "Masking / Spatial Partition": "Masking",
            }
            return mapping.get(display_name, display_name)

        def open_project(self) -> None:
            path = get_open_file_name(self, "Open Region Project", "", "Region Project (*.json)")
            if path:
                self.load_project(path)

        def add_stl_regions(self) -> None:
            paths = get_open_file_names(
                self,
                "Import Region Geometry",
                "",
                IMPORT_GEOMETRY_FILTER,
            )
            if not paths:
                return
            from services.region_project_mesh import create_project_from_stl_paths

            added = create_project_from_stl_paths(paths, start_index=len(self.project.regions) + 1)
            self.project.regions.extend(added.regions)
            self.project.transitions.extend(added.transitions)
            self._populate_table()
            self._set_host_status(f"Imported {len(added.regions)} region(s) from {len(paths)} file(s).")

        def load_project(self, path: str) -> None:
            self.project = load_region_project(path)
            self.project_path = path
            self._populate_table()

        def save_project(self) -> None:
            self._sync_project_from_table()
            path = self.project_path
            if not path:
                path = get_save_file_name(self, "Save Region Project", "ald_region_project.json", "Region Project (*.json)")
            if not path:
                return
            if not path.lower().endswith(".json"):
                path += ".json"
            save_region_project(self.project, path)
            self.project_path = path

        def _populate_table(self) -> None:
            self.table.setRowCount(0)
            if hasattr(self, "contact_tolerance_input"):
                self.contact_tolerance_input.blockSignals(True)
                self.contact_tolerance_input.setValue(float(getattr(self.project, "contact_tolerance", CAD_BOUNDARY_PADDING_MM)))
                self.contact_tolerance_input.blockSignals(False)
            for recipe in self.project.regions:
                row = self.table.rowCount()
                self.table.insertRow(row)
                self.table.setItem(row, 0, self._region_name_item(recipe.name, self._region_color(row)))

                family_combo = _LightPopupComboBox()
                for family_key, family_label in FAMILY_LABELS.items():
                    family_combo.addItem(family_label, family_key)
                self._apply_ald_combo_style(family_combo, TABLE_FAMILY_WIDTH)
                family_index = family_combo.findData(recipe.family)
                family_combo.setCurrentIndex(family_index if family_index >= 0 else 0)
                structure_combo = _LightPopupComboBox()
                self._set_structure_items(structure_combo, recipe.family, recipe.structure)
                self._apply_ald_combo_style(structure_combo, TABLE_STRUCTURE_WIDTH)
                family_combo.currentIndexChanged.connect(
                    lambda _idx, family_widget=family_combo, combo=structure_combo: self._set_structure_items(
                        combo,
                        family_widget.currentData() or family_widget.currentText().lower(),
                    )
                )
                self.table.setCellWidget(row, 1, family_combo)
                self.table.setCellWidget(row, 2, structure_combo)

                self.table.setItem(row, 3, self._table_item(f"{recipe.cell:g}", "#FFFFFF", align_center=True))
                self.table.setItem(row, 4, self._table_item(f"{recipe.density:g}", "#FFFFFF", align_center=True))
                self.table.setItem(row, 5, self._table_item(str(recipe.mesh), "#FFFFFF", align_center=True))
                self.table.setRowHeight(row, REGION_TABLE_ROW_HEIGHT)
            self.table.setColumnWidth(0, 85)
            self.table.setColumnWidth(1, TABLE_FAMILY_WIDTH)
            self.table.setColumnWidth(2, TABLE_STRUCTURE_WIDTH)
            self.table.setColumnWidth(3, TABLE_CELL_WIDTH)
            self.table.setColumnWidth(4, TABLE_DENSITY_WIDTH)
            self.table.setColumnWidth(5, TABLE_MESH_WIDTH)
            self._apply_global_mesh_state()
            self._populate_region_stack()

        @staticmethod
        def _table_item(text: str, background: str, align_center: bool = False) -> QTableWidgetItem:
            item = QTableWidgetItem(text)
            font = item.font()
            font.setWeight(QFont.Weight.Normal)
            font.setPointSize(10)
            item.setFont(font)
            item.setBackground(QColor(background))
            if align_center:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            return item

        @staticmethod
        def _region_name_item(text: str, color: str) -> QTableWidgetItem:
            item = QTableWidgetItem(text)
            font = item.font()
            font.setWeight(QFont.Weight.Normal)
            font.setPointSize(10)
            item.setFont(font)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            bg = QColor(color)
            item.setBackground(bg)
            luminance = (0.2126 * bg.redF()) + (0.7152 * bg.greenF()) + (0.0722 * bg.blueF())
            item.setForeground(QColor(ALD_TEXT_PRIMARY if luminance > 0.62 else "#FFFFFF"))
            return item

        def _region_color(self, row: int) -> str:
            if 0 <= row < len(self.project.regions):
                color = (self.project.regions[row].color or "").strip()
                if QColor(color).isValid():
                    return color
            return REGION_COLORS[row % len(REGION_COLORS)]

        def _show_region_context_menu(self, position) -> None:
            item = self.table.itemAt(position)
            if item is None or item.column() != 0:
                return
            row = item.row()
            if row < 0 or row >= len(self.project.regions):
                return

            menu = QMenu(self)
            palette_widget = QWidget(menu)
            palette_layout = QGridLayout(palette_widget)
            palette_layout.setContentsMargins(0, 0, 0, 0)
            palette_layout.setHorizontalSpacing(2)
            palette_layout.setVerticalSpacing(2)
            swatches = [
                "#B7892F", "#D1A34A", "#E2C96B", "#7D8F45",
                "#6F8A55", "#5F7F73", "#B05F3C", "#A37A58",
                "#8A6F9E", "#6C735B", "#9E3828", "#2A4D78",
            ]
            for index, color in enumerate(swatches):
                button = QPushButton("")
                button.setFixedSize(25, 25)
                button.setStyleSheet(
                    f"QPushButton {{ background: {color}; border: 1px solid {ALD_FIELD_BORDER}; "
                    "border-radius: 4px; padding: 0px; }}"
                    f"QPushButton:hover {{ border: 1px solid {ALD_FIELD_HOVER}; }}"
                )
                button.clicked.connect(lambda _checked=False, value=color, menu_ref=menu: self._set_region_color(row, value, menu_ref))
                palette_layout.addWidget(button, index // 4, index % 4)

            custom_button = QPushButton("Custom")
            custom_button.setFixedHeight(28)
            custom_button.setStyleSheet(
                f"QPushButton {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border-radius: 12px; "
                f"padding: 0px; border: 1px solid {ALD_FIELD_BORDER}; font-size: 13px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {ALD_FIELD_BG}; border: 1px solid {ALD_FIELD_HOVER}; }}"
                f"QPushButton:pressed {{ background: #E9EEF5; border: 1px solid {ALD_FIELD_HOVER}; }}"
            )
            custom_button.clicked.connect(lambda _checked=False, menu_ref=menu: self._pick_custom_region_color(row, menu_ref))
            palette_layout.addWidget(custom_button, 3, 0, 1, 4)

            action = QWidgetAction(menu)
            action.setDefaultWidget(palette_widget)
            menu.addAction(action)
            menu.exec(self.table.viewport().mapToGlobal(position))

        def _set_region_color(self, row: int, color: str, menu: QMenu | None = None) -> None:
            if row < 0 or row >= len(self.project.regions):
                return
            self.project.regions[row].color = color
            item = self.table.item(row, 0)
            if item is not None:
                replacement = self._region_name_item(item.text(), color)
                self.table.setItem(row, 0, replacement)
            if self.current_model is not None:
                self._render_model(self.current_model)
            if menu is not None:
                menu.close()

        def _pick_custom_region_color(self, row: int, menu: QMenu | None = None) -> None:
            current = QColor(self._region_color(row))
            color = QColorDialog.getColor(current, self, "Region Color")
            if color.isValid():
                self._set_region_color(row, color.name(), menu)

        def _first_region_mesh_value(self) -> float:
            for control in getattr(self, "region_controls", []):
                mesh_widget = control.get("mesh")
                if isinstance(mesh_widget, QDoubleSpinBox):
                    return normalized_mesh_spacing(mesh_widget.value())
            if self.table.rowCount():
                return normalized_mesh_spacing(self._float_item(0, 5, MESH_INPUT_DEFAULT_POINTS))
            return MESH_INPUT_DEFAULT_POINTS

        def _toggle_global_mesh(self, checked: bool) -> None:
            self.global_mesh_enabled = bool(checked)
            if hasattr(self, "mesh_value_input"):
                self.mesh_value_input.setEnabled(self.global_mesh_enabled)
            if self.global_mesh_enabled and self.table.rowCount() and hasattr(self, "mesh_value_input"):
                value = self._first_region_mesh_value()
                self._set_global_mesh_value_mm(value)
            self._apply_global_mesh_state()

        def _on_global_mesh_value_changed(self, value: float) -> None:
            if not self.global_mesh_enabled:
                return
            self._apply_global_mesh_state(mesh_spacing_text(normalized_mesh_spacing(value, self._global_mesh_unit())))

        def _on_global_mesh_unit_changed(self, unit: str) -> None:
            previous = str(self.mesh_value_unit_combo.property("previous_unit") or "mm")
            spacing_mm = normalized_mesh_spacing(self.mesh_value_input.value(), previous)
            self.mesh_value_unit_combo.setProperty("previous_unit", unit)
            self._set_global_mesh_value_mm(spacing_mm)
            if self.global_mesh_enabled:
                self._apply_global_mesh_state()

        def _set_global_mesh_value_mm(self, spacing_mm: float) -> None:
            unit = self._global_mesh_unit()
            minimum, maximum = mesh_spacing_unit_range(unit)
            self.mesh_value_input.blockSignals(True)
            self.mesh_value_input.setRange(minimum, maximum)
            self.mesh_value_input.setValue(mesh_spacing_from_mm(spacing_mm, unit))
            self.mesh_value_input.blockSignals(False)

        def _global_mesh_unit(self) -> str:
            combo = getattr(self, "mesh_value_unit_combo", None)
            return str(combo.currentText()) if combo is not None else "mm"

        def _apply_global_mesh_state(self, shared_mesh: str | None = None) -> None:
            if not hasattr(self, "table"):
                return
            if shared_mesh is None:
                shared_mesh = mesh_spacing_text(normalized_mesh_spacing(self.mesh_value_input.value(), self._global_mesh_unit())) if hasattr(self, "mesh_value_input") else "0.05"
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 5)
                if item is None:
                    continue
                if self.global_mesh_enabled:
                    item.setText(shared_mesh)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    item.setForeground(Qt.GlobalColor.darkGray)
                else:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                    item.setForeground(Qt.GlobalColor.black)
            for control in getattr(self, "region_controls", []):
                mesh_widget = control.get("mesh")
                if isinstance(mesh_widget, QDoubleSpinBox):
                    if self.global_mesh_enabled:
                        mesh_widget.setValue(float(shared_mesh))
                        mesh_widget.setEnabled(False)
                    else:
                        mesh_widget.setEnabled(True)
                self._apply_region_solid_state(control)

        @staticmethod
        def _set_structure_items(combo: QComboBox, family: str, current: str | None = None) -> None:
            combo.blockSignals(True)
            combo.clear()
            items = structure_items_for_family(family)
            combo.addItems(items)
            dialog_class = globals().get("RegionDesignerDialog")
            if dialog_class is not None:
                dialog_class._apply_combo_item_roles(combo)
            target = current or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Gyroid")
            target_index = combo.findText(target)
            if target_index < 0:
                target_key = _structure_key(target)
                target_index = next(
                    (index for index, item in enumerate(items) if _structure_key(item) == target_key),
                    -1,
                )
            combo.setCurrentIndex(target_index if target_index >= 0 else 0)
            combo.blockSignals(False)
            _fit_combo_popup_width(combo)

        def _clear_layout(self, layout) -> None:
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
                elif item.layout():
                    self._clear_layout(item.layout())

