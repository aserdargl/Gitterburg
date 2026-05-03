import copy
import json
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QLocale, QPointF, QRectF, Qt, QProcess, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QDoubleValidator, QIcon, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QGridLayout, QGroupBox, QHBoxLayout,
    QApplication, QLabel, QLineEdit, QPushButton, QPlainTextEdit, QSizePolicy,
    QVBoxLayout, QWidget, QFrame, QFileDialog, QDoubleSpinBox,
    QScrollArea, QDialog, QDialogButtonBox, QGraphicsEllipseItem,
    QGraphicsItem, QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene,
    QGraphicsSimpleTextItem, QGraphicsView, QMenu, QMessageBox
)

from constants import (
    C_BTN_GREEN, C_BTN_BEIGE, C_BTN_RED, C_BTN_BLUE, C_BG_SOFT, C_BORDER,
    TPMS_ITEMS, AXES_ITEMS, AUXETIC_ITEMS, POROUS_ITEMS, LATTICE_ITEMS,
    LATTICE_STRUT_ITEMS, LATTICE_SHEET_ITEMS,
)
from core.libraries import extract_equation_parameters, get_lattice_equation, parse_custom_parameters
from localization import MODE_SUBTITLES, PAGE_TITLES, UI_LABELS
from mode_catalog import FUSION_GROUPS, FUSION_METHOD_DEFAULTS, FUSION_PLACEHOLDER_MODES
from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.merge_methods import (
    get_merge_method,
    merge_method_by_display_name,
    merge_method_options,
)
from services.export_stl import export_binary_stl
from services.region_project import (
    DEFAULT_STRUCTURE_BY_FAMILY,
    RegionProject,
    TransitionRecipe,
    create_project_from_stl_paths,
    generate_region_model,
    generate_region_project,
    load_generated_model_npz,
    mesh_region_diagnostics,
    region_project_to_dict,
    replace_region_in_project_model,
    split_region_recipe,
    SOLIDWORKS_BOUNDARY_PADDING_MM,
)
from .custom_widgets import _ChoiceButtonGroup, _DragScrollArea, _DragScrollPlainTextEdit, _EditableLabel, _NoScrollComboBox, _NoScrollSlider
from .custom_pages import CustomPageMixin
from .fusion_pages import (
    collect_sequential_merge_parameters as _collect_sequential_merge_parameters_helper,
    create_sequential_merge_page as _create_sequential_merge_page_helper,
    capture_sequential_state as _capture_sequential_state_helper,
    hybrid_structure_items as _hybrid_structure_items_helper,
    make_merge_card as _make_merge_card_helper,
    make_structure_card as _make_structure_card_helper,
    on_sequential_apply as _on_sequential_apply_helper,
    rebuild_sequential_live_controls as _rebuild_sequential_live_controls_helper,
    rebuild_sequential_regions as _rebuild_sequential_regions_helper,
    refresh_sequential_merge_labels as _refresh_sequential_merge_labels_helper,
    refresh_sequential_ui as _refresh_sequential_ui_helper,
    sequential_equation_text as _sequential_equation_text_helper,
    sequential_mode_state as _sequential_mode_state_helper,
    sequential_structure_defaults as _sequential_structure_defaults_helper,
)
from .plate_pages import create_plate_page as _create_plate_page_helper, plate_equation_text as _plate_equation_text_helper
from .porous_pages import PorousPageMixin
from .region_designer_dialog import (
    ALD_FIELD_BORDER,
    C_BG_PANEL,
    MERGE_CHOICE_WIDTH,
    MERGE_INPUT_WIDTH,
    MERGE_METHOD_WIDTH,
    MERGE_PARAMS_PER_ROW,
    REGION_COLORS,
    REGION_INNER_GAP,
    TABLE_FAMILY_WIDTH,
    TABLE_STRUCTURE_WIDTH,
    RegionDesignerDialog,
    _LightPopupComboBox,
)

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value


class _RegionProjectGenerationWorker(QObject):
    finished = Signal(object, bool)
    failed = Signal(str)

    def __init__(self, project: RegionProject, preview: bool):
        super().__init__()
        self.project = project
        self.preview = preview

    def run(self) -> None:
        try:
            self.finished.emit(generate_region_project(self.project, preview=self.preview), self.preview)
        except Exception as exc:
            self.failed.emit(f"{exc}\n{traceback.format_exc()}")


class _RegionOpacityCloser(QObject):
    def __init__(self, button: QPushButton, panel: QWidget):
        super().__init__(panel)
        self.button = button
        self.panel = panel

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.MouseButtonPress or not self.panel.isVisible():
            return False
        widget = QApplication.widgetAt(event.globalPosition().toPoint())
        current = widget
        while current is not None:
            if current in {self.panel, self.button}:
                return False
            current = current.parentWidget()
        self.panel.hide()
        self.button.show()
        self.button.setChecked(False)
        return False


class _RegionContactNode(QGraphicsEllipseItem):
    def __init__(self, builder, index: int, name: str, color: str, transparent: bool = False, hidden: bool = False, invisibility: int = 0):
        super().__init__(0, 0, 45, 45)
        self.builder = builder
        self.region_index = index
        self.region_name = name
        self.setBrush(QBrush(QColor(color)))
        self.setPen(QPen(QColor("#203040"), 1.4))
        if invisibility <= 0:
            invisibility = 100 if hidden else (70 if transparent else 0)
        self.setOpacity(max(0.0, min(1.0, (100.0 - float(invisibility)) / 100.0)))
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        label = QGraphicsSimpleTextItem(name, self)
        label.setBrush(QBrush(QColor("#FFFFFF")))
        bounds = label.boundingRect()
        label.setPos((45 - bounds.width()) * 0.5, (45 - bounds.height()) * 0.5 - 1)
        self._drag_start_pos = QPointF(0, 0)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.builder._region_contact_graph_update_edges()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self._drag_start_pos = QPointF(self.pos())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.builder._region_contact_node_released(self, QPointF(self._drag_start_pos))


class _RegionMergeLabel(QGraphicsRectItem):
    def __init__(self, builder, index: int):
        super().__init__(0, 0, 36, 22)
        self.builder = builder
        self.merge_index = index
        self.setBrush(QBrush(QColor("#1F4F82")))
        self.setPen(QPen(QColor("#17385C"), 1.0))
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        text = QGraphicsSimpleTextItem(f"M{index + 1}", self)
        text.setBrush(QBrush(QColor("#FFFFFF")))
        text.setPos(8, 3)
        self._press_scene_pos = QPointF(0, 0)
        self._press_item_pos = QPointF(0, 0)
        self._dragged = False
        self._updating_position = False

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged and not self._updating_position:
            self.builder._region_contact_label_moved(self.merge_index, QPointF(self.pos()))
            self.builder._region_contact_graph_update_edges()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self._press_scene_pos = QPointF(event.scenePos())
        self._press_item_pos = QPointF(self.pos())
        self._dragged = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        delta = event.scenePos() - self._press_scene_pos
        if abs(delta.x()) > 3 or abs(delta.y()) > 3:
            self._dragged = True
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if not self._dragged:
            self.setPos(self._press_item_pos)
            self.builder._region_studio_open_merge_dialog(self.merge_index)
            event.accept()


class ModePageBuilder(PorousPageMixin, CustomPageMixin):
    def __init__(self, app):
        self.app = app

    def _input_button_font_px(self) -> int:
        return int(getattr(self.app, "input_button_font_size", 12))

    def _action_button_font_px(self) -> int:
        return int(getattr(self.app, "action_button_font_size", 12))

    def _input_text_font_px(self) -> int:
        return int(getattr(self.app, "input_text_font_size", 12))

    def _combo_width_px(self) -> int:
        return 108

    def _numeric_input_width_px(self) -> int:
        return 46

    def _combo_style(self) -> str:
        return self.app._global_dropdown_style()

    def _is_fusion_mode(self, mode: str) -> bool:
        return mode in FUSION_METHOD_DEFAULTS

    def _sequential_mode_prefix(self, mode: str) -> str:
        if mode == "Hybrid":
            return "hybrid"
        if self._is_fusion_mode(mode):
            slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in mode).strip("_")
            return f"fusion_{slug}"
        return mode.lower()

    def _default_merge_display_for_mode(self, mode: str) -> str:
        return FUSION_METHOD_DEFAULTS.get(mode, "Hermite Interpolation / Smoothstep")

    def _merge_method_short_label(self, display_name: str) -> str:
        short_labels = {
            "Linear Interpolation (Lerp)": "Linear",
            "Hermite Interpolation / Smoothstep": "Sigmoid",
            "Gaussian Local Transition": "Radial",
            "Periodic Oscillatory Blend": "Periodic",
            "Polynomial Smooth Boolean / IQ Smooth Min": "IQ Min",
            "Thickness Grading / Threshold Grading": "Treshold",
            "R-Function Based Merge": "R Func",
            "Voxel Boolean Union": "Union",
            "Voxel Boolean Intersection": "Intersection",
            "Voxel Boolean Difference": "Difference",
            "Masking / Spatial Partitioning": "Masking",
        }
        return short_labels.get(display_name, display_name)

    def _selected_merge_display_name(self, combo) -> str:
        data = combo.currentData()
        if isinstance(data, str) and data:
            return data
        return combo.currentText()

    def _merge_method_button_style(self, active: bool) -> str:
        font_px = int(getattr(self.app, "merge_button_font_size", 11))
        if active:
            return (
                f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; "
                f"border-radius: 7px; border: 1px solid rgba(0,0,0,0.10); padding: 1px 3px; font-size: {font_px}px; }}"
            )
        return (
            "QPushButton { background: #FFFFFF; color: #4A4030; font-weight: 600; "
            f"border-radius: 7px; border: 1px solid #D2C7AE; padding: 1px 3px; font-size: {font_px}px; }}"
            "QPushButton:hover { background: #F6F2E7; border: 1px solid #A99668; }"
        )

    def _merge_group_button_style(self, active: bool) -> str:
        font_px = int(getattr(self.app, "merge_button_font_size", 11))
        if active:
            return (
                "QPushButton { background: rgba(78,53,106,0.92); color: white; font-weight: 700; "
                f"border-radius: 8px; border: 1px solid rgba(58,38,82,0.20); padding: 1px 3px; font-size: {font_px}px; }}"
            )
        return (
            "QPushButton { background: rgba(255,255,255,0.86); color: #5D4A71; font-weight: 700; "
            f"border-radius: 8px; border: 1px solid rgba(104,84,128,0.20); padding: 1px 3px; font-size: {font_px}px; }}"
            "QPushButton:hover { background: #F4EFFA; border: 1px solid rgba(104,84,128,0.40); }"
        )

    def _merge_method_unavailable_style(self) -> str:
        font_px = int(getattr(self.app, "merge_button_font_size", 11))
        return (
            "QPushButton { background: #F3F0EA; color: #9B9285; font-weight: 600; "
            f"border-radius: 7px; border: 1px solid #DDD4C7; padding: 1px 3px; font-size: {font_px}px; }}"
        )

    def _create_sandwich_row(self, mode: str, default_thickness: float = 1.0) -> QWidget:
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        toggle = QPushButton("Sandwich")
        toggle.setCheckable(True)
        toggle.setFixedSize(82, 24)
        toggle.setStyleSheet(self._merge_method_button_style(False))

        label = QLabel("Panel Thickness")
        label.setMinimumWidth(92)
        label.setMaximumWidth(92)
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        field = QLineEdit(str(default_thickness))
        field.setAlignment(Qt.AlignLeft)
        validator = QDoubleValidator(0.01, 99999.9, 3)
        validator.setLocale(QLocale(QLocale.C))
        field.setValidator(validator)
        field.setMinimumWidth(self._numeric_input_width_px())
        field.setMaximumWidth(self._numeric_input_width_px())
        field.setEnabled(False)

        unit = QLabel("mm")
        unit.setEnabled(False)

        def _sync_sandwich_state(checked: bool) -> None:
            active = bool(checked)
            toggle.setStyleSheet(self._merge_method_button_style(active))
            field.setEnabled(active)
            unit.setEnabled(active)

        toggle.toggled.connect(_sync_sandwich_state)
        _sync_sandwich_state(False)

        row.addWidget(toggle)
        row.addSpacing(8)
        row.addWidget(label)
        row.addWidget(field)
        row.addWidget(unit)
        row.addStretch()

        toggle_key = f"{mode}_sandwich_en"
        thickness_key = f"{mode}_sandwich_thk"
        self.app.inputs[toggle_key] = toggle
        self.app.inputs[thickness_key] = field
        self.app.input_meta[toggle_key] = {
            "label": None,
            "unit": None,
            "base_text": "Sandwich",
            "row": row_widget,
        }
        self.app.input_meta[thickness_key] = {
            "label": label,
            "unit": unit,
            "base_text": "Panel Thickness",
            "row": row_widget,
        }
        return row_widget

    def _fusion_method_specs(self) -> dict[str, list[dict[str, object]]]:
        specs: dict[str, list[dict[str, object]]] = {}
        compact_mode_labels = {
            "Linear": "Linear",
            "Sigmoid": "Sigmoid",
            "Radial": "Radial",
            "Periodic": "Periodic",
            "IQ Smooth Min": "IQ Min",
            "Threshold Grading": "Treshold",
            "R-Function": "R Func",
            "Union": "Union",
            "Intersection": "Intersection",
            "Difference": "Difference",
            "Masking / Spatial Partitioning": "Masking",
        }
        for group_name, modes in FUSION_GROUPS.items():
            group_specs: list[dict[str, object]] = []
            for mode_name in modes:
                display_name = FUSION_METHOD_DEFAULTS.get(mode_name)
                group_specs.append({
                    "mode_name": mode_name,
                    "label": compact_mode_labels.get(mode_name, mode_name),
                    "display_name": display_name,
                    "enabled": display_name is not None,
                })
            specs[group_name] = group_specs
        return specs

    def _fusion_group_for_display_name(self, display_name: str) -> str:
        for group_name, specs in self._fusion_method_specs().items():
            for spec in specs:
                if spec.get("display_name") == display_name:
                    return group_name
        return "Mathematical Blending"

    def _format_slider_value(self, value: float, integer: bool) -> str:
        if integer:
            return str(int(round(value)))
        text = f"{value:.2f}"
        return text.rstrip("0").rstrip(".")


    def _slider_spec_for_input(self, key: str):
        meta = self.app.input_meta.get(key, {})
        base_text = str(meta.get("base_text", key)).lower()
        unit = ""
        unit_widget = meta.get("unit")
        if unit_widget is not None:
            unit = unit_widget.text().strip().lower()

        integer = any(token in key.lower() for token in ["seed", "count", "grid_size", "tile_size", "mesh", "iterations", "num_pores"])
        if "random_seed" in key.lower():
            return 0, 9999, 1, True
        if "mesh" in key.lower():
            return 8, 80, 1, True
        if "iteration" in key.lower():
            return 1, 240, 1, True
        if "seed_count" in key.lower():
            return 4, 128, 1, True
        if "grid_tile_count" in key.lower():
            return 2, 12, 1, True
        if "tile_size" in key.lower():
            return 2, 18, 1, True
        if "grid_size" in key.lower():
            return 8, 80, 1, True
        if "num_pores" in key.lower():
            return 1, 160, 1, True
        if "target_porosity" in key.lower():
            return 5, 95, 1, True
        if "density" in key.lower() or "porosity" in key.lower():
            return 5.0, 95.0, 100, False
        if "threshold" in key.lower() or "bias" in key.lower():
            return -1.0, 1.0, 100, False
        if "feed" in key.lower() or "kill" in key.lower():
            return 0.001, 0.12, 1000, False
        if key.lower() in {"du", "dv", "mobility", "epsilon"}:
            return 0.01, 3.0, 100, False
        if "time_step" in key.lower():
            return 0.01, 2.0, 100, False
        if "noise" in key.lower():
            return 0.0, 0.35, 1000, False
        if "sigma" in key.lower() or "correlation_length" in key.lower() or "target_pore_size" in key.lower():
            return 0.1, 10.0, 100, False
        if "radius" in key.lower():
            return 0.2, 20.0, 100, False
        if "length" in base_text or "width" in base_text or "height" in base_text:
            return 1.0, 40.0, 100, False
        if unit == "mm":
            return 0.1, 20.0, 100, False
        if unit == "%":
            return 5.0, 95.0, 100, False
        return (1, 120, 1, True) if integer else (0.0, 10.0, 100, False)

    def _add_live_slider_panel(self, layout, mode: str, slider_keys: list[str], live_widgets: list[QWidget]):
        live_group = self._make_group("3D Live")
        live_layout = live_group.layout()
        live_toggle = QCheckBox("3D Live")
        self.app.inputs[f"{mode}_live_preview"] = live_toggle
        live_layout.addWidget(live_toggle)

        controls_container = QWidget()
        controls_layout = QVBoxLayout(controls_container)
        controls_layout.setContentsMargins(0, 4, 0, 0)
        controls_layout.setSpacing(6)
        live_layout.addWidget(controls_container)

        sliders_group = QGroupBox("Parameter Sliders")
        sliders_layout = QVBoxLayout()
        sliders_layout.setSpacing(4)
        sliders_group.setLayout(sliders_layout)
        controls_layout.addWidget(sliders_group)

        dimensions_group = QGroupBox(PAGE_TITLES["EN"]["dimensions"])
        dimensions_layout = QVBoxLayout()
        dimensions_layout.setSpacing(4)
        dimensions_group.setLayout(dimensions_layout)
        controls_layout.addWidget(dimensions_group)

        dimension_suffixes = ("_lx", "_ly", "_lz")
        trailing_parameter_suffixes = ("_radius", "_mesh")

        ordered_keys = [
            key for key in slider_keys
            if not key.endswith(dimension_suffixes) and not key.endswith(trailing_parameter_suffixes)
        ]
        ordered_keys.extend([key for key in slider_keys if key.endswith(trailing_parameter_suffixes)])
        ordered_keys.extend([key for key in slider_keys if key.endswith(dimension_suffixes)])

        parameter_slider_count = 0
        dimension_slider_count = 0
        for key in ordered_keys:
            if key not in self.app.inputs or not isinstance(self.app.inputs[key], QLineEdit):
                continue
            minimum, maximum, scale, integer = self._slider_spec_for_input(key)
            label_text = self.app.input_meta.get(key, {}).get("base_text", key)
            target_layout = dimensions_layout if key.endswith(dimension_suffixes) else sliders_layout
            self._add_bound_slider(target_layout, key, label_text, minimum, maximum, scale, mode, integer=integer)
            if key.endswith(dimension_suffixes):
                dimension_slider_count += 1
            else:
                parameter_slider_count += 1

        sliders_group.setVisible(parameter_slider_count > 0)
        dimensions_group.setVisible(dimension_slider_count > 0)
        controls_container.setVisible(False)

        def _toggle_live_controls(checked: bool):
            controls_container.setVisible(
                checked and (parameter_slider_count > 0 or dimension_slider_count > 0)
            )

        live_toggle.toggled.connect(_toggle_live_controls)

        for widget in [live_toggle, *live_widgets]:
            if widget is not None:
                self.app.register_live_preview_widget(widget, mode)

        return live_group, live_toggle, controls_layout

    def _family_for_mode(self, mode):
        if mode == "Auxetic":
            return "auxetic"
        if self.app.current_main_tab == "lattice" and mode in {"Normal", "Gradient", "Hybrid", "Anisotropic", "Graded", "Shift", "Hierarchic"}:
            return "lattice"
        if self.app.current_main_tab == "auxetic" and mode in {"Gradient", "Hybrid", "Anisotropic", "Graded", "Shift", "Hierarchic"}:
            return "auxetic"
        return "tpms"

    def _items_for_mode(self, mode):
        family = self._family_for_mode(mode)
        if family == "auxetic":
            return AUXETIC_ITEMS
        if family == "lattice":
            return self._lattice_items_for_variant()
        return TPMS_ITEMS

    def _lattice_items_for_variant(self):
        variant = getattr(self.app, "lattice_variant", "Strut")
        return LATTICE_SHEET_ITEMS if variant == "Sheet" else LATTICE_STRUT_ITEMS

    def _hierarchic_secondary_items(self):
        family_widget = self.app.inputs.get("hi_family2")
        family_key = self._family_key_from_text(family_widget.currentText()) if family_widget is not None else self._family_for_mode("Hierarchic")
        if family_key != "lattice":
            return self._fusion_items_for_family(family_key)
        variant_widget = self.app.inputs.get("hi_variant2")
        variant = variant_widget.currentText() if variant_widget is not None else "Strut"
        return LATTICE_SHEET_ITEMS if variant == "Sheet" else LATTICE_STRUT_ITEMS

    def _family_key_from_text(self, text: str) -> str:
        normalized = (text or "").strip().lower()
        if normalized == "auxetic":
            return "auxetic"
        if normalized == "lattice":
            return "lattice"
        if normalized == "porous":
            return "porous"
        return "tpms"

    def _family_label_from_key(self, family: str) -> str:
        if family == "auxetic":
            return "Auxetic"
        if family == "lattice":
            return "Lattice"
        if family == "porous":
            return "Porous"
        return "TPMS"

    def _coordinate_system_for_mode(self, mode):
        if mode == "Gradient":
            return getattr(self.app, "_gradient_coord_system", "cartesian")
        return getattr(self.app, "coordinate_systems", {}).get(mode, "cartesian")

    def _twist_axes_for_system(self, system):
        if system == "cylindrical":
            return [("radial", "Twist Radial"), ("axial", "Twist Axial"), ("angular", "Twist Angular")]
        if system == "spherical":
            return [("radial", "Twist Radial"), ("polar", "Twist Polar"), ("azimuth", "Twist Azimuth")]
        return [("x", "Twist X"), ("y", "Twist Y"), ("z", "Twist Z")]

    def _make_scroll_page(self):
        scroll = _DragScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        scroll.setWidget(container)
        return scroll, container, layout

    def _add_lattice_variant_selector(self, layout, mode):
        if self._family_for_mode(mode) != "lattice":
            return

        type_meta = self.app.input_meta.get(f"{mode}_type", {})
        row_widget = type_meta.get("row")
        if row_widget is None:
            return
        row = row_widget.layout()
        if row is None:
            return

        button_wrap = QWidget()
        button_row = QHBoxLayout(button_wrap)
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.setSpacing(4)
        strut_btn = QPushButton("Strut")
        sheet_btn = QPushButton("Sheet")
        for btn in (strut_btn, sheet_btn):
            btn.setCheckable(True)
            btn.setFixedSize(58, 28)
        current_variant = getattr(self.app, "lattice_variant", "Strut")
        strut_btn.setChecked(current_variant == "Strut")
        sheet_btn.setChecked(current_variant == "Sheet")

        def _apply_variant_button_styles():
            font_px = self._input_button_font_px()
            active_style = (
                f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; "
                f"border-radius: 6px; border: 1px solid rgba(0,0,0,0.10); font-size: {font_px}px; padding: 0 3px; }}"
            )
            idle_style = (
                "QPushButton { background: #FFFFFF; color: #3A3424; font-weight: 600; "
                f"border-radius: 6px; border: 1px solid #CDBE90; font-size: {font_px}px; padding: 0 3px; }}"
                "QPushButton:hover { border: 1px solid #9A8754; background: #F8F3E3; }"
            )
            strut_btn.setStyleSheet(active_style if strut_btn.isChecked() else idle_style)
            sheet_btn.setStyleSheet(active_style if sheet_btn.isChecked() else idle_style)

        def _set_variant(variant: str):
            self.app.lattice_variant = variant
            strut_btn.setChecked(variant == "Strut")
            sheet_btn.setChecked(variant == "Sheet")
            _apply_variant_button_styles()
            self.refresh_lattice_family_ui()

        strut_btn.clicked.connect(lambda: _set_variant("Strut"))
        sheet_btn.clicked.connect(lambda: _set_variant("Sheet"))
        _apply_variant_button_styles()

        button_row.addWidget(strut_btn)
        button_row.addWidget(sheet_btn)
        button_row.addStretch()

        self.app.inputs[f"{mode}_lattice_variant"] = strut_btn
        self.app.input_meta[f"{mode}_lattice_variant"] = {
            "label": type_meta.get("label"),
            "unit": None,
            "base_text": "Lattice Form",
            "row": button_wrap,
        }
        if not hasattr(self.app, "lattice_variant_buttons"):
            self.app.lattice_variant_buttons = {}
        self.app.lattice_variant_buttons[mode] = {
            "strut": strut_btn,
            "sheet": sheet_btn,
            "apply_styles": _apply_variant_button_styles,
            "container": button_wrap,
        }

    def _attach_mode_equation_toggle(self, mode: str) -> QPushButton | None:
        variant_buttons = getattr(self.app, "lattice_variant_buttons", {}).get(mode)
        if variant_buttons is not None:
            type_meta = self.app.input_meta.get(f"{mode}_type", {})
            row_widget = type_meta.get("row")
            if row_widget is None:
                return None
            row = row_widget.layout()
            if row is None:
                return None
            button = QPushButton(UI_LABELS["EN"].get("equation_toggle", "Equation"))
            button.setCheckable(True)
            button.setFixedSize(74, 28)
            button.setStyleSheet(self._merge_method_button_style(False))
            row.insertWidget(max(0, row.count() - 2), button)
            return button
        type_meta = self.app.input_meta.get(f"{mode}_type", {})
        row_widget = type_meta.get("row")
        if row_widget is None:
            return None
        row = row_widget.layout()
        if row is None:
            return None
        button = QPushButton(UI_LABELS["EN"].get("equation_toggle", "Equation"))
        button.setCheckable(True)
        button.setFixedSize(74, 28)
        button.setStyleSheet(self._merge_method_button_style(False))
        row.insertWidget(max(0, row.count() - 2), button)
        return button

    def _attach_lattice_variant_buttons_to_row(self, mode: str, row_widget) -> None:
        variant_buttons = getattr(self.app, "lattice_variant_buttons", {}).get(mode)
        if variant_buttons is None or row_widget is None:
            return
        row = row_widget.layout()
        if row is None:
            return
        container = variant_buttons.get("container")
        if container is None:
            return
        container.show()
        row.insertWidget(max(0, row.count() - 1), container)

    def _add_hierarchic_secondary_variant_selector(self, layout):
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        label = QLabel("Secondary Form")
        label.setMinimumWidth(108)
        button_wrap = QWidget()
        button_row = QHBoxLayout(button_wrap)
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.setSpacing(4)
        strut_btn = QPushButton("Strut")
        sheet_btn = QPushButton("Sheet")
        for btn in (strut_btn, sheet_btn):
            btn.setCheckable(True)
            btn.setFixedSize(58, 28)

        variant_combo = QComboBox()
        variant_combo.addItems(["Strut", "Sheet"])
        variant_combo.setMinimumWidth(self._combo_width_px())
        variant_combo.setMaximumWidth(self._combo_width_px())
        variant_combo.setStyleSheet(self._combo_style())
        variant_combo.setVisible(False)
        current_variant = "Strut"
        strut_btn.setChecked(True)

        def _apply_variant_button_styles():
            font_px = self._input_button_font_px()
            active_style = (
                f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; "
                f"border-radius: 6px; border: 1px solid rgba(0,0,0,0.10); font-size: {font_px}px; padding: 0 3px; }}"
            )
            idle_style = (
                "QPushButton { background: #FFFFFF; color: #3A3424; font-weight: 600; "
                f"border-radius: 6px; border: 1px solid #CDBE90; font-size: {font_px}px; padding: 0 3px; }}"
                "QPushButton:hover { border: 1px solid #9A8754; background: #F8F3E3; }"
            )
            strut_btn.setStyleSheet(active_style if strut_btn.isChecked() else idle_style)
            sheet_btn.setStyleSheet(active_style if sheet_btn.isChecked() else idle_style)

        def _set_variant(variant: str):
            variant_combo.blockSignals(True)
            variant_combo.setCurrentText(variant)
            variant_combo.blockSignals(False)
            strut_btn.setChecked(variant == "Strut")
            sheet_btn.setChecked(variant == "Sheet")
            _apply_variant_button_styles()
            secondary_combo = self.app.inputs.get("hi_type2")
            if secondary_combo is not None:
                self._replace_combo_items(secondary_combo, self._hierarchic_secondary_items())

        strut_btn.clicked.connect(lambda: _set_variant("Strut"))
        sheet_btn.clicked.connect(lambda: _set_variant("Sheet"))
        variant_combo.currentTextChanged.connect(_set_variant)
        _set_variant(current_variant)

        button_row.addWidget(strut_btn)
        button_row.addWidget(sheet_btn)

        self.app.inputs["hi_variant2"] = variant_combo
        self.app.input_meta["hi_variant2"] = {
            "label": label,
            "unit": None,
            "base_text": "Secondary Form",
            "row": row_widget,
        }
        self.app.hierarchic_secondary_variant_buttons = {
            "strut": strut_btn,
            "sheet": sheet_btn,
            "apply_styles": _apply_variant_button_styles,
        }

        row.addWidget(label)
        row.addWidget(button_wrap)
        row.addWidget(QLabel(""))
        row.addStretch()
        layout.addWidget(row_widget)

    def _build_unit_cell_group(self, mode, keys):
        rows = [self.app.input_meta[key]["row"] for key in keys if key in self.app.input_meta]
        if not rows:
            return None
        group = self._make_group(PAGE_TITLES["EN"]["unit_cell"])
        for row in rows:
            for key in keys:
                meta = self.app.input_meta.get(key, {})
                if meta.get("label") is not None:
                    meta["label"].show()
                if meta.get("unit") is not None:
                    meta["unit"].show()
                editor = self.app.inputs.get(key)
                if editor is not None:
                    editor.setAlignment(Qt.AlignLeft)
                    editor.setMinimumWidth(self._numeric_input_width_px())
                    editor.setMaximumWidth(self._numeric_input_width_px())
                    editor.setMinimumHeight(20)
                    editor.setMaximumHeight(20)
            group.layout().addWidget(row)
        return group

    def _update_twist_ui_for_mode(self, mode):
        controls = getattr(self.app, "twist_controls", {}).get(mode)
        if not controls:
            return
        is_tr = self.app.current_language == "TR"
        label_sets = {
            "EN": {
                "Twist X": "Twist X",
                "Twist Y": "Twist Y",
                "Twist Z": "Twist Z",
                "Twist Radial": "Twist Radial",
                "Twist Axial": "Twist Axial",
                "Twist Angular": "Twist Angular",
                "Twist Polar": "Twist Polar",
                "Twist Azimuth": "Twist Azimuth",
            },
            "TR": {
                "Twist X": "Twist X",
                "Twist Y": "Twist Y",
                "Twist Z": "Twist Z",
                "Twist Radial": "Radyal Twist",
                "Twist Axial": "Eksenel Twist",
                "Twist Angular": "Acisal Twist",
                "Twist Polar": "Polar Twist",
                "Twist Azimuth": "Azimut Twist",
            },
        }
        controls["group"].setTitle("Twist Parametreleri" if is_tr else "Twist Parameters")
        controls["toggle"].setText("Twist")
        if "after_toggle" in controls:
            controls["after_toggle"].setText("Generated Twist" if not is_tr else "Generated Twist")
        for row, (_axis_key, label_key) in zip(controls["rows"], self._twist_axes_for_system(self._coordinate_system_for_mode(mode))):
            row["label"].setText(label_sets["TR" if is_tr else "EN"][label_key])

    def _add_twist_fields(self, mode):
        group = self._make_group(PAGE_TITLES["EN"]["twist"])
        toggles_row = QWidget()
        toggles_layout = QHBoxLayout(toggles_row)
        toggles_layout.setContentsMargins(0, 0, 0, 0)
        toggles_layout.setSpacing(14)
        toggle = QCheckBox("Twist")
        after_toggle = QCheckBox("Generated Twist")
        toggles_layout.addWidget(toggle)
        toggles_layout.addWidget(after_toggle)
        toggles_layout.addStretch()
        group.layout().addWidget(toggles_row)

        rows = []
        for index in range(3):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(1)
            label = QLabel(f"Twist {index + 1}")
            label.setMinimumWidth(108)
            field = QLineEdit("0")
            field.setAlignment(Qt.AlignLeft)
            validator = QDoubleValidator()
            validator.setLocale(QLocale(QLocale.C))
            field.setValidator(validator)
            field.setMinimumWidth(self._numeric_input_width_px())
            field.setMaximumWidth(self._numeric_input_width_px())
            field.setEnabled(False)
            unit = QLabel("deg")
            row.addWidget(label)
            row.addWidget(field)
            row.addWidget(unit)
            row.addStretch()
            group.layout().addWidget(row_widget)
            self.app.inputs[f"{mode}_twist_{index}"] = field
            self.app.input_meta[f"{mode}_twist_{index}"] = {
                "label": label,
                "unit": unit,
                "base_text": f"Twist {index + 1}",
                "row": row_widget,
            }
            rows.append({"label": label, "field": field, "unit": unit})

        self.app.inputs[f"{mode}_twist_enabled"] = toggle
        self.app.inputs[f"{mode}_twist_after_generated"] = after_toggle
        self.app.input_meta[f"{mode}_twist_enabled"] = {
            "label": None,
            "unit": None,
            "base_text": "Enable Twist",
            "row": None,
        }
        self.app.input_meta[f"{mode}_twist_after_generated"] = {
            "label": None,
            "unit": None,
            "base_text": "Twist After Generated",
            "row": None,
        }

        def _sync_twist_rows():
            enabled = toggle.isChecked() or after_toggle.isChecked()
            for row in rows:
                row["field"].setEnabled(enabled)

        toggle.toggled.connect(lambda _checked: _sync_twist_rows())
        after_toggle.toggled.connect(lambda _checked: _sync_twist_rows())
        _sync_twist_rows()
        if not hasattr(self.app, "twist_controls"):
            self.app.twist_controls = {}
        self.app.twist_controls[mode] = {"group": group, "toggle": toggle, "after_toggle": after_toggle, "rows": rows}
        self._update_twist_ui_for_mode(mode)
        return group

    def create_mode_page(self, mode):
        if mode == "Region Studio":
            return self._create_region_studio_page()
        if mode == "Contacts":
            return self._create_region_contacts_page()
        if self._is_fusion_mode(mode):
            return self._create_sequential_merge_page(mode)
        if mode in {"Waffle Slabs", "Folded Plate Structures", "Shell Structures"}:
            return self._create_plate_page(mode)
        if mode in ADVANCED_POROUS_MODES:
            return self._create_advanced_porous_page(mode)
        if mode in {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"}:
            return self._create_porous_page(mode)
        if mode in getattr(self.app, "placeholder_modes", set()):
            return self._create_placeholder_page(mode)
        if mode == "Custom Field":
            return self._create_custom_field_page()
        if mode == "Hybrid":
            return self._create_hybrid_page()
        scroll, _, layout = self._make_scroll_page()
        title = QLabel(self.app.mode_titles[mode])
        title.setProperty("role", "heading")
        subtitle = QLabel(self._subtitle_for_mode(mode))
        subtitle.setProperty("role", "subtle")
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(6)
        title_row.addWidget(title)
        self._add_coordinate_selector(title_row, mode)
        title_row.addStretch()
        layout.addLayout(title_row)
        layout.addWidget(subtitle)

        type_items = self._items_for_mode(mode)
        selector_row = QWidget()
        selector_layout = QVBoxLayout(selector_row)
        selector_layout.setContentsMargins(0, 0, 0, 0)
        selector_layout.setSpacing(4)
        self.add_input(selector_layout, f"{mode}_type", "Lattice", is_dropdown=True, combo_items=type_items, wide=196)
        if mode == "Graded":
            type_meta = self.app.input_meta.get(f"{mode}_type", {})
            if type_meta.get("label") is not None:
                type_meta["label"].hide()
            if type_meta.get("unit") is not None:
                type_meta["unit"].hide()
        self._add_lattice_variant_selector(selector_layout, mode)
        if mode == "Graded":
            variant_meta = self.app.input_meta.get(f"{mode}_lattice_variant", {})
            variant_container = variant_meta.get("row")
            if variant_container is not None:
                variant_container.hide()
        layout.addWidget(selector_row)

        parameters = self._make_group(PAGE_TITLES["EN"]["parameters"])
        parameters_layout = parameters.layout()
        self._add_mode_specific_fields(mode, parameters_layout)

        inline_unit_cell_keys = {
            "Normal": "Normal_cell",
            "Gradient": "g_cell",
            "Shift": "Shift_cell",
            "Auxetic": "Auxetic_cell",
        }
        inline_unit_cell_key = inline_unit_cell_keys.get(mode)
        if inline_unit_cell_key and inline_unit_cell_key in self.app.input_meta:
            selector_layout.addWidget(self.app.input_meta[inline_unit_cell_key]["row"])

        inline_density_keys = {
            "Normal": "Normal_dens",
            "Shift": "Shift_dens",
            "Auxetic": "Auxetic_dens",
        }
        inline_density_key = inline_density_keys.get(mode)
        if inline_density_key and inline_density_key in self.app.input_meta:
            selector_layout.addWidget(self.app.input_meta[inline_density_key]["row"])

        variant_target_row = None
        for candidate_key in (inline_unit_cell_key, inline_density_key):
            if candidate_key and candidate_key in self.app.input_meta:
                variant_target_row = self.app.input_meta[candidate_key]["row"]
                break
        if variant_target_row is None and mode == "Graded":
            variant_target_row = self.app.input_meta.get(f"{mode}_type", {}).get("row")
        if variant_target_row is None and parameters_layout.count() > 0:
            first_item = parameters_layout.itemAt(0)
            if first_item is not None:
                variant_target_row = first_item.widget()
        self._attach_lattice_variant_buttons_to_row(mode, variant_target_row)

        sample = self._make_group(PAGE_TITLES["EN"]["dimensions"])
        sample_layout = sample.layout()
        self.add_input(sample_layout, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(sample_layout, f"{mode}_radius", "Radius", 1, "mm")
        self.add_input(sample_layout, f"{mode}_lx", "Sample Length (X)", 5, "mm")
        self.add_input(sample_layout, f"{mode}_ly", "Sample Width (Y)", 5, "mm")
        self.add_input(sample_layout, f"{mode}_lz", "Sample Height (Z)", 5, "mm")
        self.add_input(sample_layout, f"{mode}_mesh", "Mesh Density Points", 30, "")
        sample_layout.addWidget(self._create_sandwich_row(mode, default_thickness=1.0))
        boundary_widget = self.app.inputs[f"{mode}_bound"]
        boundary_widget.currentTextChanged.connect(lambda _, m=mode: self.app.update_radius_state(m))
        if mode in getattr(self.app, "coordinate_selector_buttons", {}):
            coord_note = QLabel("")
            coord_note.setWordWrap(True)
            coord_note.setVisible(False)
            coord_note.setStyleSheet(
                "QLabel { font-size: 10px; color: #6B4A00; background: #FFF8DC; "
                "border: 1px solid #D4AF37; border-radius: 4px; padding: 3px 7px; }"
            )
            if not hasattr(self.app, "_coord_notes"):
                self.app._coord_notes = {}
            self.app._coord_notes[mode] = coord_note
            if mode == "Gradient":
                self.app._gradient_coord_note = coord_note
            layout.addWidget(coord_note)
            boundary_widget.currentTextChanged.connect(lambda _, m=mode: self._update_coord_note(m))

        custom_key = f"{mode}_custom_enabled"
        custom_toggle = self._attach_mode_equation_toggle(mode)
        if custom_toggle is None:
            custom_toggle = QPushButton(UI_LABELS["EN"].get("equation_toggle", "Equation"))
            custom_toggle.setCheckable(True)
            custom_toggle.setFixedSize(74, 28)
            custom_toggle.setStyleSheet(self._merge_method_button_style(False))
        self.app.inputs[custom_key] = custom_toggle
        custom_group = self._make_group(PAGE_TITLES["EN"]["custom"])
        custom_group.setVisible(False)
        custom_layout = custom_group.layout()
        custom_editor = QPlainTextEdit()
        custom_editor.setPlaceholderText(UI_LABELS["EN"]["custom_placeholder"])
        custom_editor.setEnabled(False)
        custom_editor.setVisible(False)
        custom_editor.setMaximumHeight(92)
        
        def on_toggle(checked):
            custom_toggle.setStyleSheet(self._merge_method_button_style(bool(checked)))
            custom_editor.setEnabled(checked)
            custom_editor.setVisible(checked)
            custom_group.setVisible(checked)
            if checked:
                custom_editor.setStyleSheet("background-color: white;")
            else:
                custom_editor.setStyleSheet("")

        custom_toggle.toggled.connect(on_toggle)

        self.app.inputs[f"{mode}_custom_eq"] = custom_editor
        custom_layout.addWidget(custom_editor)

        unit_cell_keys = {
            "Normal": [],
            "Gradient": [],
            "Anisotropic": ["aniso_cx", "aniso_cy", "aniso_cz"],
            "Shift": [],
            "Auxetic": [],
            "Hierarchic": ["hi_c1", "hi_c2"],
        }.get(mode, [])
        unit_cell_group = self._build_unit_cell_group(mode, unit_cell_keys)
        if unit_cell_group is not None:
            layout.addWidget(unit_cell_group)
        if mode == "Gradient":
            layout.addWidget(sample)
        if parameters_layout.count() > 0:
            layout.addWidget(parameters)
        if mode != "Gradient":
            layout.addWidget(sample)
        if mode in getattr(self.app, "coordinate_selector_buttons", {}):
            layout.addWidget(coord_note)
        layout.addWidget(custom_group)
        twist_group = self._add_twist_fields(mode)
        twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
        generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
        if twist_toggle is not None:
            twist_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
        if generated_toggle is not None:
            generated_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
        layout.addWidget(twist_group)

        live_group = None
        live_toggle = None
        if mode == "Hierarchic":
            live_keys = [
                "hi_dens",
                "hi_c1",
                "hi_c2",
                "hi_blend",
                f"{mode}_radius",
                f"{mode}_mesh",
                f"{mode}_lx",
                f"{mode}_ly",
                f"{mode}_lz",
            ]
            live_widgets = [
                self.app.inputs[f"{mode}_type"],
                self.app.inputs["hi_family2"],
                self.app.inputs["hi_type2"],
                self.app.inputs["hi_variant2"],
                self.app.inputs[f"{mode}_bound"],
                self.app.inputs[f"{mode}_custom_enabled"],
                self.app.inputs[f"{mode}_custom_eq"],
            ]
            live_group, live_toggle, _live_controls_layout = self._add_live_slider_panel(layout, mode, live_keys, live_widgets)
            layout.addWidget(live_group)

        actions = self._make_group(PAGE_TITLES["EN"]["actions"])
        actions_grid = QGridLayout()
        actions_grid.setHorizontalSpacing(6)
        actions_grid.setVerticalSpacing(6)
        actions.layout().addLayout(actions_grid)
        generate_btn = self._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
        preview_btn = self._make_action_button(UI_LABELS["EN"]["preview"], C_BTN_BLUE)
        save_btn = self._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
        stop_btn = self._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
        generate_btn.clicked.connect(lambda _, m=mode: self.app.run_generator(m))
        preview_btn.clicked.connect(lambda _, m=mode: self.app.run_generator(m, preview=True))
        save_btn.clicked.connect(self.app.save_current_stl)
        stop_btn.clicked.connect(self.app.clear_current_model)
        actions_grid.addWidget(generate_btn, 0, 0)
        actions_grid.addWidget(preview_btn, 0, 1)
        actions_grid.addWidget(save_btn, 0, 2)
        actions_grid.addWidget(stop_btn, 0, 3)
        layout.addWidget(actions)

        equation_group, equation_box = self._create_equation_group()
        layout.addWidget(equation_group)
        self._bind_mode_equation(mode, equation_box)

        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "custom_toggle": custom_toggle,
            "custom_editor": custom_editor,
            "section_titles": {
                "custom": custom_group,
                "unit_cell": unit_cell_group,
                "parameters": parameters,
                "sample": sample,
                "twist": twist_group,
                "actions": actions,
                "live": live_group,
                "equation": equation_group,
            },
            "groups": [
                g for g in (
                    [unit_cell_group, sample, parameters, custom_group, twist_group, actions, live_group, equation_group]
                    if mode == "Gradient"
                    else [unit_cell_group, parameters, sample, custom_group, twist_group, actions, live_group, equation_group]
                ) if g is not None
            ],
            "equation_group": equation_group,
            "equation_box": equation_box,
            "live_toggle": live_toggle,
        }
        self.app.update_radius_state(mode)
        layout.addStretch()
        return scroll

    def _create_region_studio_page(self):
        scroll, _, layout = self._make_scroll_page()
        self.app.region_studio_project = RegionProject()
        self.app.region_studio_controls = []
        self.app.region_studio_merge_controls = []

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(5)
        title = QLabel("Region Studio")
        title.setProperty("role", "heading")
        header_row.addWidget(title)
        header_row.addSpacing(5)
        live_btn = QPushButton("3D Live")
        live_btn.setCheckable(True)
        live_btn.setFixedSize(80, 30)
        live_btn.setToolTip("Enable lightweight live 3D preview for CAD edits.")
        live_btn.toggled.connect(lambda checked, b=live_btn: self._region_studio_update_live_button(b, checked))
        self._region_studio_update_live_button(live_btn, False)
        self.app.inputs["Region Studio_live_preview"] = live_btn
        self.app.register_live_preview_widget(live_btn, "Region Studio")
        import_btn = self._region_studio_button("Import", C_BTN_GREEN, 80)
        clear_btn = self._region_studio_button("Clear", C_BTN_RED, 70)
        import_btn.clicked.connect(self._region_studio_import)
        clear_btn.clicked.connect(self._region_studio_clear)
        header_row.addWidget(live_btn)
        header_row.addWidget(import_btn)
        header_row.addWidget(clear_btn)
        header_row.addStretch(1)
        subtitle = QLabel(
            "Import geometry and auto-detect separate regions.\n"
            "Choose Solid, TPMS, Lattice, Porous or Auxetic per region."
        )
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)
        layout.addLayout(header_row)
        layout.addWidget(subtitle)
        self.app.region_studio_status = QLabel("No geometry imported.")
        self.app.region_studio_status.setProperty("role", "subtle")
        layout.addWidget(self.app.region_studio_status)

        if not hasattr(self.app, "region_card_alpha"):
            self.app.region_card_alpha = 62
        regions_group = self._make_group("")
        regions_layout = regions_group.layout()
        regions_header = QHBoxLayout()
        regions_header.setContentsMargins(0, 0, 0, 0)
        regions_header.setSpacing(5)
        regions_title = QLabel("Regions")
        regions_title.setStyleSheet("font-weight: 400; color: #000000;")
        opacity_btn = QPushButton("Opacity")
        opacity_btn.setCheckable(True)
        opacity_btn.setFixedSize(65, 25)
        opacity_btn.setToolTip("Adjust transparent region card background intensity.")
        opacity_btn.setStyleSheet(self._region_studio_opacity_button_style(False))
        opacity_value = QLabel(f"{int(self.app.region_card_alpha)}")
        opacity_value.setFixedWidth(25)
        opacity_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        opacity_value.setProperty("role", "subtle")
        opacity_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        opacity_slider.setRange(0, 120)
        opacity_slider.setValue(int(self.app.region_card_alpha))
        opacity_slider.setFixedSize(120, 20)
        opacity_panel = QWidget()
        opacity_panel.setFixedSize(150, 25)
        opacity_panel_layout = QHBoxLayout(opacity_panel)
        opacity_panel_layout.setContentsMargins(0, 0, 0, 0)
        opacity_panel_layout.setSpacing(5)
        opacity_panel_layout.addWidget(opacity_slider)
        opacity_panel_layout.addWidget(opacity_value)
        opacity_panel.hide()

        opacity_wrap = QWidget()
        opacity_wrap.setFixedSize(150, 25)
        opacity_wrap_layout = QHBoxLayout(opacity_wrap)
        opacity_wrap_layout.setContentsMargins(0, 0, 0, 0)
        opacity_wrap_layout.setSpacing(0)
        opacity_wrap_layout.addWidget(opacity_btn, 0, Qt.AlignmentFlag.AlignRight)
        opacity_wrap_layout.addWidget(opacity_panel, 0, Qt.AlignmentFlag.AlignRight)

        def show_opacity_slider(checked: bool) -> None:
            if checked:
                opacity_btn.hide()
                opacity_panel.show()
                opacity_slider.setFocus(Qt.FocusReason.MouseFocusReason)
                opacity_btn.setStyleSheet(self._region_studio_opacity_button_style(True))
            else:
                opacity_panel.hide()
                opacity_btn.show()
                opacity_btn.setStyleSheet(self._region_studio_opacity_button_style(False))

        opacity_btn.toggled.connect(show_opacity_slider)
        opacity_slider.valueChanged.connect(lambda value, v=opacity_value: self._region_studio_card_opacity_changed(value, v))
        opacity_filter = _RegionOpacityCloser(opacity_btn, opacity_panel)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(opacity_filter)
        self.app.region_opacity_filter = opacity_filter
        regions_header.addWidget(regions_title)
        regions_header.addStretch(1)
        regions_header.addWidget(opacity_wrap)
        regions_layout.addLayout(regions_header)
        self.app.region_studio_stack_scroll = QScrollArea()
        self.app.region_studio_stack_scroll.setWidgetResizable(True)
        self.app.region_studio_stack_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.app.region_studio_stack_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.app.region_studio_stack_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.app.region_studio_stack_scroll.setMinimumHeight(340)
        self.app.region_studio_stack_widget = QWidget()
        self.app.region_studio_stack_layout = QVBoxLayout(self.app.region_studio_stack_widget)
        self.app.region_studio_stack_layout.setContentsMargins(0, 0, 0, 0)
        self.app.region_studio_stack_layout.setSpacing(REGION_INNER_GAP)
        self.app.region_studio_stack_scroll.setWidget(self.app.region_studio_stack_widget)
        regions_layout.addWidget(self.app.region_studio_stack_scroll)
        layout.addWidget(regions_group)
        self._region_studio_refresh_table()

        layout.addStretch(1)
        return scroll

    def _region_studio_update_live_button(self, button: QPushButton, active: bool) -> None:
        color = C_BTN_GREEN if active else "#C7C2B1"
        text_color = "white" if active else "#5F5A4D"
        button.setText("3D Live ON" if active else "3D Live OFF")
        button.setStyleSheet(
            f"QPushButton {{ background: {color}; color: {text_color}; border: 1px solid {color}; "
            "border-radius: 7px; padding: 0px; font-weight: 700; font-size: 10px; }}"
            "QPushButton:pressed { padding: 0px; }"
        )

    def _region_studio_update_region_live_button(self, button: QPushButton, active: bool) -> None:
        color = C_BTN_GREEN if active else "#C7C2B1"
        text_color = "white" if active else "#5F5A4D"
        button.setText("Live")
        button.setStyleSheet(self._region_studio_local_action_button_style(color, text_color))

    def _region_studio_local_action_button_style(self, color: str, text_color: str = "white") -> str:
        font_px = self._action_button_font_px()
        return (
            f"QPushButton {{ background: {color}; color: {text_color}; border: 1px solid {color}; "
            f"border-radius: 3px; padding: 0px; font-weight: 700; font-size: {font_px}px; }}"
            "QPushButton:hover { border: 1px solid rgba(30,46,74,0.45); }"
            "QPushButton:pressed { padding: 0px; }"
            "QPushButton:disabled { background: #D8D2C2; color: #8A8272; border: 1px solid #C9C0AD; }"
        )

    def _region_studio_register_region_live_controls(self, control: dict) -> None:
        widgets = [
            control.get("name"),
            control.get("family"),
            control.get("structure"),
            control.get("cell"),
            control.get("density"),
            control.get("mesh"),
            control.get("transparent"),
            control.get("hidden"),
            control.get("invisibility"),
        ]
        for widget in widgets:
            self._region_studio_connect_region_live_widget(widget, control)

    def _region_studio_connect_region_live_widget(self, widget, control: dict) -> None:
        if widget is None:
            return
        schedule = lambda: self._region_studio_schedule_single_region(control)
        if isinstance(widget, QLineEdit):
            widget.textChanged.connect(lambda _text: schedule())
        elif isinstance(widget, QCheckBox):
            widget.toggled.connect(lambda _checked: schedule())
        elif isinstance(widget, QPushButton) and widget.isCheckable():
            widget.toggled.connect(lambda _checked: schedule())
        elif isinstance(widget, QDoubleSpinBox):
            widget.valueChanged.connect(lambda _value: schedule())
        elif isinstance(widget, _NoScrollSlider):
            widget.valueChanged.connect(lambda _value: schedule())
        elif isinstance(widget, (QComboBox, _NoScrollComboBox)):
            widget.currentTextChanged.connect(lambda _text: schedule())

    def _region_studio_schedule_single_region(self, control: dict) -> None:
        live_button = control.get("local_live")
        if live_button is None or not live_button.isChecked():
            return
        if getattr(self.app, "current_mode", "") != "Region Studio":
            return
        timers = getattr(self.app, "region_studio_region_live_timers", None)
        if timers is None:
            timers = {}
            self.app.region_studio_region_live_timers = timers
        timer = timers.get(id(control))
        if timer is None:
            timer = QTimer(self.app)
            timer.setSingleShot(True)
            timer.setInterval(450)
            timer.timeout.connect(lambda c=control: self._region_studio_generate_single_region(c, preview=True))
            timers[id(control)] = timer
        timer.start()

    def _region_studio_control_index(self, control: dict) -> int:
        try:
            return list(getattr(self.app, "region_studio_controls", [])).index(control)
        except ValueError:
            return -1

    def _region_studio_generate_single_region(self, control: dict, preview: bool) -> None:
        index = self._region_studio_control_index(control)
        if index < 0 or index >= len(self.app.region_studio_project.regions):
            return
        self._region_studio_sync_project()
        recipe = self.app.region_studio_project.regions[index]
        generate_btn = control.get("local_generate")
        live_btn = control.get("local_live")
        for button in (generate_btn, live_btn):
            if button is not None:
                button.setEnabled(False)
        try:
            region_model = generate_region_model(recipe, preview=preview)
            current_model = getattr(self.app, "current_model", None)
            overlay = getattr(current_model, "overlay_info", None)
            overlay_regions = overlay.get("regions", []) if isinstance(overlay, dict) and overlay.get("mode") == "regions" else []
            if current_model is None:
                model = generate_region_project(RegionProject(regions=[recipe], transitions=[]), preview=preview)
            elif len(overlay_regions) == len(self.app.region_studio_project.regions):
                model = replace_region_in_project_model(current_model, self.app.region_studio_project, index, region_model)
            elif len(overlay_regions) == 1:
                model = replace_region_in_project_model(current_model, RegionProject(regions=[recipe], transitions=[]), 0, region_model)
            else:
                model = generate_region_project(RegionProject(regions=[recipe], transitions=[]), preview=preview)
            self.app.current_model = model
            self.app._render_current_model("Region Studio", preview=preview)
            self.app.status.setText(f"{recipe.name} {'live' if preview else 'generate'} | {len(region_model.faces)} faces")
        except Exception as exc:
            self.app.status.setText(f"{recipe.name} region generate failed: {exc}")
        finally:
            for button in (generate_btn, live_btn):
                if button is not None:
                    button.setEnabled(True)

    def _region_studio_generate_async(self, preview: bool) -> None:
        if not self.app.region_studio_project.regions:
            self.app.status.setText("Import geometry first.")
            return
        if self._region_studio_process_running():
            self.app.status.setText("Region generation already running.")
            return
        self._region_studio_sync_project()
        project = copy.deepcopy(self.app.region_studio_project)
        busy_buttons = [
            getattr(self.app, "sticky_generate_btn", None),
            getattr(self.app, "sticky_preview_btn", None),
        ]
        for button in busy_buttons:
            if button is not None:
                button.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self._region_studio_clear_view_before_generate()
        self.app.status.setText("Region Studio generation running...")
        QApplication.processEvents()
        temp_dir = tempfile.TemporaryDirectory(prefix="ald_region_generate_")
        work_dir = Path(temp_dir.name)
        input_path = work_dir / "region_project.json"
        output_path = work_dir / "region_model.npz"
        input_path.write_text(
            json.dumps({"project": region_project_to_dict(project), "preview": bool(preview)}),
            encoding="utf-8",
        )
        process = QProcess(self.app)
        process.setWorkingDirectory(str(Path(__file__).resolve().parents[1]))
        if getattr(sys, "frozen", False):
            program = sys.executable
            args = ["--region-project-worker", str(input_path), str(output_path)]
        else:
            program = sys.executable
            args = ["-m", "services.region_project_worker", str(input_path), str(output_path)]
        self.app._region_generation_process = process
        self.app._region_generation_temp_dir = temp_dir
        self.app._region_generation_output_path = output_path
        self.app._region_generation_preview = bool(preview)
        self.app._region_generation_cancelled = False
        self.app._region_generation_handled = False
        watchdog = QTimer(self.app)
        watchdog.setSingleShot(True)
        watchdog.setInterval(120_000)
        watchdog.timeout.connect(lambda proc=process: self._region_studio_generation_timeout(proc))
        self.app._region_generation_watchdog = watchdog
        process.finished.connect(
            lambda exit_code, exit_status, proc=process: self._region_studio_generation_finished(
                proc,
                int(exit_code),
                exit_status,
                busy_buttons,
            )
        )
        process.errorOccurred.connect(
            lambda _error, proc=process: self._region_studio_generation_error(proc, busy_buttons)
        )
        process.start(program, args)
        if not process.waitForStarted(3000):
            self._region_studio_generation_error(process, busy_buttons)
            return
        watchdog.start()

    def _region_studio_process_running(self) -> bool:
        process = getattr(self.app, "_region_generation_process", None)
        return bool(process is not None and process.state() != QProcess.ProcessState.NotRunning)

    def _region_studio_clear_view_before_generate(self) -> None:
        self.app._hide_visual_preview()
        self.app._close_compare_windows()
        self.app.current_model = None
        self.app.current_mesh = None
        self.app.current_vedo_mesh = None
        self.app.current_mesh_actor = None
        self.app.current_region_vedo_meshes = []
        self.app.current_region_mesh_actors = []
        self.app.gradient_enabled = False
        self.app.field_view_enabled = False
        self.app._update_gradient_button_state()
        try:
            self.app.plotter.clear()
            self.app.plotter.renderer.SetBackground(0.93, 0.93, 0.93)
            self.app.plotter.render()
        except Exception:
            pass
        self.app.preview_hint.show()

    def cancel_region_generation(self) -> bool:
        process = getattr(self.app, "_region_generation_process", None)
        if process is None or process.state() == QProcess.ProcessState.NotRunning:
            return False
        self.app._region_generation_cancelled = True
        self.app.status.setText("Region Studio generation stopped.")
        process.kill()
        return True

    def _region_studio_generation_timeout(self, process: QProcess) -> None:
        if bool(getattr(self.app, "_region_generation_handled", False)):
            return
        if not self._qobject_is_valid(process):
            return
        self.app._region_generation_cancelled = True
        self.app.status.setText("Region Studio generation timed out and was stopped.")
        try:
            process.kill()
        except RuntimeError:
            pass

    def _region_studio_generation_error(self, process: QProcess, busy_buttons: list[QWidget]) -> None:
        if bool(getattr(self.app, "_region_generation_handled", False)):
            return
        self.app._region_generation_handled = True
        reason = "worker process error"
        if self._qobject_is_valid(process):
            try:
                reason = str(process.errorString() or reason)
            except RuntimeError:
                pass
        self._region_studio_generation_cleanup(busy_buttons)
        self.app.status.setText(f"Region Studio generate failed: {reason or 'worker could not start'}")

    def _region_studio_generation_finished(
        self,
        process: QProcess,
        exit_code: int,
        exit_status: QProcess.ExitStatus,
        busy_buttons: list[QWidget],
    ) -> None:
        if bool(getattr(self.app, "_region_generation_handled", False)):
            return
        self.app._region_generation_handled = True
        cancelled = bool(getattr(self.app, "_region_generation_cancelled", False))
        output_path = getattr(self.app, "_region_generation_output_path", None)
        preview = bool(getattr(self.app, "_region_generation_preview", False))
        stderr = ""
        if self._qobject_is_valid(process):
            try:
                stderr = bytes(process.readAllStandardError()).decode("utf-8", errors="ignore").strip()
            except RuntimeError:
                stderr = ""
        if cancelled:
            self._region_studio_generation_cleanup(busy_buttons)
            self.app.status.setText("Region Studio generation stopped.")
            return
        if exit_status != QProcess.ExitStatus.NormalExit or exit_code != 0 or output_path is None or not Path(output_path).exists():
            reason = stderr.splitlines()[-1] if stderr else f"worker exit code {exit_code}"
            self._region_studio_generation_cleanup(busy_buttons)
            self.app.status.setText(f"Region Studio generate failed: {reason}")
            return
        try:
            model = load_generated_model_npz(output_path)
            self.app.current_model = model
            self.app._render_current_model("Region Studio", preview=preview)
            self.app.status.setText(f"Region Studio {'preview' if preview else 'generate'} | {len(model.faces)} faces")
            self._region_studio_show_generation_warnings(model)
        except Exception as exc:
            reason = str(exc).splitlines()[0] if str(exc) else "Unknown error"
            self.app.status.setText(f"Region Studio generate failed: {reason}")
        finally:
            self._region_studio_generation_cleanup(busy_buttons)

    def _region_studio_generation_cleanup(self, busy_buttons: list[QWidget]) -> None:
        for button in busy_buttons:
            if button is not None and self._qobject_is_valid(button):
                button.setEnabled(True)
        try:
            QApplication.restoreOverrideCursor()
        except Exception:
            pass
        temp_dir = getattr(self.app, "_region_generation_temp_dir", None)
        watchdog = getattr(self.app, "_region_generation_watchdog", None)
        if watchdog is not None and self._qobject_is_valid(watchdog):
            watchdog.stop()
            watchdog.deleteLater()
        self.app._region_generation_process = None
        self.app._region_generation_temp_dir = None
        self.app._region_generation_output_path = None
        self.app._region_generation_preview = False
        self.app._region_generation_cancelled = False
        self.app._region_generation_handled = False
        self.app._region_generation_watchdog = None
        if temp_dir is not None:
            temp_dir.cleanup()

    @staticmethod
    def _qobject_is_valid(obj) -> bool:
        try:
            import shiboken6

            return bool(shiboken6.isValid(obj))
        except Exception:
            try:
                obj.objectName()
                return True
            except Exception:
                return False

    def _region_studio_show_generation_warnings(self, model) -> None:
        overlay = getattr(model, "overlay_info", None)
        warnings = overlay.get("warnings", []) if isinstance(overlay, dict) else []
        if not warnings:
            return
        lines = ["Interphase otomatik hafifletildi."]
        for warning in warnings:
            name = str(warning.get("name", "Interphase"))
            lines.append("")
            lines.append(f"{name}")
            lines.append(f"Neden: {warning.get('reason', 'Heavy interphase generation')}")
            lines.append(
                "Uygulanan: "
                f"mesh {warning.get('requested_mesh')} -> {warning.get('applied_mesh')}, "
                f"point budget {warning.get('requested_point_budget')} -> {warning.get('applied_point_budget')}"
            )
            if "grid_size" in warning:
                lines.append(
                    "Porous ayari: "
                    f"grid {warning.get('grid_size')}, seed {warning.get('seed_count')}, "
                    f"iteration {warning.get('centroidal_iterations')}"
                )
            lines.append(f"Tavsiye: {warning.get('recommendation', 'Use lower mesh or larger cell size.')}")
        QMessageBox.warning(self.app, "Interphase Auto-Lightening", "\n".join(lines))

    def _region_studio_register_live_controls(self, controls: list[QWidget], mode: str = "Region Studio") -> None:
        for widget in controls:
            if widget is not None:
                self.app.register_live_preview_widget(widget, mode)

    def _create_region_contacts_page(self):
        scroll, _, layout = self._make_scroll_page()
        if not hasattr(self.app, "region_studio_project"):
            self.app.region_studio_project = RegionProject()
        self.app.region_studio_merge_controls = []

        title = QLabel("Contacts")
        title.setProperty("role", "heading")
        subtitle = QLabel(
            "Define only the region pairs that actually touch.\n"
            "Each contact has its own merge method, tolerance and parameters."
        )
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        contacts_group = self._make_group("Contact Map")
        contacts_layout = contacts_group.layout()
        contacts_toolbar = QHBoxLayout()
        contacts_toolbar.setContentsMargins(0, 0, 0, 0)
        contacts_toolbar.setSpacing(5)
        contacts_live_btn = QPushButton("3D Live OFF")
        contacts_live_btn.setCheckable(True)
        contacts_live_btn.setFixedSize(95, 25)
        contacts_live_btn.setToolTip("Enable lightweight live 3D preview for contact edits.")
        contacts_live_btn.toggled.connect(
            lambda checked, b=contacts_live_btn: self._region_studio_update_live_button(b, checked)
        )
        self._region_studio_update_live_button(contacts_live_btn, False)
        self.app.inputs["Contacts_live_preview"] = contacts_live_btn
        self.app.register_live_preview_widget(contacts_live_btn, "Contacts")
        self.app.region_contact_transparent_btn = self._region_contact_state_button("Transparent")
        self.app.region_contact_hidden_btn = self._region_contact_state_button("Invisible")
        self.app.region_contact_transparent_btn.clicked.connect(lambda: self._region_contact_toggle_selected("transparent"))
        self.app.region_contact_hidden_btn.clicked.connect(lambda: self._region_contact_toggle_selected("hidden"))
        contacts_toolbar.addWidget(contacts_live_btn)
        contacts_toolbar.addWidget(self.app.region_contact_transparent_btn)
        contacts_toolbar.addWidget(self.app.region_contact_hidden_btn)
        contacts_toolbar.addStretch(1)
        contacts_layout.addLayout(contacts_toolbar)
        invisibility_row = QHBoxLayout()
        invisibility_row.setContentsMargins(0, 0, 0, 0)
        invisibility_row.setSpacing(5)
        self.app.region_contact_invisibility_label = QLabel("Invisibility")
        self.app.region_contact_invisibility_label.setProperty("role", "subtle")
        self.app.region_contact_invisibility_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.app.region_contact_invisibility_slider.setRange(0, 100)
        self.app.region_contact_invisibility_slider.setFixedHeight(20)
        self.app.region_contact_invisibility_slider.setEnabled(False)
        self.app.region_contact_invisibility_slider.valueChanged.connect(self._region_contact_invisibility_changed)
        self.app.region_contact_invisibility_value = QLabel("0%")
        self.app.region_contact_invisibility_value.setFixedWidth(35)
        self.app.region_contact_invisibility_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._region_studio_register_live_controls(
            [
                self.app.region_contact_transparent_btn,
                self.app.region_contact_hidden_btn,
                self.app.region_contact_invisibility_slider,
            ],
            "Contacts",
        )
        invisibility_row.addWidget(self.app.region_contact_invisibility_label)
        invisibility_row.addWidget(self.app.region_contact_invisibility_slider, 1)
        invisibility_row.addWidget(self.app.region_contact_invisibility_value)
        contacts_layout.addLayout(invisibility_row)
        self.app.region_contacts_scene = QGraphicsScene()
        self.app.region_contacts_scene.selectionChanged.connect(self._region_contact_selection_changed)
        self.app.region_contacts_scene.setSceneRect(0, 0, 430, 430)
        self.app.region_contacts_view = QGraphicsView(self.app.region_contacts_scene)
        self.app.region_contacts_view.setMinimumHeight(430)
        self.app.region_contacts_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.app.region_contacts_view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.app.region_contacts_view.setStyleSheet(
            "QGraphicsView { background: #FCFBF5; border: 1px solid #C9B16B; border-radius: 8px; }"
        )
        self.app.region_contact_nodes = []
        self.app.region_contact_edges = []
        self.app.region_contact_node_positions = getattr(self.app, "region_contact_node_positions", {})
        self.app.region_contact_label_positions = getattr(self.app, "region_contact_label_positions", {})
        contacts_layout.addWidget(self.app.region_contacts_view)
        layout.addWidget(contacts_group)
        self._region_contacts_refresh()

        layout.addStretch(1)
        return scroll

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
        paths, _ = QFileDialog.getOpenFileNames(
            self.app,
            "Import Region Geometry",
            "",
            "Mesh files (*.stl *.obj *.ply *.vtp *.3mf);;STL files (*.stl);;All files (*.*)",
        )
        if not paths:
            return
        added = create_project_from_stl_paths(paths, start_index=len(self.app.region_studio_project.regions) + 1)
        self.app.region_studio_project.regions.extend(added.regions)
        self._region_studio_refresh_table()
        self._region_contacts_refresh()
        self.app.region_studio_status.setText(f"Imported {len(added.regions)} region(s) from {len(paths)} file(s).")
        self.app.status.setText(self.app.region_studio_status.text())

    def _region_studio_clear(self) -> None:
        self.app.region_studio_project = RegionProject()
        self._region_studio_refresh_table()
        self._region_contacts_refresh()
        if getattr(self.app, "current_mode", "") == "Region Studio":
            self.app.clear_current_model()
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
        family_items = [("solid", "Solid"), ("tpms", "TPMS"), ("lattice", "Lattice"), ("porous", "Porous"), ("auxetic", "Auxetic")]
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
        quick_buttons = {}
        for key, label in family_items:
            quick_btn = QPushButton(label)
            quick_btn.setFixedSize(50 if key != "lattice" else 55, 20)
            quick_btn.setToolTip(f"Set region type to {label}")
            quick_btn.clicked.connect(lambda _checked=False, value=key, combo=family: combo.setCurrentIndex(max(0, combo.findData(value))))
            quick_buttons[key] = quick_btn
            title_row.addWidget(quick_btn)
        transparent_btn = QPushButton("Transp")
        invisible_btn = QPushButton("Hide")
        for button in (transparent_btn, invisible_btn):
            button.setCheckable(True)
            button.setFixedSize(55, 20)
            button.setToolTip("Toggle transparent / invisible state for this region.")
        title_row.addStretch(1)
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
        density = self._region_studio_labeled_spin("Density", 0.0, 100.0, recipe.density, 1, 55, "Target relative density percentage.")
        mesh = self._region_studio_labeled_spin("Mesh", 1.0, 5000.0, recipe.mesh, 0, 50, "Sampling mesh density for this region.")
        for widget in (cell["box"], density["box"], mesh["box"]):
            basic_row.addWidget(widget)
        basic_row.addStretch(1)
        layout.addLayout(basic_row)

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
        local_generate_btn.setFixedSize(75, 25)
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
            "density": density["input"],
            "mesh": mesh["input"],
            "card": card,
            "color": color,
            "color_chip": color_chip,
            "quick_buttons": quick_buttons,
            "transparent": transparent_btn,
            "hidden": invisible_btn,
            "invisibility": invisibility_slider,
            "invisibility_value": invisibility_value,
            "params_layout": params_layout,
            "params": {},
            "local_live": local_live_btn,
            "local_generate": local_generate_btn,
        }
        name.editingFinished.connect(self._region_studio_update_merge_titles)
        color_chip.clicked.connect(lambda _checked=False, c=control: self._region_studio_show_color_menu(c))
        family.currentIndexChanged.connect(lambda _idx, c=control: self._region_studio_family_changed(c))
        structure.currentIndexChanged.connect(lambda _idx, c=control: self._region_studio_structure_changed(c))
        transparent_btn.clicked.connect(lambda _checked=False, c=control: self._region_studio_toggle_region_visibility(c, "transparent"))
        invisible_btn.clicked.connect(lambda _checked=False, c=control: self._region_studio_toggle_region_visibility(c, "hidden"))
        invisibility_slider.valueChanged.connect(lambda value, c=control: self._region_studio_invisibility_changed(c, value))
        local_live_btn.toggled.connect(lambda checked, b=local_live_btn: self._region_studio_update_region_live_button(b, checked))
        local_generate_btn.clicked.connect(lambda _checked=False, c=control: self._region_studio_generate_single_region(c, preview=False))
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
                density["input"],
                mesh["input"],
                transparent_btn,
                invisible_btn,
                invisibility_slider,
            ]
        )
        self._region_studio_register_region_live_controls(control)
        self.app.region_studio_controls.append(control)
        return card

    def _region_studio_diagnostics(self, recipe) -> dict:
        try:
            data = mesh_region_diagnostics(recipe.input)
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
        return {
            "label": label,
            "tooltip": tooltip,
            "can_split": data["split_components"] > 1,
        }

    def _region_studio_split_region(self, index: int) -> None:
        self._region_studio_sync_project()
        project = self.app.region_studio_project
        if index < 0 or index >= len(project.regions):
            return
        original = project.regions[index]
        next_index = len(project.regions) + 1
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
        if not project.regions:
            scene.addText("Import geometry in Region Studio first.").setPos(18, 18)
            return
        if len(project.regions) < 2:
            scene.addText("At least two regions are required for a contact.").setPos(18, 18)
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
            node = _RegionContactNode(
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
            label = _RegionMergeLabel(self, index)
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
                if isinstance(item, _RegionContactNode)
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
            if isinstance(item, _RegionContactNode) and item.region_name == recipe.name:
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

    def _region_contact_node_released(self, node: _RegionContactNode, start_pos: QPointF) -> None:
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
                contact_tolerance=float(getattr(project, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM)),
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
                            contact_tolerance=float(getattr(project, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM)),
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
            getattr(transition, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM),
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
        }
        method.currentIndexChanged.connect(lambda _idx, ctl=control: self._region_studio_rebuild_merge_parameters(ctl))
        self._region_studio_rebuild_merge_parameters(control)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        generate_btn = buttons.addButton("Generate", QDialogButtonBox.ButtonRole.ActionRole)
        generate_btn.setFixedSize(80, 25)
        generate_btn.setStyleSheet(
            f"QPushButton {{ background: {C_BTN_GREEN}; color: white; border: 1px solid #2F5E2B; "
            "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }}"
            "QPushButton:hover { border: 1px solid #1F3E1D; }"
            "QPushButton:pressed { padding: 0px; }"
        )
        remove_btn = buttons.addButton("Remove", QDialogButtonBox.ButtonRole.DestructiveRole)
        layout.addWidget(buttons)

        def generate_merge_change() -> None:
            if getattr(self.app, "_region_generation_thread", None) is not None:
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
                    pass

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
            empty = QLabel("No numeric parameters for this boolean merge.")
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
            label.setToolTip(f"{parameter.label}\n{RegionDesignerDialog._parameter_range_text(parameter)}")

            range_label = QLabel(RegionDesignerDialog._parameter_range_text(parameter))
            range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            range_label.setProperty("role", "subtle")
            range_label.setFixedHeight(12)
            range_label.setToolTip(parameter.label)
            param_layout.addWidget(range_label)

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
            param_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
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

        family = _LightPopupComboBox()
        family.addItem("Solid", "solid")
        family.addItem("TPMS", "tpms")
        family.addItem("Lattice", "lattice")
        family.addItem("Porous", "porous")
        family.addItem("Auxetic", "auxetic")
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

        grid.addWidget(small_label("Thickness"), 0, 0)
        grid.addWidget(thickness_box, 0, 1, 1, 2)
        grid.addWidget(small_label("Type"), 0, 3)
        grid.addWidget(family, 0, 4)
        grid.addWidget(small_label("Structure"), 1, 0)
        grid.addWidget(structure, 1, 1, 1, 2)
        grid.addWidget(small_label("Cell"), 1, 3)
        grid.addWidget(cell, 1, 4)
        grid.addWidget(small_label("Density"), 1, 5)
        grid.addWidget(density, 1, 6)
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
            family.setEnabled(active)
            sync_structure_items()

        enabled.toggled.connect(sync)
        family.currentIndexChanged.connect(sync)
        for widget in (thickness, structure, cell, density):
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
        }

    @staticmethod
    def _region_studio_compact_param_label(key: str, label: str) -> str:
        mapping = {
            "blend_width": "Blend W.",
            "center_shift": "Shift",
            "profile_power": "Profile",
            "smoothness": "Smooth",
            "blend_strength": "Strength",
            "center_x": "CX",
            "center_y": "CY",
            "center_z": "CZ",
            "anisotropy_x": "Aniso X",
            "anisotropy_y": "Aniso Y",
            "anisotropy_z": "Aniso Z",
        }
        return mapping.get(key, label)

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
        box_layout.addWidget(range_label)
        box_layout.addWidget(spin)
        return {"box": box, "input": spin}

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
        box_layout.addWidget(range_label)
        box_layout.addWidget(combo)
        return {"box": box, "input": combo}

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
        target = current or DEFAULT_STRUCTURE_BY_FAMILY.get(family, items[0])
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
        box_layout.addWidget(range_label)
        box_layout.addWidget(combo)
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

    def _region_studio_opacity_button_style(self, active: bool) -> str:
        bg = C_BTN_GREEN if active else "#F7F4E8"
        fg = "white" if active else "#1E2E4A"
        border = "#2F5E2B" if active else "#6F7F91"
        return (
            f"QPushButton {{ background: {bg}; color: {fg}; border: 1px solid {border}; "
            "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }}"
            "QPushButton:hover { border: 1px solid #34465A; }"
            "QPushButton:pressed { padding: 0px; }"
        )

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
            "QMenu { background: #FFFFFF; color: #18212F; border: 1px solid #D5DFEA; "
            "border-radius: 4px; padding: 4px; }"
            "QMenu::item { background: transparent; color: #18212F; min-height: 20px; "
            "padding: 3px 24px 3px 6px; }"
            "QMenu::item:selected { background: #DEE4D6; color: #0F172A; border-radius: 4px; }"
            "QMenu::separator { height: 1px; background: #D5DFEA; margin: 4px 3px; }"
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

    def _region_studio_update_quick_buttons(self, control: dict) -> None:
        current = control["family"].currentData() or "solid"
        for key, button in control.get("quick_buttons", {}).items():
            if key == current:
                button.setStyleSheet(
                    f"QPushButton {{ background: {C_BTN_GREEN}; color: white; border: 1px solid #2F5E2B; "
                    "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }}"
                    "QPushButton:hover { border: 1px solid #1F3E1D; }"
                    "QPushButton:pressed { padding: 0px; }"
                )
            else:
                button.setStyleSheet(
                    "QPushButton { background: #F7F4E8; color: #1E2E4A; border: 1px solid #6F7F91; "
                    "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }"
                    "QPushButton:hover { border: 1px solid #34465A; }"
                    "QPushButton:pressed { padding: 0px; }"
                )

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
            if button.isChecked():
                button.setStyleSheet(
                    f"QPushButton {{ background: {C_BTN_RED}; color: white; border: 1px solid #7F241C; "
                    "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }}"
                    "QPushButton:hover { border: 1px solid #4F1712; }"
                    "QPushButton:pressed { padding: 0px; }"
                )
            else:
                button.setStyleSheet(
                    "QPushButton { background: #F7F4E8; color: #1E2E4A; border: 1px solid #6F7F91; "
                    "border-radius: 5px; padding: 0px; font-size: 10px; font-weight: 700; }"
                    "QPushButton:hover { border: 1px solid #34465A; }"
                    "QPushButton:pressed { padding: 0px; }"
                )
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
        if family == "solid":
            return ["Solid"]
        if family == "lattice":
            return list(LATTICE_ITEMS)
        if family == "porous":
            return list(POROUS_ITEMS) + list(ADVANCED_POROUS_MODES)
        if family == "auxetic":
            return list(AUXETIC_ITEMS)
        return list(TPMS_ITEMS)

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
            recipe.density = float(control["density"].value())
            recipe.mesh = int(control["mesh"].value())
            recipe.color = str(control.get("color") or getattr(recipe, "color", "") or REGION_COLORS[index % len(REGION_COLORS)])
            recipe.transparent = bool(control.get("transparent").isChecked()) if control.get("transparent") is not None else bool(getattr(recipe, "transparent", False))
            recipe.hidden = bool(control.get("hidden").isChecked()) if control.get("hidden") is not None else bool(getattr(recipe, "hidden", False))
            recipe.invisibility = int(control.get("invisibility").value()) if control.get("invisibility") is not None else self._region_studio_recipe_invisibility(recipe)
            recipe.parameters = self._region_studio_collect_region_parameters(control)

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
            else float(getattr(transition, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM))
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
        tolerances = [float(getattr(transition, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM)) for transition in self.app.region_studio_project.transitions]
        self.app.region_studio_project.contact_tolerance = max(tolerances) if tolerances else SOLIDWORKS_BOUNDARY_PADDING_MM
        for index, recipe in enumerate(self.app.region_studio_project.regions):
            recipe.contact_tolerance = (
                max(
                    [
                        float(transition.contact_tolerance)
                        for transition in self.app.region_studio_project.transitions
                        if transition.left == recipe.name
                    ] or [0.0]
                )
            )

    def _region_studio_generate(self, preview: bool) -> None:
        self._region_studio_generate_async(preview=preview)

    def _region_studio_export(self) -> None:
        if not self.app.region_studio_project.regions:
            self.app.status.setText("Import geometry first.")
            return
        self._region_studio_sync_project()
        path, _ = QFileDialog.getSaveFileName(self.app, "Export Region Mesh", "region_studio_output.stl", "STL files (*.stl)")
        if not path:
            return
        if not path.lower().endswith(".stl"):
            path += ".stl"
        model = generate_region_project(self.app.region_studio_project, preview=False)
        export_binary_stl(path, model.vertices, model.faces, solid_name="Region Studio")
        self.app.status.setText(f"Region mesh exported: {path}")

    def _plate_equation_text(self, mode: str) -> str:
        return _plate_equation_text_helper(self, mode)

    def _create_plate_page(self, mode):
        return _create_plate_page_helper(self, mode)

    def _add_bound_slider(self, layout, key, label_text, minimum, maximum, scale, mode, integer=False):
        source = self.app.inputs[key]
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        font_px = self._input_text_font_px()
        label = QLabel(label_text)
        label.setFixedWidth(92)
        label.setStyleSheet(f"font-size: {font_px}px; font-weight: 600;")

        slider = _NoScrollSlider(Qt.Horizontal)
        slider.setRange(int(round(minimum * scale)), int(round(maximum * scale)))
        slider.setFixedHeight(18)

        value_label = QLabel()
        value_label.setFixedWidth(42)
        value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        value_label.setStyleSheet(f"font-size: {font_px}px;")

        def clamp(raw_value: float) -> float:
            return max(minimum, min(maximum, raw_value))

        def sync_from_edit():
            try:
                numeric = float(source.text())
            except (TypeError, ValueError):
                numeric = minimum
            numeric = clamp(numeric)
            slider_value = int(round(numeric * scale))
            slider.blockSignals(True)
            slider.setValue(slider_value)
            slider.blockSignals(False)
            value_label.setText(self._format_slider_value(numeric, integer))

        def sync_from_slider(raw_value: int):
            numeric = clamp(raw_value / scale)
            text_value = self._format_slider_value(numeric, integer)
            source.blockSignals(True)
            source.setText(text_value)
            source.blockSignals(False)
            value_label.setText(text_value)
            self.app.schedule_live_preview(mode)

        slider.valueChanged.connect(sync_from_slider)
        source.textChanged.connect(lambda _text: sync_from_edit())
        sync_from_edit()

        row.addWidget(label)
        row.addWidget(slider, stretch=1)
        row.addWidget(value_label)
        layout.addWidget(row_widget)

    def _add_external_bound_slider(self, layout, source, label_text, minimum, maximum, scale, mode, integer=False):
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        font_px = self._input_text_font_px()
        label = QLabel(label_text)
        label.setFixedWidth(92)
        label.setStyleSheet(f"font-size: {font_px}px; font-weight: 600;")

        slider = _NoScrollSlider(Qt.Horizontal)
        slider.setRange(int(round(minimum * scale)), int(round(maximum * scale)))
        slider.setFixedHeight(18)

        value_label = QLabel()
        value_label.setFixedWidth(42)
        value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        value_label.setStyleSheet(f"font-size: {font_px}px;")

        def clamp(raw_value: float) -> float:
            return max(minimum, min(maximum, raw_value))

        def sync_from_edit():
            try:
                numeric = float(source.text())
            except (TypeError, ValueError):
                numeric = minimum
            numeric = clamp(numeric)
            slider_value = int(round(numeric * scale))
            slider.blockSignals(True)
            slider.setValue(slider_value)
            slider.blockSignals(False)
            value_label.setText(self._format_slider_value(numeric, integer))

        def sync_from_slider(raw_value: int):
            numeric = clamp(raw_value / scale)
            text_value = self._format_slider_value(numeric, integer)
            source.blockSignals(True)
            source.setText(text_value)
            source.blockSignals(False)
            value_label.setText(text_value)
            self.app.schedule_live_preview(mode)

        slider.valueChanged.connect(sync_from_slider)
        source.textChanged.connect(lambda _text: sync_from_edit())
        sync_from_edit()

        row.addWidget(label)
        row.addWidget(slider, stretch=1)
        row.addWidget(value_label)
        layout.addWidget(row_widget)

    def _fusion_items_for_family(self, family: str):
        if family == "porous":
            return POROUS_ITEMS
        if family == "auxetic":
            return AUXETIC_ITEMS
        if family == "lattice":
            return self._lattice_items_for_variant()
        return TPMS_ITEMS

    def _sequential_mode_state(self, mode: str) -> dict:
        return _sequential_mode_state_helper(self, mode)

    def _sequential_structure_defaults(self, mode: str, index: int) -> tuple[str, str]:
        return _sequential_structure_defaults_helper(self, mode, index)

    def _hybrid_structure_items(self) -> list[str]:
        return _hybrid_structure_items_helper(self)

    def _capture_sequential_state(self, mode: str) -> tuple[list[dict], list[dict]]:
        return _capture_sequential_state_helper(self, mode)

    def _make_structure_card(self, mode: str, index: int, preserved: dict | None):
        return _make_structure_card_helper(self, mode, index, preserved)

    def _compact_merge_parameter_caption(self, parameter_key: str, fallback: str) -> str:
        mapping = {
            "blend_width": "Blend W.",
            "center_shift": "T.Center S.",
            "profile_power": "S.Profile.",
            "smoothing_k": "S. Fact.",
            "grading_width": "Grade W.",
            "start_scale": "Start Th.",
            "end_scale": "End Th.",
            "center_x": "Center X",
            "center_y": "Center Y",
            "center_z": "Center Z",
            "sigma": "Sigma",
            "strength": "Strength",
            "anisotropy_x": "Aniso X",
            "anisotropy_y": "Aniso Y",
            "anisotropy_z": "Aniso Z",
            "operator_type": "Operator",
            "sharpness": "Sharpness",
            "boundary_emphasis": "B.Emph.",
        }
        return mapping.get(parameter_key, fallback)

    def _merge_parameter_tooltip(self, parameter) -> str:
        pieces = [parameter.label]
        range_text = RegionDesignerDialog._parameter_range_text(parameter)
        if range_text:
            pieces.append(f"Min-max: {range_text}")
        if parameter.tooltip:
            pieces.append(parameter.tooltip)
        return "\n".join(pieces)

    def _merge_parameter_slider_spec(self, parameter) -> tuple[float, float, int, bool] | None:
        if parameter.kind == "choice":
            return None
        minimum = float(parameter.minimum if parameter.minimum is not None else 0.0)
        maximum = float(parameter.maximum if parameter.maximum is not None else max(minimum + 1.0, 1.0))
        integer = parameter.kind == "int"
        scale = 1 if integer else max(10, 10 ** max(1, int(parameter.decimals)))
        return minimum, maximum, scale, integer

    def _populate_merge_parameter_panel(self, mode: str, merge_widget: dict, preserved: dict | None = None):
        container = merge_widget["params_container"]
        layout = merge_widget["params_layout"]
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        merge_widget["param_widgets"] = {}

        method = merge_method_by_display_name(self._selected_merge_display_name(merge_widget["method"]))
        preserved_values = (preserved or {}).get("parameters", {})
        definitions = method.parameter_definitions()
        if not definitions:
            container.setVisible(False)
            return

        max_columns = 6
        compact_width = 54
        input_width = 54
        label_height = 16
        control_height = 24
        unit_height = 12
        label_style = "font-size: 10px; font-weight: 600; color: #5A5240; border: none; background: transparent;"

        choice_defs = [p for p in definitions if p.kind == "choice"]
        grid_defs = [p for p in definitions if p.kind != "choice"]

        if choice_defs:
            choice_row = QWidget()
            choice_layout = QHBoxLayout(choice_row)
            choice_layout.setContentsMargins(0, 0, 0, 0)
            choice_layout.setSpacing(6)
            for parameter in choice_defs:
                tooltip = self._merge_parameter_tooltip(parameter)
                lbl = QLabel(self._compact_merge_parameter_caption(parameter.key, parameter.label) + ":")
                lbl.setStyleSheet(label_style)
                lbl.setToolTip(tooltip)
                choice_layout.addWidget(lbl)
                control = _ChoiceButtonGroup(list(parameter.options))
                control.setCurrentText(str(preserved_values.get(parameter.key, parameter.default)))
                control.setFixedHeight(control_height)
                control.setToolTip(tooltip)
                control.currentTextChanged.connect(lambda _text, m=mode: self._refresh_sequential_ui(m))
                merge_widget["param_widgets"][parameter.key] = control
                choice_layout.addWidget(control)
            choice_layout.addStretch()
            layout.addWidget(choice_row, alignment=Qt.AlignLeft)

        if grid_defs:
            row = QWidget()
            grid = QGridLayout(row)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(1)
            grid.setVerticalSpacing(3)
            for grid_index, parameter in enumerate(grid_defs):
                tooltip = self._merge_parameter_tooltip(parameter)
                col = QWidget()
                col_layout = QVBoxLayout(col)
                col_layout.setContentsMargins(0, 0, 0, 0)
                col_layout.setSpacing(1)
                col.setFixedWidth(compact_width)
                label = QLabel(self._compact_merge_parameter_caption(parameter.key, parameter.label))
                label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                label.setToolTip(tooltip)
                label.setStyleSheet(label_style)
                label.setFixedWidth(compact_width)
                label.setFixedHeight(label_height)
                control = QLineEdit(str(preserved_values.get(parameter.key, parameter.default)))
                control.setAlignment(Qt.AlignRight)
                control.setStyleSheet(self.app._global_line_edit_style())
                control.setFixedWidth(input_width)
                control.setFixedHeight(20)
                if parameter.kind == "int":
                    validator = QDoubleValidator(
                        parameter.minimum if parameter.minimum is not None else -999999,
                        parameter.maximum if parameter.maximum is not None else 999999,
                        0,
                    )
                else:
                    validator = QDoubleValidator(
                        parameter.minimum if parameter.minimum is not None else -999999.0,
                        parameter.maximum if parameter.maximum is not None else 999999.0,
                        parameter.decimals,
                    )
                validator.setLocale(QLocale(QLocale.C))
                control.setValidator(validator)
                control.textChanged.connect(lambda _text, m=mode: self._refresh_sequential_ui(m))
                control.setToolTip(tooltip)
                merge_widget["param_widgets"][parameter.key] = control
                col_layout.addWidget(label)
                col_layout.addWidget(control)
                unit = QLabel(parameter.unit if parameter.unit else "")
                unit.setAlignment(Qt.AlignCenter)
                unit.setFixedHeight(unit_height)
                unit.setStyleSheet("font-size: 9px; color: #7A6E52; border: none; background: transparent;")
                col_layout.addWidget(unit)
                grid.addWidget(col, grid_index // max_columns, grid_index % max_columns, alignment=Qt.AlignLeft)
            layout.addWidget(row, alignment=Qt.AlignLeft)

        container.setVisible(True)

    def _make_merge_card(self, mode: str, index: int, preserved: dict | None):
        return _make_merge_card_helper(self, mode, index, preserved)

    def _refresh_sequential_merge_labels(self, mode: str):
        return _refresh_sequential_merge_labels_helper(self, mode)

    def _rebuild_sequential_regions(self, mode: str, count: int):
        return _rebuild_sequential_regions_helper(self, mode, count)

    def _refresh_sequential_ui(self, mode: str):
        return _refresh_sequential_ui_helper(self, mode)

    def _rebuild_sequential_live_controls(self, mode: str):
        return _rebuild_sequential_live_controls_helper(self, mode)

    def _toggle_hybrid_field_view(self, button: QPushButton, checked: bool) -> None:
        self.app.field_view_enabled = bool(checked)
        if checked and getattr(self.app, "gradient_enabled", False):
            self.app.gradient_enabled = False
            if hasattr(self.app, "gradient_button"):
                self.app.gradient_button.blockSignals(True)
                self.app.gradient_button.setChecked(False)
                self.app.gradient_button.blockSignals(False)
        if hasattr(self.app, "field_view_button"):
            self.app.field_view_button.blockSignals(True)
            self.app.field_view_button.setChecked(bool(checked))
            self.app.field_view_button.blockSignals(False)
        button.setStyleSheet(self._action_button_style(C_BTN_GREEN if checked else C_BTN_BLUE))
        if getattr(self.app, "current_model", None) is not None:
            self.app.apply_render_settings(reset_camera=False)

    def _collect_sequential_merge_parameters(self, merge_widget: dict) -> dict:
        return _collect_sequential_merge_parameters_helper(self, merge_widget)

    def _twist_note_text(self, mode: str) -> str:
        twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
        generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
        twist_enabled = bool(twist_toggle and twist_toggle.isChecked())
        generated_enabled = bool(generated_toggle and generated_toggle.isChecked())
        if not twist_enabled and not generated_enabled:
            return ""

        notes = []
        if twist_enabled and not generated_enabled:
            notes.append(
                "Twist (Field-Space Deformation)\n"
                "The implicit field is evaluated in a torsionally deformed coordinate frame before iso-surface extraction.\n"
                "Academic note: This is a spatial warping of the scalar field, so local unit-cell orientation and phase evolve continuously along the selected axis while preserving the implicit-surface workflow."
            )
        elif twist_enabled and generated_enabled:
            notes.append(
                "Generated Twist (Post-Generation Dominant)\n"
                "The generated-twist option is active, so the final surface is twisted after geometry extraction rather than twisting the scalar field beforehand.\n"
                "Academic note: In this configuration, the post-generation geometric deformation dominates the applied torsion, which is useful when the intent is to preserve the original field construction and twist the realized shape itself."
            )

        if generated_enabled:
            notes.append(
                "Generated Twist (Post-Mesh Geometric Deformation)\n"
                "The extracted mesh is rotated progressively along the selected axis after generation.\n"
                "Academic note: This is a geometric post-processing transform applied to the realized surface, analogous to torsional morphing of the final architecture rather than modifying the underlying implicit field."
            )
        return "\n\n".join(notes)

    def _append_twist_note(self, text: str, mode: str) -> str:
        twist_note = self._twist_note_text(mode)
        if not twist_note:
            return text
        if not text.strip():
            return twist_note
        return f"{text}\n\n{twist_note}"

    def _sequential_equation_text(self, mode: str):
        return _sequential_equation_text_helper(self, mode)

    def _create_sequential_merge_page(self, mode: str):
        return _create_sequential_merge_page_helper(self, mode)

    def _on_sequential_apply(self, mode: str):
        return _on_sequential_apply_helper(self, mode)

    def _create_fusion_page(self):
        return self._create_sequential_merge_page("Fusion")

    def _on_fusion_apply(self):
        self._on_sequential_apply("Fusion")

    def _rebuild_fusion_regions(self, count):
        self._rebuild_sequential_regions("Fusion", count)

    def _fusion_equation_text(self):
        return self._sequential_equation_text("Fusion")






    def _make_group(self, title):
        group = QGroupBox(title)
        group.setLayout(QVBoxLayout())
        group.layout().setContentsMargins(8, 11, 8, 8)
        group.layout().setSpacing(5)
        return group

    def _create_equation_group(self):
        group = self._make_group("Definitions and Equations")
        box = _DragScrollPlainTextEdit()
        box.setReadOnly(True)
        box.setMaximumHeight(120)
        box.setStyleSheet("background: #FCFBF5; color: #1E2E4A;")
        box.setPlaceholderText("Select text with left click. Use middle-button drag to scroll long content.")
        group.layout().addWidget(box)
        return group, box

    def _set_equation_text(self, box, text):
        box.setPlainText(text)

    def _mode_equation_text(self, mode):
        if mode == "Hybrid" or self._is_fusion_mode(mode):
            return self._sequential_equation_text(mode)
        family = self._family_for_mode(mode)
        if mode == "Hierarchic":
            primary = self.app.inputs[f"{mode}_type"].currentText()
            secondary_family = self._family_key_from_text(self.app.inputs["hi_family2"].currentText())
            secondary = self.app.inputs["hi_type2"].currentText()
            return (
                f"Primary Lattice\n{primary}:\n{get_lattice_equation(primary, family)}\n\n"
                f"Secondary Lattice ({self.app.inputs['hi_family2'].currentText()})\n{secondary}:\n{get_lattice_equation(secondary, secondary_family)}"
            )
        lattice = self.app.inputs[f"{mode}_type"].currentText()
        return self._append_twist_note(f"{lattice}\n{get_lattice_equation(lattice, family)}", mode)

    def _bind_mode_equation(self, mode, box):
        if mode == "Hybrid" or self._is_fusion_mode(mode):
            self._set_equation_text(box, self._sequential_equation_text(mode))
            return

        def _update():
            self._set_equation_text(box, self._mode_equation_text(mode))

        self.app.inputs[f"{mode}_type"].currentTextChanged.connect(lambda _text: _update())
        twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
        generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
        if twist_toggle is not None:
            twist_toggle.toggled.connect(lambda _checked: _update())
        if generated_toggle is not None:
            generated_toggle.toggled.connect(lambda _checked: _update())
        if mode == "Hierarchic":
            self.app.inputs["hi_family2"].currentTextChanged.connect(lambda _text: _update())
            self.app.inputs["hi_type2"].currentTextChanged.connect(lambda _text: _update())
        _update()

    def _hybrid_equation_text(self):
        return self._sequential_equation_text("Hybrid")

    def _bind_hybrid_equation(self, box):
        self._set_equation_text(box, self._hybrid_equation_text())

    def _subtitle_for_mode(self, mode):
        family = self._family_for_mode(mode)
        if family == "lattice":
            lattice_subtitles = {
                "EN": {
                    "Normal": "Single strut-based lattice architecture with shared density and size control.",
                    "Gradient": "Directional density transitions for strut-based lattice architectures.",
                    "Hybrid": "Blend multiple lattice architectures across the sample volume.",
                    "Anisotropic": "Independent strut-cell scaling along X, Y and Z axes.",
                    "Graded": "Vary strut cell size from start to end across the model.",
                    "Shift": "Apply phase shifting to a strut-based lattice along a selected axis.",
                    "Hierarchic": "Combine primary and secondary lattice scales in one model.",
                },
                "TR": {
                    "Normal": "Tek bir cubuk-tabanli lattice mimarisini ortak yogunluk ve hucre boyutu ile uretir.",
                    "Gradient": "Cubuk-tabanli lattice yapilar icin yonlu yogunluk gecisleri sunar.",
                    "Hybrid": "Numune hacmi boyunca birden fazla lattice mimarisini harmanlar.",
                    "Anisotropic": "Lattice hucrelerini X, Y ve Z eksenlerinde bagimsiz olceklendirir.",
                    "Graded": "Lattice hucre boyutunu model boyunca baslangictan sona degistirir.",
                    "Shift": "Secilen eksende cubuk-tabanli lattice icin faz kaydirma uygular.",
                    "Hierarchic": "Birincil ve ikincil lattice olceklerini ayni modelde birlestirir.",
                },
            }
            return lattice_subtitles.get(self.app.current_language, {}).get(mode, mode)
        return MODE_SUBTITLES.get(self.app.current_language, {}).get(
            mode,
            "Dedicated tools for this architecture family will appear here."
        )

    def _make_action_button(self, text, color):
        btn = QPushButton(text)
        btn.setFixedHeight(28)
        btn.setMinimumWidth(86)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        btn.setStyleSheet(self._action_button_style(color))
        return btn

    def _action_button_style(self, color: str) -> str:
        font_px = self._action_button_font_px()
        return (
            f"QPushButton {{ background: {color}; color: white; font-weight: 700; font-size: {font_px}px; border-radius: 7px; padding: 0px 8px; }}"
            f"QPushButton:hover {{ border: 1.5px solid rgba(255,255,255,0.35); }}"
            f"QPushButton:pressed {{ padding: 0px 8px; }}"
        )

    def _add_coordinate_selector(self, layout, mode):
        if not hasattr(self.app, "coordinate_selector_buttons"):
            self.app.coordinate_selector_buttons = {}
        self.app.coordinate_selector_buttons[mode] = {}
        if not hasattr(self.app, "coordinate_systems"):
            self.app.coordinate_systems = {}

        default_system = "cartesian"
        if mode == "Gradient":
            self.app._gradient_coord_system = getattr(self.app, "_gradient_coord_system", default_system)
            active_system = self.app._gradient_coord_system
        else:
            active_system = self.app.coordinate_systems.get(mode, default_system)
            self.app.coordinate_systems[mode] = active_system

        layout.addStretch()
        for key, text in [
            ("cartesian", "Kartezyen"),
            ("cylindrical", "Silindirik"),
            ("spherical", "Kuresel"),
        ]:
            button = QPushButton(text)
            button.setFixedHeight(24)
            button.setMaximumWidth(76)
            button.setStyleSheet(self._gradient_coord_button_style(key == active_system))
            button.clicked.connect(
                lambda _checked=False, system=key, current_mode=mode: self._on_coordinate_selector_clicked(current_mode, system)
            )
            self.app.coordinate_selector_buttons[mode][key] = button
            if mode == "Gradient":
                self.app._gradient_coord_buttons = self.app.coordinate_selector_buttons[mode]
            layout.addWidget(button)

    def _on_coordinate_selector_clicked(self, mode, system):
        if mode == "Gradient":
            self._set_gradient_coordinate_system(system)
        else:
            if not hasattr(self.app, "coordinate_systems"):
                self.app.coordinate_systems = {}
            self.app.coordinate_systems[mode] = system
            for key, button in getattr(self.app, "coordinate_selector_buttons", {}).get(mode, {}).items():
                button.setStyleSheet(self._gradient_coord_button_style(key == system))
            if hasattr(self.app, "_update_twist_ui_for_mode"):
                self._update_twist_ui_for_mode(mode)
        self._update_coord_note(mode)

    def _update_coord_note(self, mode):
        coord_notes = getattr(self.app, "_coord_notes", {})
        note = coord_notes.get(mode)
        if note is None:
            return
        coord_system = self._coordinate_system_for_mode(mode)
        boundary_widget = self.app.inputs.get(f"{mode}_bound")
        boundary = boundary_widget.currentText() if boundary_widget else "Cuboid"
        natural = {"cartesian": "Cuboid", "cylindrical": "Cylindrical", "spherical": "Spherical"}
        if natural.get(coord_system) != boundary:
            coord_labels = {"cartesian": "Kartezyen", "cylindrical": "Silindirik", "spherical": "Küresel"}
            bound_labels = {"Cuboid": "Küboid", "Cylindrical": "Silindirik", "Spherical": "Küresel"}
            note.setText(
                f"\u2139\ufe0f Koordinat sistemi ({coord_labels.get(coord_system, coord_system)}) "
                f"ile sınır şekli ({bound_labels.get(boundary, boundary)}) bağımsız seçildi."
            )
            note.setVisible(True)
        else:
            note.setVisible(False)

    def _update_gradient_coord_note(self):
        self._update_coord_note("Gradient")

    def _gradient_coord_button_style(self, active):
        font_px = self._input_button_font_px()
        if active:
            return (
                f"QPushButton {{ background:{C_BTN_BLUE}; color:white; font-weight:700; "
                f"border-radius:6px; border:1px solid #1C3555; font-size:{font_px}px; padding:1px 6px; }}"
            )
        return (
            "QPushButton { background:#F0ECD8; color:#3A3020; font-weight:600; "
            f"border-radius:6px; border:1px solid #C0AE7A; font-size:{font_px}px; padding:1px 6px; }}"
            "QPushButton:hover { background:#E3D7AF; }"
        )

    def _set_gradient_coordinate_system(self, system):
        self.app._gradient_coord_system = system
        for key, button in getattr(self.app, "_gradient_coord_buttons", {}).items():
            button.setStyleSheet(self._gradient_coord_button_style(key == system))

        specs = {
            "cartesian": [
                ("x", "X Axis", True),
                ("y", "Y Axis", False),
                ("z", "Z Axis", True),
            ],
            "cylindrical": [
                ("x", "Radial", True),
                ("y", "Axial", True),
                ("z", "Angular", False),
            ],
            "spherical": [
                ("x", "Radial", True),
                ("y", "Polar", False),
                ("z", "Azimuth", False),
            ],
        }

        for row_index, (axis_key, label_text, default_checked) in enumerate(specs[system]):
            row_widget = self.app._gradient_axis_rows[axis_key]
            check = self.app._gradient_axis_checks[axis_key]
            axis_label = getattr(self.app, "_gradient_axis_labels", {}).get(axis_key)
            if axis_label is not None:
                axis_label.setText(label_text)
            if system == "spherical" and axis_key in {"y", "z"}:
                row_widget.hide()
                check.setChecked(False)
            else:
                row_widget.show()
                if not any(cb.isChecked() for cb in self.app._gradient_axis_checks.values()):
                    check.setChecked(default_checked)
                elif axis_key == "x" and system in {"cylindrical", "spherical"}:
                    check.setChecked(default_checked)

        if system != "cartesian":
            font_px = self._input_button_font_px()
            self.app._gradient_btn_cell.setEnabled(False)
            self.app._gradient_btn_cell.setStyleSheet(
                "QPushButton { background:#E3DED0; color:#8A8168; font-weight:600; "
                f"border-radius:5px; border:1px solid #D0C6A8; font-size:{font_px}px; padding:0 6px; }}"
            )
            if getattr(self.app, "_gradient_mode", "density") == "cell_pitch":
                self.app._set_gradient_mode("density")
        else:
            self.app._gradient_btn_cell.setEnabled(True)
            self.app._set_gradient_mode(getattr(self.app, "_gradient_mode", "density"))

    def _add_mode_specific_fields(self, mode, layout):
        if mode == "Normal":
            self.add_input(layout, "Normal_dens", "Relative Density", 30, "%")
            self.add_input(layout, "Normal_cell", "Unit Cell Size", 1, "mm")

        elif mode == "Gradient":
            # ── Mode toggle ───────────────────────────────────────────────
            self.app._gradient_mode = "density"
            font_px = self._input_button_font_px()

            _style_active = (
                f"QPushButton {{ background:{C_BTN_GREEN}; color:white; font-weight:700; "
                f"border-radius:5px; border:1px solid #2A4810; font-size:{font_px}px; padding:0px 6px; }}"
            )
            _style_idle = (
                f"QPushButton {{ background:#F0ECD8; color:#3A3020; font-weight:600; "
                f"border-radius:5px; border:1px solid #C0AE7A; font-size:{font_px}px; padding:0px 6px; }}"
                f"QPushButton:hover {{ background:#DED090; }}"
            )

            btn_dens = QPushButton("Density")
            btn_dens.setFixedSize(50, 24)
            btn_cell = QPushButton("Cell Pitch")
            btn_cell.setFixedSize(58, 24)
            btn_dens.setStyleSheet(_style_active)
            btn_cell.setStyleSheet(_style_idle)
            self.app._gradient_btn_density  = btn_dens
            self.app._gradient_btn_cell     = btn_cell

            # ── Cell Pitch extra input (Relative Density) — hidden by default ──
            cp_wrap = QWidget()
            cp_wrap_lay = QVBoxLayout(cp_wrap)
            cp_wrap_lay.setContentsMargins(0, 0, 0, 0)
            cp_wrap_lay.setSpacing(0)
            self.add_input(cp_wrap_lay, "g_cp_dens", "Relative Density", 30, "%")
            cp_wrap.hide()
            self.app._gradient_cp_widget = cp_wrap
            layout.addWidget(cp_wrap)

            # ── Unit Cell Size (always visible) ──────────────────────────
            self.add_input(layout, "g_cell", "Unit Cell Size", 1, "mm")

            helical_wrap = QWidget()
            helical_wrap_layout = QVBoxLayout(helical_wrap)
            helical_wrap_layout.setContentsMargins(0, 3, 0, 8)
            helical_wrap_layout.setSpacing(4)
            helical_layout = QHBoxLayout()
            helical_layout.setContentsMargins(0, 0, 0, 0)
            helical_layout.setSpacing(4)
            helical_toggle = QPushButton("Helical")
            helical_toggle.setCheckable(True)
            helical_toggle.setFixedSize(56, 24)
            helical_toggle.setStyleSheet(_style_idle)
            self.app.inputs["g_helical_en"] = helical_toggle
            self.app.input_meta["g_helical_en"] = {"label": None, "unit": None, "base_text": "Helical", "row": helical_wrap}
            helical_layout.addWidget(helical_toggle)
            turns_label = QLabel("Helical Turns")
            turns_label.setFixedWidth(72)
            turns_label.setStyleSheet("font-size: 10px; color: #1E3018;")
            turns_field = QLineEdit("1.0")
            turns_field.setAlignment(Qt.AlignCenter)
            turns_field.setValidator(QDoubleValidator())
            turns_field.setFixedWidth(48)
            turns_field.setEnabled(False)
            self.app.inputs["g_helical_turns"] = turns_field
            self.app.input_meta["g_helical_turns"] = {"label": turns_label, "unit": None, "base_text": "Helical Turns", "row": helical_wrap}
            helical_layout.addWidget(turns_label)
            helical_layout.addWidget(turns_field)
            helical_layout.addStretch()
            helical_layout.addWidget(btn_dens)
            helical_layout.addWidget(btn_cell)
            helical_layout.addStretch()
            helical_wrap_layout.addLayout(helical_layout)

            soft_row = QHBoxLayout()
            soft_row.setContentsMargins(0, 0, 0, 0)
            soft_row.setSpacing(4)
            soft_toggle = QPushButton("Soft")
            soft_toggle.setCheckable(True)
            soft_toggle.setFixedSize(56, 24)
            soft_toggle.setEnabled(False)
            soft_toggle.setStyleSheet(_style_idle)
            self.app.inputs["g_helical_soft"] = soft_toggle
            self.app.input_meta["g_helical_soft"] = {"label": None, "unit": None, "base_text": "Soft", "row": helical_wrap}
            soft_row.addWidget(soft_toggle)
            softness_label = QLabel("Softness")
            softness_label.setFixedWidth(72)
            softness_label.setStyleSheet("font-size: 10px; color: #1E3018;")
            softness_label.setEnabled(False)
            soft_row.addWidget(softness_label)
            softness_field = QLineEdit("1.1")
            softness_validator = QDoubleValidator(0.1, 10.0, 2)
            softness_validator.setLocale(QLocale(QLocale.C))
            softness_field.setValidator(softness_validator)
            softness_field.setAlignment(Qt.AlignCenter)
            softness_field.setFixedWidth(48)
            softness_field.setEnabled(False)
            self.app.inputs["g_helical_softness"] = softness_field
            self.app.input_meta["g_helical_softness"] = {"label": softness_label, "unit": None, "base_text": "Softness", "row": helical_wrap}
            soft_row.addWidget(softness_field)
            soft_row.addStretch()
            helical_wrap_layout.addLayout(soft_row)
            self.app._gradient_helical_button = helical_toggle
            self.app._gradient_soft_button = soft_toggle

            def _sync_helical_controls(checked: bool) -> None:
                helical_toggle.setStyleSheet(_style_active if checked else _style_idle)
                turns_label.setEnabled(checked)
                turns_field.setEnabled(checked)
                soft_toggle.setEnabled(checked)
                soft_toggle.setStyleSheet(_style_active if checked and soft_toggle.isChecked() else _style_idle)
                soft_enabled = checked and soft_toggle.isChecked()
                softness_label.setEnabled(soft_enabled)
                softness_field.setEnabled(soft_enabled)

            helical_toggle.toggled.connect(_sync_helical_controls)
            soft_toggle.toggled.connect(lambda _checked: _sync_helical_controls(helical_toggle.isChecked()))
            _sync_helical_controls(False)
            layout.addWidget(helical_wrap)

            # ── Column headers ────────────────────────────────────────────
            hdr = QHBoxLayout()
            hdr.setContentsMargins(0, 0, 0, 0)
            hdr.setSpacing(4)
            hdr.addSpacing(86)
            self.app._gradient_hdr = []
            for lbl in ["Start (%)", "End (%)"]:
                h = QLabel(lbl)
                h.setStyleSheet("font-size: 9px; color: #2F2414; font-weight: 600;")
                h.setFixedWidth(46)
                h.setAlignment(Qt.AlignCenter)
                hdr.addWidget(h)
                self.app._gradient_hdr.append(h)
            hdr.addStretch()
            layout.addLayout(hdr)

            # ── Axis rows ─────────────────────────────────────────────────
            self.app._gradient_axis_fields = []
            self.app._gradient_axis_checks = {}
            self.app._gradient_axis_labels = {}
            self.app._gradient_axis_rows = {}
            for axis_key, axis_lbl, checked in [
                ("x", "X Axis", False),
                ("y", "Y Axis", False),
                ("z", "Z Axis", True),
            ]:
                row_widget = QWidget()
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(0, 4, 0, 4)
                row.setSpacing(4)
                check = QCheckBox("")
                check.setChecked(checked)
                check.setFixedSize(20, 22)
                self.app.inputs[f"g_{axis_key}_en"] = check
                self.app._gradient_axis_checks[axis_key] = check
                row.addWidget(check)
                axis_label = QLabel(axis_lbl)
                axis_label.setFixedWidth(62)
                axis_label.setStyleSheet("font-size: 10px; color: #1E3018;")
                self.app._gradient_axis_labels[axis_key] = axis_label
                row.addWidget(axis_label)
                s_field = QLineEdit("80")
                e_field = QLineEdit("15")
                for field, key in [(s_field, f"g_{axis_key}_s"), (e_field, f"g_{axis_key}_e")]:
                    field.setAlignment(Qt.AlignCenter)
                    v = QDoubleValidator()
                    v.setLocale(QLocale(QLocale.C))
                    field.setValidator(v)
                    field.setFixedSize(46, 22)
                    self.app.inputs[key] = field
                    self.app.input_meta[key] = {"label": None, "unit": None, "base_text": key}
                    row.addWidget(field)
                row.addStretch()
                self.app._gradient_axis_fields.append((s_field, e_field))
                self.app._gradient_axis_rows[axis_key] = row_widget
                layout.addWidget(row_widget)

            # ── Toggle logic ──────────────────────────────────────────────
            def _set_gradient_mode(new_mode,
                                   _btn_dens=btn_dens, _btn_cell=btn_cell,
                                   _cp_wrap=cp_wrap,
                                   _sa=_style_active, _si=_style_idle):
                self.app._gradient_mode = new_mode
                if new_mode == "density":
                    _btn_dens.setStyleSheet(_sa)
                    _btn_cell.setStyleSheet(_si)
                    _cp_wrap.hide()
                    self.app._gradient_hdr[0].setText("Start (%)")
                    self.app._gradient_hdr[1].setText("End (%)")
                    defaults = [(80, 15), (80, 15), (80, 15)]
                else:
                    _btn_dens.setStyleSheet(_si)
                    _btn_cell.setStyleSheet(_sa)
                    _cp_wrap.show()
                    self.app._gradient_hdr[0].setText("Start (n)")
                    self.app._gradient_hdr[1].setText("End (n)")
                    defaults = [(3, 9), (3, 9), (3, 9)]
                for (sf, ef), (ds, de) in zip(self.app._gradient_axis_fields, defaults):
                    sf.setText(str(ds))
                    ef.setText(str(de))

            self.app._set_gradient_mode = _set_gradient_mode
            btn_dens.clicked.connect(lambda: _set_gradient_mode("density"))
            btn_cell.clicked.connect(lambda: _set_gradient_mode("cell_pitch"))
            self._set_gradient_coordinate_system("cartesian")

        elif mode == "Anisotropic":
            self.add_input(layout, "aniso_dens", "Relative Density", 30, "%")
            self.add_input(layout, "aniso_cx", "Unit Cell Size X", 1.5, "mm")
            self.add_input(layout, "aniso_cy", "Unit Cell Size Y", 1.0, "mm")
            self.add_input(layout, "aniso_cz", "Unit Cell Size Z", 0.5, "mm")

        elif mode == "Graded":
            self._add_graded_mode_selector(layout)
            hdr = QHBoxLayout()
            hdr.setContentsMargins(0, 4, 0, 0)
            hdr.setSpacing(3)
            hdr.addSpacing(27)
            for lbl in ["Start", "End"]:
                h = QLabel(lbl)
                h.setStyleSheet("font-size: 10px; color: #2F2414; font-weight: 600;")
                h.setFixedWidth(46)
                h.setAlignment(Qt.AlignCenter)
                hdr.addWidget(h)
            hdr.addStretch()
            layout.addLayout(hdr)
            self.app._graded_unit_labels = []
            for axis_lbl, ks_key, ke_key in [
                ("X", "gr_xs", "gr_xe"),
                ("Y", "gr_ys", "gr_ye"),
                ("Z", "gr_zs", "gr_ze"),
            ]:
                row = QHBoxLayout()
                row.setContentsMargins(0, 2, 0, 2)
                row.setSpacing(3)
                al = QLabel(axis_lbl)
                al.setFixedWidth(24)
                al.setStyleSheet("font-size: 10px; font-weight: 600; color: #1E3018;")
                row.addWidget(al)
                for key, default in [(ks_key, 0.5), (ke_key, 2.0)]:
                    field = QLineEdit(str(default))
                    field.setAlignment(Qt.AlignCenter)
                    v = QDoubleValidator()
                    v.setLocale(QLocale(QLocale.C))
                    field.setValidator(v)
                    field.setFixedSize(46, 22)
                    self.app.inputs[key] = field
                    self.app.input_meta[key] = {"label": None, "unit": None, "base_text": key}
                    row.addWidget(field)
                unit_lbl = QLabel("mm")
                unit_lbl.setFixedWidth(26)
                unit_lbl.setStyleSheet("font-size: 10px; color: #1E3018;")
                self.app._graded_unit_labels.append(unit_lbl)
                row.addWidget(unit_lbl)
                if axis_lbl == "X":
                    dens_label = QLabel("Relative Density")
                    dens_label.setFixedWidth(88)
                    dens_label.setStyleSheet("font-size: 10px; font-weight: 600; color: #1E3018;")
                    row.addSpacing(8)
                    row.addWidget(dens_label)
                    dens_field = QLineEdit("30")
                    dens_field.setAlignment(Qt.AlignCenter)
                    dens_validator = QDoubleValidator()
                    dens_validator.setLocale(QLocale(QLocale.C))
                    dens_field.setValidator(dens_validator)
                    dens_field.setFixedSize(46, 22)
                    dens_field.setStyleSheet(self.app._global_line_edit_style())
                    self.app.inputs["gr_dens"] = dens_field
                    self.app.input_meta["gr_dens"] = {"label": dens_label, "unit": None, "base_text": "Relative Density"}
                    row.addWidget(dens_field)
                    dens_unit = QLabel("%")
                    dens_unit.setFixedWidth(20)
                    dens_unit.setStyleSheet("font-size: 10px; color: #1E3018;")
                    self.app.input_meta["gr_dens"]["unit"] = dens_unit
                    row.addWidget(dens_unit)
                row.addStretch()
                layout.addLayout(row)
            self._on_graded_mode_changed(getattr(self.app, "graded_mode_value", "mm"))

        elif mode == "Shift":
            self.add_input(layout, "Shift_dens", "Relative Density", 30, "%")
            self.add_input(layout, "Shift_cell", "Unit Cell Size", 1, "mm")
            self.add_input(layout, "shift_axis", "Shift Axis", is_dropdown=True, combo_items=AXES_ITEMS, wide=196)
            self.add_input(layout, "shift_angle", "Shift Angle", 45, "deg")

        elif mode == "Auxetic":
            self.add_input(layout, "Auxetic_dens", "Relative Density", 30, "%")
            self.add_input(layout, "Auxetic_cell", "Unit Cell Size", 1, "mm")

        elif mode == "Hierarchic":
            self.add_input(layout, "hi_dens", "Relative Density", 30, "%")
            self.add_input(layout, "hi_c1", "Primary Cell Size", 2.0, "mm")
            self.add_input(layout, "hi_c2", "Secondary Cell Size", 0.5, "mm")
            self.add_input(layout, "hi_family2", "Secondary Family", is_dropdown=True, combo_items=["TPMS", "Porous"], wide=196)
            self._add_hierarchic_secondary_variant_selector(layout)
            self.add_input(layout, "hi_type2", "Secondary Lattice", is_dropdown=True, combo_items=self._items_for_mode("Hierarchic"), wide=196)
            self.add_input(layout, "hi_blend", "Blend Strength", 0.35, "0-1")
            family_combo = self.app.inputs["hi_family2"]
            lattice_combo = self.app.inputs["hi_type2"]
            variant_row = self.app.input_meta["hi_variant2"]["row"]
            family_combo.setCurrentText(self._family_label_from_key(self._family_for_mode("Hierarchic")))

            def _on_secondary_family_change(text):
                family_key = self._family_key_from_text(text)
                current = lattice_combo.currentText()
                variant_row.setVisible(family_key == "lattice")
                lattice_combo.blockSignals(True)
                lattice_combo.clear()
                lattice_combo.addItems(self._hierarchic_secondary_items())
                idx = lattice_combo.findText(current)
                lattice_combo.setCurrentIndex(idx if idx >= 0 else 0)
                lattice_combo.blockSignals(False)

            family_combo.currentTextChanged.connect(_on_secondary_family_change)
            _on_secondary_family_change(family_combo.currentText())

    def add_input(self, layout, key, label_text, default_val="", unit_text="", is_dropdown=False, combo_items=None, wide=False):
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        label = QLabel(label_text)
        label.setMinimumWidth(108)

        if is_dropdown:
            widget = QComboBox()
            widget.addItems(combo_items or [])
            combo_width = self._combo_width_px()
            widget.setMinimumWidth(combo_width)
            widget.setMaximumWidth(combo_width)
            widget.setStyleSheet(self._combo_style())
            view = widget.view()
            view.setStyleSheet(
                "background-color: #FFFFFF !important; color: #1F1F1F !important; "
                f"background: #FFFFFF !important; font-size: {self._input_text_font_px()}px;"
            )
            pal = view.palette()
            pal.setColor(QPalette.Base, QColor("#FFFFFF"))
            pal.setColor(QPalette.Text, QColor("#1F1F1F"))
            view.setPalette(pal)
            if hasattr(view, "viewport") and view.viewport():
                view.viewport().setStyleSheet("background: #FFFFFF !important;")
        else:
            widget = QLineEdit(str(default_val))
            widget.setAlignment(Qt.AlignLeft)
            validator = QDoubleValidator()
            validator.setLocale(QLocale(QLocale.C))
            widget.setValidator(validator)
            widget.setMinimumWidth(self._numeric_input_width_px())
            widget.setMaximumWidth(self._numeric_input_width_px())
            widget.setMinimumHeight(20)
            widget.setMaximumHeight(20)
            widget.setStyleSheet(self.app._global_line_edit_style())

        self.app.inputs[key] = widget
        self.app.input_meta[key] = {"label": label, "unit": None, "base_text": label_text, "row": row_widget}
        unit_label = QLabel(unit_text)
        unit_label.setMinimumWidth(24)
        self.app.input_meta[key]["unit"] = unit_label

        row.addWidget(label)
        row.addWidget(widget)
        row.addWidget(unit_label)
        row.addStretch()
        layout.addWidget(row_widget)

    def _replace_combo_items(self, combo, items):
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        idx = combo.findText(current)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def refresh_lattice_family_ui(self):
        for mode in ["Normal", "Gradient", "Anisotropic", "Graded", "Shift", "Hierarchic", "Auxetic"]:
            combo = self.app.inputs.get(f"{mode}_type")
            if combo is not None:
                self._replace_combo_items(combo, self._items_for_mode(mode))
            variant_buttons = getattr(self.app, "lattice_variant_buttons", {}).get(mode)
            if variant_buttons is not None:
                variant_buttons["strut"].blockSignals(True)
                variant_buttons["sheet"].blockSignals(True)
                variant_buttons["strut"].setChecked(getattr(self.app, "lattice_variant", "Strut") == "Strut")
                variant_buttons["sheet"].setChecked(getattr(self.app, "lattice_variant", "Strut") == "Sheet")
                variant_buttons["strut"].blockSignals(False)
                variant_buttons["sheet"].blockSignals(False)
                variant_buttons["apply_styles"]()
                button_wrap = self.app.input_meta.get(f"{mode}_lattice_variant", {}).get("row")
                if button_wrap is not None:
                    button_wrap.setVisible(self._family_for_mode(mode) == "lattice")
        secondary = self.app.inputs.get("hi_type2")
        if secondary is not None:
            family_widget = self.app.inputs.get("hi_family2")
            family_key = self._family_key_from_text(family_widget.currentText()) if family_widget is not None else self._family_for_mode("Hierarchic")
            self._replace_combo_items(secondary, self._hierarchic_secondary_items())
        secondary_variant_buttons = getattr(self.app, "hierarchic_secondary_variant_buttons", None)
        if secondary_variant_buttons is not None:
            variant_widget = self.app.inputs.get("hi_variant2")
            current_variant = variant_widget.currentText() if variant_widget is not None else "Strut"
            secondary_variant_buttons["strut"].blockSignals(True)
            secondary_variant_buttons["sheet"].blockSignals(True)
            secondary_variant_buttons["strut"].setChecked(current_variant == "Strut")
            secondary_variant_buttons["sheet"].setChecked(current_variant == "Sheet")
            secondary_variant_buttons["strut"].blockSignals(False)
            secondary_variant_buttons["sheet"].blockSignals(False)
            secondary_variant_buttons["apply_styles"]()
            row = self.app.input_meta.get("hi_variant2", {}).get("row")
            if row is not None:
                family_widget = self.app.inputs.get("hi_family2")
                family_key = self._family_key_from_text(family_widget.currentText()) if family_widget is not None else self._family_for_mode("Hierarchic")
                row.setVisible(family_key == "lattice")
        fusion_modes = [mode_name for mode_name in self.app.sub_tabs_by_main.get("fusion", []) if self._is_fusion_mode(mode_name)]
        for mode_name in ["Hybrid", *fusion_modes]:
            state = self._sequential_mode_state(mode_name)
            for region in getattr(self.app, state["structure_widgets_attr"], []):
                if mode_name == "Hybrid":
                    family = self._family_for_mode("Hybrid")
                    region["family"].blockSignals(True)
                    region["family"].setCurrentText(self._family_label_from_key(family))
                    region["family"].blockSignals(False)
                    variant_wrap = region.get("variant_wrap")
                    if variant_wrap is not None:
                        variant_wrap.setVisible(family == "lattice")
                else:
                    family = self._family_key_from_text(region["family"].currentText())
                self._replace_combo_items(region["tpms"], self._fusion_items_for_family(family))
        for mode in ["Normal", "Gradient", "Anisotropic", "Graded", "Shift", "Hierarchic", "Auxetic"]:
            box = self.app.page_meta.get(mode, {}).get("equation_box")
            if box is not None:
                self._set_equation_text(box, self._mode_equation_text(mode))
        hybrid_box = self.app.page_meta.get("Hybrid", {}).get("equation_box")
        if hybrid_box is not None:
            self._set_equation_text(hybrid_box, self._hybrid_equation_text())
        for mode_name in fusion_modes:
            fusion_box = self.app.page_meta.get(mode_name, {}).get("equation_box")
            if fusion_box is not None:
                self._set_equation_text(fusion_box, self._sequential_equation_text(mode_name))

    def _add_graded_mode_selector(self, layout):
        mm_btn = QPushButton("Millimeters")
        mm_btn.setCheckable(True)
        mm_btn.setFixedSize(76, 28)
        count_btn = QPushButton("Unit Cell")
        count_btn.setCheckable(True)
        count_btn.setFixedSize(70, 28)

        self.app.graded_mode_buttons = {
            "mm": mm_btn,
            "count": count_btn,
        }
        self.app.graded_mode_value = "mm"

        def set_mode(mode_key):
            if mode_key == "count":
                mm_btn.setChecked(False)
                count_btn.setChecked(True)
                self.app.graded_mode_value = "count"
            else:
                mm_btn.setChecked(True)
                count_btn.setChecked(False)
                self.app.graded_mode_value = "mm"
            self._refresh_graded_mode_buttons()
            self._on_graded_mode_changed(self.app.graded_mode_value)

        mm_btn.clicked.connect(lambda: set_mode("mm"))
        count_btn.clicked.connect(lambda: set_mode("count"))

        button_wrap = QWidget()
        button_row = QHBoxLayout(button_wrap)
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.setSpacing(3)
        button_row.addSpacing(27)
        button_row.addWidget(mm_btn)
        button_row.addWidget(count_btn)
        button_row.addStretch()

        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(button_wrap)
        row.addStretch()
        layout.addWidget(row_widget)
        self.app.graded_mode_row = row_widget
        set_mode("mm")

    def _refresh_graded_mode_buttons(self):
        buttons = getattr(self.app, "graded_mode_buttons", {})
        font_px = self._input_button_font_px()
        for mode_key, button in buttons.items():
            checked = button.isChecked()
            if checked:
                button.setStyleSheet(
                    f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; "
                    f"border-radius: 6px; border: 1px solid rgba(0,0,0,0.08); font-size: {font_px}px; }}"
                )
            else:
                button.setStyleSheet(
                    "QPushButton { background: white; color: #3A3424; font-weight: 600; "
                    f"border-radius: 6px; border: 1px solid #CDBE90; font-size: {font_px}px; }}"
                    "QPushButton:hover { border: 1px solid #9A8754; background: #F8F3E3; }"
                )

    def _make_combo(self, items):
        widget = _NoScrollComboBox()
        widget.addItems(items)
        widget.setMinimumWidth(self._combo_width_px())
        widget.setMaximumWidth(self._combo_width_px())
        widget.setStyleSheet(self._combo_style())
        view = widget.view()
        view.setStyleSheet(
            "background-color: #FFFFFF !important; color: #1F1F1F !important; "
            f"font-size: {self._input_text_font_px()}px;"
        )
        pal = view.palette()
        pal.setColor(QPalette.Base, QColor("#FFFFFF"))
        pal.setColor(QPalette.Text, QColor("#1F1F1F"))
        view.setPalette(pal)
        if hasattr(view, "viewport") and view.viewport():
            view.viewport().setStyleSheet("background: #FFFFFF !important;")
        return widget

    def _on_graded_mode_changed(self, text):
        unit = "cells" if text in {"count", "Unit Cell"} else "mm"
        for lbl in getattr(self.app, "_graded_unit_labels", []):
            lbl.setText(unit)



    def _default_region_name(self, index):
        prefix = "Bolge" if self.app.current_language == "TR" else "Region"
        return f"{prefix} {index}"


