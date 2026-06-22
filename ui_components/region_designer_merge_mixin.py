from __future__ import annotations


from PySide6.QtCore import QPoint, QLocale, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from services.region_project import (
    SOLIDWORKS_BOUNDARY_PADDING_MM,
)
from services.merge_methods import merge_method_options
from services.merge_methods import merge_method_by_display_name
from constants import (
    AUXETIC_ITEMS,
    C_BG_PANEL,
    C_BORDER,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    C_BTN_RED,
    EXPERIMENTAL_REFERENCE_SUFFIX,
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

class RegionDesignerMergeMixin:
        def _populate_region_stack(self) -> None:
            if not hasattr(self, "region_stack_layout"):
                return
            self._clear_layout(self.region_stack_layout)
            self.region_controls = []
            self.merge_controls = []
            for index, recipe in enumerate(self.project.regions):
                self.region_stack_layout.addWidget(self._make_region_card(index, recipe))
                if index < len(self.project.transitions):
                    transition = self.project.transitions[index]
                    self.region_stack_layout.addWidget(self._make_merge_card(index, transition))
            if not self.project.regions:
                empty = QLabel("Add STL or import a CAD region project.")
                empty.setProperty("role", "subtle")
                self.region_stack_layout.addWidget(empty)
            self.region_stack_layout.addStretch(1)
            self._apply_global_mesh_state()

        def _make_region_card(self, index: int, recipe) -> QFrame:
            card = QFrame()
            card.setObjectName("RegionCard")
            card.setStyleSheet(
                f"QFrame#RegionCard {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 16px; }}"
            )
            layout = QVBoxLayout(card)
            layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
            layout.setSpacing(2)

            title_row = QHBoxLayout()
            title_row.setContentsMargins(0, 0, 0, 0)
            title_row.setSpacing(2)
            color = self._region_color(index)
            color_chip = QPushButton("")
            color_chip.setFixedSize(20, 20)
            color_chip.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 1px solid {ALD_FIELD_BORDER}; border-radius: 4px; padding: 0px; }}"
            )
            color_chip.clicked.connect(lambda _checked=False, row=index: self._pick_custom_region_color(row))
            name = QLineEdit(recipe.name)
            name.setFixedHeight(22)
            name.setStyleSheet(
                f"QLineEdit {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border: 1px solid {ALD_FIELD_BORDER}; "
                "border-radius: 4px; padding: 0px; font-size: 10pt; }}"
            )
            title_row.addWidget(color_chip)
            title_row.addWidget(name, 1)
            layout.addLayout(title_row)

            selector_row = QHBoxLayout()
            selector_row.setContentsMargins(0, 0, 0, 0)
            selector_row.setSpacing(2)
            family_combo = _LightPopupComboBox()
            for family_key, family_label in FAMILY_LABELS.items():
                family_combo.addItem(family_label, family_key)
            self._apply_ald_combo_style(family_combo, TABLE_FAMILY_WIDTH)
            family_index = family_combo.findData(recipe.family)
            family_combo.setCurrentIndex(family_index if family_index >= 0 else 0)
            structure_combo = _LightPopupComboBox()
            self._set_structure_items(structure_combo, recipe.family, recipe.structure)
            self._apply_ald_combo_style(structure_combo, TABLE_STRUCTURE_WIDTH)
            selector_row.addWidget(family_combo)
            selector_row.addWidget(structure_combo)
            selector_row.addStretch(1)
            layout.addLayout(selector_row)

            basic_row = QHBoxLayout()
            basic_row.setContentsMargins(0, 0, 0, 0)
            basic_row.setSpacing(2)
            cell = self._region_spin("Cell", 0.01, 500.0, recipe.cell, decimals=2, width=55, tooltip="Unit cell size for this region.")
            density = self._region_spin("Density", 0.0, 100.0, recipe.density, decimals=1, width=55, tooltip="Target relative density percentage.")
            mesh = self._region_spin("Mesh", 0.001, 10.0, recipe.mesh, decimals=3, width=68, tooltip="Target mesh spacing in millimeters for this region.")
            for widget in (cell["box"], density["box"], mesh["box"]):
                basic_row.addWidget(widget)
            basic_row.addStretch(1)
            tolerance_input = None
            if index < len(self.project.transitions):
                transition = self.project.transitions[index]
                tolerance = self._region_spin(
                    "Tol.",
                    0.0,
                    1.0,
                    getattr(transition, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM),
                    decimals=2,
                    width=55,
                    tooltip="Tolerance from this region to the next region. Values above 0.20 mm are saved but capped for boundary padding.",
                )
                tolerance["input"].setSingleStep(0.01)
                basic_row.addWidget(tolerance["box"])
                tolerance_input = tolerance["input"]
            layout.addLayout(basic_row)

            params_widget = QWidget()
            params_layout = QVBoxLayout(params_widget)
            params_layout.setContentsMargins(0, 0, 0, 0)
            params_layout.setSpacing(2)
            layout.addWidget(params_widget)

            control = {
                "recipe": recipe,
                "name": name,
                "family": family_combo,
                "structure": structure_combo,
                "cell": cell["input"],
                "density": density["input"],
                "mesh": mesh["input"],
                "tolerance": tolerance_input,
                "params_layout": params_layout,
                "params": {},
            }
            family_combo.currentIndexChanged.connect(
                lambda _idx, ctl=control: self._on_region_family_changed(ctl)
            )
            name.editingFinished.connect(self._update_merge_titles)
            self.region_controls.append(control)
            self._rebuild_region_parameters(control, recipe.parameters)
            self._apply_region_solid_state(control)
            return card

        def _on_region_family_changed(self, control: dict) -> None:
            family = control["family"].currentData() or control["family"].currentText().lower()
            self._set_structure_items(control["structure"], family)
            self._rebuild_region_parameters(control, {})
            self._apply_region_solid_state(control)

        def _rebuild_region_parameters(self, control: dict, saved: dict | None = None) -> None:
            layout = control["params_layout"]
            self._clear_layout(layout)
            control["params"] = {}
            saved = dict(saved or {})
            definitions = self._region_parameter_definitions(control["family"].currentData())
            if not definitions:
                return
            row_layout = None
            for index, definition in enumerate(definitions):
                if index % MERGE_PARAMS_PER_ROW == 0:
                    if index > 0:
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
                if definition.get("kind") == "bool":
                    param = self._region_bool(definition, bool(saved.get(definition["key"], definition["default"])))
                else:
                    param = self._region_spin(
                        definition["label"],
                        definition["minimum"],
                        definition["maximum"],
                        saved.get(definition["key"], definition["default"]),
                        decimals=definition.get("decimals", 2),
                        width=definition.get("width", 55),
                        tooltip=definition.get("tooltip", ""),
                    )
                if row_layout is not None:
                    row_layout.addWidget(param["box"])
                control["params"][definition["key"]] = param["input"]

        def _apply_region_solid_state(self, control: dict) -> None:
            is_solid = (control["family"].currentData() or "").lower() == "solid"
            for key in ("cell", "density", "mesh"):
                widget = control.get(key)
                if isinstance(widget, QDoubleSpinBox):
                    widget.setEnabled(not is_solid and not (key == "mesh" and self.global_mesh_enabled))
            structure = control.get("structure")
            if isinstance(structure, QComboBox):
                structure.setEnabled(not is_solid)

        @staticmethod
        def _region_parameter_definitions(family: str) -> list[dict]:
            if str(family).lower() != "porous":
                return []
            return [
                {"key": "seed_count", "label": "Seeds", "default": 24, "minimum": 4, "maximum": 500, "decimals": 0, "width": 50, "tooltip": "Number of porous seed points."},
                {"key": "random_seed", "label": "Seed ID", "default": 42, "minimum": 0, "maximum": 999999, "decimals": 0, "width": 65, "tooltip": "Random seed for repeatable porous patterns."},
                {"key": "foam_sigma", "label": "Sigma", "default": 1.6, "minimum": 0.1, "maximum": 10.0, "decimals": 2, "width": 55, "tooltip": "Smoothing scale for stochastic foam."},
                {"key": "weight_scale", "label": "Weight", "default": 0.35, "minimum": 0.0, "maximum": 2.0, "decimals": 2, "width": 55, "tooltip": "Weighted Voronoi influence strength."},
                {"key": "centroidal_iterations", "label": "Iter.", "default": 2, "minimum": 0, "maximum": 20, "decimals": 0, "width": 50, "tooltip": "Centroidal relaxation iterations."},
                {"key": "weighted_voronoi", "label": "Weighted", "default": True, "kind": "bool", "tooltip": "Enable weighted Voronoi behavior."},
                {"key": "centroidal_voronoi", "label": "Centroid", "default": True, "kind": "bool", "tooltip": "Enable centroidal Voronoi relaxation."},
            ]

        def _region_spin(self, label: str, minimum: float, maximum: float, value: float, *, decimals: int, width: int, tooltip: str) -> dict:
            box = QWidget()
            box.setFixedWidth(width)
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(0, 0, 0, 0)
            box_layout.setSpacing(1)
            name = QLabel(label)
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name.setFixedHeight(16)
            name.setToolTip(tooltip)
            rng = QLabel(f"{minimum:g}-{maximum:g}")
            rng.setAlignment(Qt.AlignmentFlag.AlignCenter)
            rng.setProperty("role", "subtle")
            rng.setFixedHeight(12)
            rng.setToolTip(tooltip)
            spin = QDoubleSpinBox()
            spin.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
            spin.setRange(float(minimum), float(maximum))
            spin.setDecimals(int(decimals))
            spin.setSingleStep(1.0 if decimals == 0 else 0.01)
            spin.setValue(float(value))
            spin.setFixedSize(width, 22)
            spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            spin.setStyleSheet(self._spin_style())
            spin.setToolTip(tooltip)
            box_layout.addWidget(name)
            box_layout.addWidget(rng)
            box_layout.addWidget(spin)
            return {"box": box, "input": spin}

        def _region_bool(self, definition: dict, value: bool) -> dict:
            box = QWidget()
            box.setFixedWidth(65)
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(0, 0, 0, 0)
            box_layout.setSpacing(1)
            label = QLabel(definition["label"])
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setFixedHeight(16)
            label.setToolTip(definition.get("tooltip", ""))
            rng = QLabel("off-on")
            rng.setAlignment(Qt.AlignmentFlag.AlignCenter)
            rng.setProperty("role", "subtle")
            rng.setFixedHeight(12)
            combo = _LightPopupComboBox()
            combo.addItem("Off", False)
            combo.addItem("On", True)
            self._apply_ald_combo_style(combo, 65)
            combo.setCurrentIndex(1 if value else 0)
            combo.setToolTip(definition.get("tooltip", ""))
            box_layout.addWidget(label)
            box_layout.addWidget(rng)
            box_layout.addWidget(combo)
            return {"box": box, "input": combo}

        def _make_merge_card(self, index: int, transition) -> QFrame:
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
            title = QLabel(f"M{index + 1}: {transition.left}-{transition.right}")
            title_row.addWidget(title)
            method_combo = _LightPopupComboBox()
            for display_name in merge_method_options():
                method_combo.addItem(self._short_method_name(display_name), display_name)
            self._apply_ald_combo_style(method_combo, MERGE_METHOD_WIDTH)
            selected_index = method_combo.findData(transition.method)
            method_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
            title_row.addWidget(method_combo)
            layout.addLayout(title_row)
            desc = QLabel("")
            desc.setWordWrap(True)
            desc.setProperty("role", "subtle")
            layout.addWidget(desc)
            params_widget = QWidget()
            params_layout = QVBoxLayout(params_widget)
            params_layout.setContentsMargins(0, 0, 0, 0)
            params_layout.setSpacing(2)
            layout.addWidget(params_widget)
            merge_control = {
                "title": title,
                "method": method_combo,
                "params": {},
                "params_layout": params_layout,
                "description": desc,
                "transition": transition,
            }
            method_combo.currentIndexChanged.connect(lambda _idx, ctl=merge_control: self._rebuild_merge_parameters(ctl))
            self.merge_controls.append(merge_control)
            self._rebuild_merge_parameters(merge_control)
            return card

        def _update_merge_titles(self) -> None:
            names = []
            controls = getattr(self, "region_controls", [])
            for index, recipe in enumerate(self.project.regions):
                name = recipe.name
                if index < len(controls):
                    widget = controls[index].get("name")
                    if isinstance(widget, QLineEdit) and widget.text().strip():
                        name = widget.text().strip()
                        recipe.name = name
                names.append(name)
            for index, transition in enumerate(self.project.transitions):
                if index + 1 >= len(names):
                    continue
                transition.left = names[index]
                transition.right = names[index + 1]
                if index < len(getattr(self, "merge_controls", [])):
                    title = self.merge_controls[index].get("title")
                    if isinstance(title, QLabel):
                        title.setText(f"M{index + 1}: {transition.left}-{transition.right}")

        def _populate_merge_controls(self) -> None:
            while self.merge_scroll_layout.count():
                item = self.merge_scroll_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            self.merge_controls = []

            if not self.project.transitions:
                empty = QLabel("Add at least two regions to edit merge settings.")
                empty.setProperty("role", "subtle")
                self.merge_scroll_layout.addWidget(empty)
                self.merge_scroll_layout.addStretch(1)
                return

            for index, transition in enumerate(self.project.transitions):
                card = QFrame()
                card.setObjectName("MergeCard")
                card.setStyleSheet(
                    f"QFrame#MergeCard {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 16px; }}"
                )
                layout = QVBoxLayout(card)
                layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
                layout.setSpacing(REGION_INNER_GAP)

                title_row = QHBoxLayout()
                title_row.setContentsMargins(0, 0, 0, 0)
                title_row.setSpacing(5)
                title = QLabel(f"M{index + 1}: {transition.left}-{transition.right}")
                title_row.addWidget(title)
                method_combo = _LightPopupComboBox()
                for display_name in merge_method_options():
                    method_combo.addItem(self._short_method_name(display_name), display_name)
                self._apply_ald_combo_style(method_combo, MERGE_METHOD_WIDTH)
                selected_index = method_combo.findData(transition.method)
                method_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
                title_row.addWidget(method_combo, 1)
                layout.addLayout(title_row)

                desc = QLabel("")
                desc.setWordWrap(True)
                desc.setProperty("role", "subtle")
                layout.addWidget(desc)

                params_widget = QWidget()
                params_layout = QVBoxLayout(params_widget)
                params_layout.setContentsMargins(0, 0, 0, 0)
                params_layout.setSpacing(2)
                layout.addWidget(params_widget)

                merge_control = {
                    "title": title,
                    "method": method_combo,
                    "params": {},
                    "params_layout": params_layout,
                    "description": desc,
                    "transition": transition,
                }
                method_combo.currentIndexChanged.connect(lambda _idx, ctl=merge_control: self._rebuild_merge_parameters(ctl))
                self.merge_controls.append(merge_control)
                self.merge_scroll_layout.addWidget(card)
                self._rebuild_merge_parameters(merge_control)

            self.merge_scroll_layout.addStretch(1)

        def _rebuild_merge_parameters(self, control: dict) -> None:
            layout = control["params_layout"]
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            control["params"] = {}

            transition = control["transition"]
            display_name = control["method"].currentData() or control["method"].currentText()
            method = merge_method_by_display_name(display_name)
            control["description"].setText(method.short_description)
            saved = dict(getattr(transition, "parameters", {}) or {})

            definitions = method.parameter_definitions()
            if not definitions:
                label = QLabel("No numeric parameters for this merge method.")
                label.setProperty("role", "subtle")
                layout.addWidget(label, 0, 0, 1, 2)
                return

            row_layout = None
            for index, parameter in enumerate(definitions):
                if index % MERGE_PARAMS_PER_ROW == 0:
                    if index > 0:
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
                param_box.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
                param_layout = QVBoxLayout(param_box)
                param_layout.setContentsMargins(0, 0, 0, 0)
                param_layout.setSpacing(1)
                tooltip = self._parameter_tooltip(parameter)

                label = QLabel(self._compact_param_label(parameter.key, parameter.label))
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setFixedHeight(16)
                label.setToolTip(tooltip)
                param_layout.addWidget(label)

                range_label = QLabel(self._parameter_range_text(parameter))
                range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                range_label.setProperty("role", "subtle")
                range_label.setFixedHeight(12)
                range_label.setToolTip(tooltip)
                param_layout.addWidget(range_label)

                value = saved.get(parameter.key, parameter.default)
                if parameter.kind == "choice":
                    widget = _LightPopupComboBox()
                    widget.addItems(list(parameter.options))
                    widget.setCurrentText(str(value))
                    self._apply_ald_combo_style(widget, MERGE_CHOICE_WIDTH)
                else:
                    widget = QDoubleSpinBox()
                    widget.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
                    widget.setStyleSheet(self._spin_style())
                    widget.setFixedWidth(MERGE_INPUT_WIDTH)
                    widget.setDecimals(0 if parameter.kind == "int" else min(max(int(parameter.decimals), 0), 2))
                    widget.setRange(
                        float(parameter.minimum if parameter.minimum is not None else -9999.0),
                        float(parameter.maximum if parameter.maximum is not None else 9999.0),
                    )
                    step = 1.0 if parameter.kind == "int" else 0.01
                    if parameter.maximum is not None and parameter.minimum is not None:
                        span = abs(float(parameter.maximum) - float(parameter.minimum))
                        step = max(0.001, span / 100.0)
                    widget.setSingleStep(step)
                    widget.setValue(float(value))
                widget.setToolTip(tooltip)
                widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
                if not isinstance(widget, QComboBox):
                    widget.setMinimumHeight(22)
                    widget.setMaximumHeight(22)
                param_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
                if parameter.unit:
                    unit = QLabel(parameter.unit)
                    unit.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    unit.setProperty("role", "subtle")
                    unit.setFixedHeight(12)
                    unit.setToolTip(tooltip)
                    param_layout.addWidget(unit)
                else:
                    spacer = QLabel("")
                    spacer.setFixedHeight(12)
                    param_layout.addWidget(spacer)
                if row_layout is not None:
                    row_layout.addWidget(param_box)
                control["params"][parameter.key] = widget

        @staticmethod
        def _parameter_tooltip(parameter) -> str:
            descriptions = {
                "blend_width": "Geçiş bölgesinin genişliğini ayarlar. Büyük değer iki yapı arasındaki karışımı daha uzun ve yumuşak yapar.",
                "center_shift": "Geçiş merkezini sol veya sağ bölgeye kaydırır. Negatif değer geçişi ilk region tarafına, pozitif değer ikinci region tarafına taşır.",
                "profile_power": "Geçiş eğrisinin sertliğini ayarlar. Büyük değer geçiş profilini daha belirgin hale getirir.",
                "smoothness": "Boolean merge yumuşaklığını ayarlar. Büyük değer kesişim bölgesini daha yumuşak yapar.",
                "blend_strength": "Karışım etkisinin gücünü ayarlar. 0 etkiyi azaltır, 1 tam geçiş uygular.",
                "center_x": "Lokal geçiş merkezinin X konumunu normalize eksende belirler.",
                "center_y": "Lokal geçiş merkezinin Y konumunu normalize eksende belirler.",
                "center_z": "Lokal geçiş merkezinin Z konumunu normalize eksende belirler.",
                "sigma": "Lokal geçişin yayılımını ayarlar. Büyük değer etki alanını genişletir.",
                "strength": "Lokal geçişin toplam etkisini ayarlar.",
                "anisotropy_x": "Lokal geçiş yayılımını X yönünde ölçekler.",
                "anisotropy_y": "Lokal geçiş yayılımını Y yönünde ölçekler.",
                "anisotropy_z": "Lokal geçiş yayılımını Z yönünde ölçekler.",
                "periods": "Geçiş bölgesindeki dalga tekrar sayısını ayarlar.",
                "amplitude": "Periyodik geçiş dalgasının genliğini ayarlar.",
                "threshold": "Grading veya boolean eşik değerini ayarlar.",
                "start_scale": "Geçiş başlangıcındaki ölçek/density etkisini ayarlar.",
                "end_scale": "Geçiş sonundaki ölçek/density etkisini ayarlar.",
            }
            details = descriptions.get(parameter.key, parameter.tooltip or "")
            range_text = RegionDesignerMergeMixin._parameter_range_text(parameter)
            pieces = [parameter.label]
            if range_text:
                pieces.append(f"Aralık: {range_text}")
            if details:
                pieces.append(details)
            return "\n".join(pieces)

        @staticmethod
        def _parameter_range_text(parameter) -> str:
            if parameter.kind == "choice":
                return ""
            minimum = getattr(parameter, "minimum", None)
            maximum = getattr(parameter, "maximum", None)
            if minimum is None and maximum is None:
                return ""
            left = "-inf" if minimum is None else RegionDesignerMergeMixin._format_bound(minimum)
            right = "inf" if maximum is None else RegionDesignerMergeMixin._format_bound(maximum)
            return f"{left}-{right}"

        @staticmethod
        def _format_bound(value) -> str:
            try:
                numeric = float(value)
            except Exception:
                return str(value)
            if numeric.is_integer():
                return str(int(numeric))
            return f"{numeric:g}"

        @staticmethod
        def _compact_param_label(key: str, label: str) -> str:
            mapping = {
                "blend_width": "Blend W.",
                "center_shift": "Shift",
                "profile_power": "Profile",
                "smoothness": "Smooth",
                "blend_strength": "Strength",
                "grading_width": "Grade W.",
                "start_scale": "Start",
                "end_scale": "End",
                "center_x": "Center X",
                "center_y": "Center Y",
                "center_z": "Center Z",
                "sigma": "Sigma",
                "smoothing_k": "S. Fact.",
                "operator_type": "Operator",
                "sharpness": "Sharp.",
                "boundary_emphasis": "B.Emph.",
                "anisotropy_x": "Aniso X",
                "anisotropy_y": "Aniso Y",
                "anisotropy_z": "Aniso Z",
            }
            return mapping.get(key, label)
