import json
import re
import sys
import hashlib
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QLocale, Qt, QThread, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QCheckBox,
    QComboBox,
    QColorDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QDoubleSpinBox,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplashScreen,
    QSpinBox,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

try:
    import customtkinter as ctk
except ImportError:
    ctk = None
else:
    ctk.set_appearance_mode("light")

from services.export_stl import export_binary_stl
from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.merge_methods import merge_method_by_display_name, merge_method_key_from_display, merge_method_options
from core.libraries import get_lattice_equation

from constants import (
    C_BG_MAIN, C_BG_SOFT, C_BG_PANEL, C_BG_HEADER, C_BG_HEADER_DARK, C_BORDER,
    C_BTN_GREEN, C_BTN_BEIGE, C_BTN_RED, C_BTN_BLUE, C_TEXT_BLUE,
    MODEL_COLOR, TPMS_ITEMS, LATTICE_ITEMS, AUXETIC_ITEMS, POROUS_ITEMS,
)
from localization import (
    MODE_SUBTITLES, PAGE_TITLES, FIELD_LABELS, UI_LABELS, TEXTS,
)
from mode_catalog import FUSION_METHOD_DEFAULTS, MAIN_TABS, MODE_TITLES, PLACEHOLDER_MODES, SUB_TABS
from styles import get_global_stylesheet
from ui_components import (
    _NoScrollComboBox,
    _NoScrollSlider,
    _ComboScrollFilter,
    _fit_combo_popup_width,
    _azimuth_to_slider,
    _elevation_to_slider,
    ModePageBuilder,
    NavigationBuilder,
    AppearanceMixin,
    MainWindowLayoutMixin,
    RenderMixin,
    UiEditMixin,
)
from ui_components.custom_widgets import _ChoiceButtonGroup
from ui_components.navigation import DEFAULT_MAIN_TAB_COLORS

try:
    from app_version import APP_VERSION
except ImportError:
    APP_VERSION = "2.0"


def resource_path(name: str) -> Path:
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_dir / name


def _build_splash_pixmap(base_pixmap: QPixmap) -> QPixmap:
    gap_height = 18
    footer_height = 62
    composed = QPixmap(base_pixmap.width(), base_pixmap.height() + gap_height + footer_height)
    composed.fill(Qt.GlobalColor.transparent)

    painter = QPainter(composed)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.drawPixmap(0, 0, base_pixmap)

    panel_margin_x = 34
    panel_rect = QRect(
        panel_margin_x,
        base_pixmap.height() + gap_height,
        composed.width() - (panel_margin_x * 2),
        footer_height - 12,
    )

    shadow_rect = panel_rect.adjusted(0, 4, 0, 4)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(66, 52, 28, 40))
    painter.drawRoundedRect(shadow_rect, 18, 18)

    parchment_gradient = QLinearGradient(panel_rect.topLeft(), panel_rect.bottomLeft())
    parchment_gradient.setColorAt(0.0, QColor("#F4E9C8"))
    parchment_gradient.setColorAt(0.35, QColor("#EADCB6"))
    parchment_gradient.setColorAt(0.7, QColor("#E2CF9D"))
    parchment_gradient.setColorAt(1.0, QColor("#D7C08A"))
    painter.setBrush(parchment_gradient)
    painter.setPen(QPen(QColor("#C1A56A"), 1))
    painter.drawRoundedRect(panel_rect, 18, 18)

    painter.setPen(Qt.PenStyle.NoPen)
    for x, y, r, color in (
        (22, 20, 10, QColor(255, 250, 232, 38)),
        (96, 58, 7, QColor(181, 145, 86, 28)),
        (172, 28, 8, QColor(255, 244, 214, 30)),
        (248, 68, 6, QColor(166, 129, 72, 24)),
        (326, 24, 9, QColor(255, 248, 223, 26)),
        (418, 60, 7, QColor(173, 139, 84, 22)),
        (512, 30, 8, QColor(255, 244, 214, 24)),
        (604, 62, 10, QColor(169, 134, 76, 20)),
        (698, 26, 7, QColor(255, 247, 220, 22)),
    ):
        painter.setBrush(color)
        painter.drawEllipse(panel_rect.left() + x, panel_rect.top() + y, r, r)

    subtitle_rect = QRect(panel_rect.left(), panel_rect.top() + 9, panel_rect.width(), 18)
    version_rect = QRect(panel_rect.left(), panel_rect.top() + 30, panel_rect.width(), 14)

    subtitle_font = QFont("Segoe UI", 11)
    subtitle_font.setBold(True)
    painter.setFont(subtitle_font)
    painter.setPen(QColor("#5F4721"))
    painter.drawText(subtitle_rect, Qt.AlignmentFlag.AlignCenter, "Lattice Designer")

    version_font = QFont("Segoe UI", 9)
    painter.setFont(version_font)
    painter.setPen(QColor("#47622C"))
    painter.drawText(version_rect, Qt.AlignmentFlag.AlignCenter, f"Version {APP_VERSION}")
    painter.end()

    return composed


class _ReadableToolTipFilter(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._popup = QLabel(None)
        self._popup.setWindowFlag(Qt.WindowType.ToolTip, True)
        self._popup.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._popup.setWordWrap(True)
        self._popup.setMargin(0)
        self._popup.hide()
        self.update_style("#FFFDF7", "#D5DFEA", "#1F2937")

    def update_style(self, background: str, border: str, text: str) -> None:
        self._popup.setStyleSheet(
            "QLabel {"
            f"background: {background}; "
            f"color: {text}; "
            f"border: 1px solid {border}; "
            "border-radius: 8px; "
            "padding: 0px; "
            "font-size: 10pt; "
            "}"
        )

    def hide_tooltip(self) -> None:
        self._popup.hide()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.ToolTip and isinstance(obj, QWidget):
            text = obj.toolTip()
            if text:
                self._popup.setText(text.replace("\n", "<br>"))
                self._popup.adjustSize()
                global_pos = event.globalPos() if hasattr(event, "globalPos") else obj.mapToGlobal(QPoint(0, obj.height()))
                self._popup.move(global_pos + QPoint(14, 18))
                self._popup.show()
                return True
            self._popup.hide()
            return False
        if event.type() in {
            QEvent.Type.Leave,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.FocusOut,
            QEvent.Type.WindowDeactivate,
        }:
            self._popup.hide()
        return super().eventFilter(obj, event)


class ALDAdvancedLatticeDesignerApp(UiEditMixin, AppearanceMixin, MainWindowLayoutMixin, RenderMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_language = "EN"
        self.lattice_variant = "Strut"
        self.inputs = {}
        self.input_meta = {}
        self.dynamic_labels = {}
        self.tab_buttons = []
        self.page_meta = {}
        self.current_model = None
        self.current_mesh = None
        self.current_mesh_actor = None
        self.current_vedo_mesh = None
        self.current_axes_actor = None
        self.current_color = MODEL_COLOR
        self.current_tone = 0
        self.current_lighting = 100
        self.matte_enabled = False
        self.matte_strength = 35
        self.section_enabled = False
        self.section_axis = "Z"
        self.section_position = 0
        self.gradient_enabled = False
        self.field_view_enabled = False
        self.key_light = None
        self.fill_lights = []
        self.compare_windows = []
        self.appearance_dialog = None
        self.current_project_path = None
        self.imported_geometry = None
        self.imported_geometry_boundary_label = None
        self.live_preview_mode = None
        self._live_preview_reset_pending: set[str] = set()
        self.global_toolbar_expanded = False
        self.model_cache = {}
        self.preview_mesh_points = 14
        self.preview_point_budget = 900_000
        self.mesh_quality_min_points = 8
        self.mesh_quality_mid_points = 30
        self.mesh_quality_max_points = 240
        self.visual_preview_active = False
        self.model_cache_limit = 64
        self.performance_profile = "Max"
        self.coordinate_systems = {}
        self.input_panel_width_px = 500
        self.main_tab_font_size = 12
        self.sub_tab_font_size = 12
        self.action_button_font_size = 12
        self.input_button_font_size = 10
        self.input_text_font_size = 10
        self.merge_button_font_size = 11
        self._generation_counter = 0
        self._generation_thread = None
        self._generation_worker = None
        self._active_generation_request = None
        self._pending_generation_request = None
        self._cancelled_generation_ids = set()
        self._generation_cancel_in_progress = False
        self.text_selection_enabled = False
        self._init_ui_edit_mode()
        self.theme_colors = self._default_theme_colors()
        self.default_theme_colors = self._default_theme_colors()
        self.tab_palettes = self._default_tab_palettes()
        app = QApplication.instance()
        if app is not None:
            app.setProperty("input_button_font_size", int(self.input_button_font_size))
        self.theme_dialog = None
        self.theme_color_buttons = {}
        self.theme_reset_buttons = {}
        self.page_builder = ModePageBuilder(self)
        self.navigation_builder = NavigationBuilder(self)
        self.main_tabs = MAIN_TABS
        self.sub_tabs_by_main = SUB_TABS
        self.placeholder_modes = PLACEHOLDER_MODES
        self.mode_titles = MODE_TITLES
        self.all_modes = [mode for main_tab_id, _label in self.main_tabs for mode in self.sub_tabs_by_main.get(main_tab_id, [])]
        self.current_main_tab = "lattice"
        self.current_mode = self.sub_tabs_by_main[self.current_main_tab][0]

        self._combo_scroll_filter = _ComboScrollFilter()
        QApplication.instance().installEventFilter(self._combo_scroll_filter)
        self._readable_tooltip_filter = _ReadableToolTipFilter(self)
        QApplication.instance().installEventFilter(self._readable_tooltip_filter)
        self.live_preview_timer = QTimer(self)
        self.live_preview_timer.setSingleShot(True)
        self.live_preview_timer.setInterval(450)
        self.live_preview_timer.timeout.connect(self._run_live_preview)

        self.slider_preview_mode = None
        self.slider_preview_timer = QTimer(self)
        self.slider_preview_timer.setSingleShot(True)
        self.slider_preview_timer.setInterval(180)
        self.slider_preview_timer.timeout.connect(self._run_slider_preview)

        self.setWindowTitle("Lattice Designer")
        icon_path = resource_path("ALD_icon.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1360, 880)
        self.setMinimumSize(1120, 700)
        QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        self.setStyleSheet(get_global_stylesheet(self.theme_colors))
        self._apply_tooltip_style()

        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        self.main_layout = QVBoxLayout(main_widget)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.main_layout.setSpacing(8)

        self.build_header()
        self.build_tabs()
        self.build_content()
        self.build_status_bar()
        self.switch_main_tab(self.current_main_tab)
        self.apply_language()
        self._refresh_action_button_styles()
        self._refresh_input_button_styles()
        self._refresh_input_text_styles()
        self._apply_global_form_control_style()

    # ── Translation helper ────────────────────────────────────────────────

    def tr(self, key: str) -> str:
        return TEXTS[self.current_language][key]

    def _apply_tooltip_style(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        tooltip_bg = self.theme_colors.get("bg_panel", "#FFFDF7")
        tooltip_border = self.theme_colors.get("border", "#D5DFEA")
        tooltip_text = "#1F2937"
        tooltip_rule = (
            "QToolTip {"
            f"background-color: {tooltip_bg}; "
            f"background: {tooltip_bg}; "
            f"color: {tooltip_text}; "
            f"border: 1px solid {tooltip_border}; "
            "padding: 5px 8px; "
            "border-radius: 8px; "
            "opacity: 255; "
            "}"
        )
        app_style = app.styleSheet() or ""
        if "QToolTip" not in app_style:
            app.setStyleSheet((app_style + "\n" + tooltip_rule).strip())
        tooltip_palette = app.palette()
        for group in (
            QPalette.ColorGroup.Active,
            QPalette.ColorGroup.Inactive,
            QPalette.ColorGroup.Disabled,
        ):
            tooltip_palette.setColor(group, QPalette.ColorRole.ToolTipBase, QColor(tooltip_bg))
            tooltip_palette.setColor(group, QPalette.ColorRole.ToolTipText, QColor(tooltip_text))
            tooltip_palette.setColor(group, QPalette.ColorRole.Window, QColor(tooltip_bg))
            tooltip_palette.setColor(group, QPalette.ColorRole.WindowText, QColor(tooltip_text))
        QToolTip.setPalette(tooltip_palette)
        if hasattr(self, "_readable_tooltip_filter"):
            self._readable_tooltip_filter.update_style(tooltip_bg, tooltip_border, tooltip_text)

    def _split_error_message(self, error: object) -> tuple[str, str | None]:
        fallback = "Bilinmeyen hata." if self.current_language == "TR" else "Unknown error."
        text = str(error or "").strip()
        if not text:
            return fallback, None
        trace_marker = "Traceback (most recent call last):"
        details = None
        if trace_marker in text:
            text, traceback_text = text.split(trace_marker, 1)
            details = f"{trace_marker}{traceback_text}".strip()
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        reason = lines[0] if lines else fallback
        if details is None and len(lines) > 1:
            details = "\n".join(lines[1:]).strip() or None
        return reason, details

    def _show_error_popup(self, window_title: str, headline: str, error: object) -> None:
        reason, details = self._split_error_message(error)
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Critical)
        dialog.setWindowTitle(window_title)
        dialog.setText(headline)
        dialog.setInformativeText(reason)
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
        if details:
            dialog.setDetailedText(details)
        dialog.exec()

    def _report_error(self, status_message: str, window_title: str, headline: str, error: object) -> None:
        reason, _details = self._split_error_message(error)
        self.status.setText(status_message.format(reason=reason))
        self._show_error_popup(window_title, headline, error)

    def _global_dropdown_style(self) -> str:
        arrow_path = resource_path("dropdown_chevron.xpm").as_posix()
        return (
            "QComboBox { background: #FFFFFF; color: #18212F; "
            "border: 1px solid #B8C3D1; border-radius: 4px; "
            "padding: 2px 20px 2px 6px; font-size: 10pt; "
            "min-height: 22px; max-height: 22px; }"
            "QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; "
            "width: 18px; border: none; background: transparent; }"
            f"QComboBox::down-arrow {{ image: url(\"{arrow_path}\"); border: 0px; "
            "width: 12px; height: 12px; margin-right: 4px; }}"
            "QComboBox:hover { background: #FFFFFF; border: 1px solid #909EB1; }"
            "QComboBox::drop-down:hover { background: transparent; }"
            "QComboBox:focus { border: 1px solid #7F8B9D; background: #FCFDFF; }"
            "QComboBox:disabled { background: #ECF1F7; color: #8B98A9; "
            "border: 1px solid #D5DFEA; }"
            "QComboBox:disabled::drop-down { background: transparent; }"
            "QComboBox QAbstractItemView { background: #FFFFFF; color: #18212F; "
            "border: 1px solid #D5DFEA; border-radius: 4px; selection-background-color: #DEE4D6; "
            "selection-color: #0F172A; outline: 0px; padding: 4px; }"
            "QComboBox QAbstractItemView::item { min-height: 24px; padding: 4px 10px; "
            "border-radius: 8px; font-size: 10pt; }"
            "QComboBox QAbstractItemView::item:hover { background: #EEF4FF; }"
        )

    def _global_line_edit_style(self) -> str:
        return (
            "QLineEdit { background: #FFFFFF; color: #18212F; border: 1px solid #B8C3D1; "
            "border-radius: 4px; padding: 0px 10px; font-size: 10pt; "
            "selection-background-color: #DBEAFE; min-height: 18px; max-height: 18px; }"
            "QLineEdit:focus { background: #FCFDFF; border: 1px solid #7F8B9D; }"
            "QLineEdit:disabled { background: #ECF1F7; color: #8B98A9; border: 1px solid #D5DFEA; }"
        )

    def _global_spinbox_style(self) -> str:
        return (
            "QSpinBox { background: #FFFFFF; color: #18212F; border: 1px solid #B8C3D1; "
            "border-radius: 4px; padding: 0px 10px; font-size: 10pt; min-height: 20px; max-height: 20px; }"
            "QSpinBox:focus { background: #FCFDFF; border: 1px solid #7F8B9D; }"
            "QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: none; }"
        )

    def _apply_global_form_control_style(self) -> None:
        dropdown_style = self._global_dropdown_style()
        for combo in self.findChildren(QComboBox):
            combo.setStyleSheet(dropdown_style)
            combo.setMinimumSize(108, 28)
            combo.setMaximumSize(108, 28)
            combo.setFixedSize(108, 28)
            combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            _fit_combo_popup_width(combo)
        navigation_buttons = set()
        for frame_name in ("main_tabs_frame", "sub_tabs_frame"):
            frame = getattr(self, frame_name, None)
            if frame is not None:
                navigation_buttons.update(frame.findChildren(QPushButton))
        for button in self.findChildren(QPushButton):
            if button in navigation_buttons:
                continue
            button.setFixedHeight(28)
        line_edit_style = self._global_line_edit_style()
        for line_edit in self.findChildren(QLineEdit):
            if hasattr(line_edit, "_apply_label_style") and hasattr(line_edit, "_is_editing"):
                if not getattr(line_edit, "_is_editing", False):
                    line_edit._apply_label_style()
                continue
            line_edit.setMinimumHeight(22)
            line_edit.setMaximumHeight(22)
            line_edit.setStyleSheet(line_edit_style)
        spinbox_style = self._global_spinbox_style()
        for spinbox in self.findChildren(QSpinBox):
            spinbox.setMinimumHeight(22)
            spinbox.setMaximumHeight(22)
            spinbox.setStyleSheet(spinbox_style)

    # ── UI builders ───────────────────────────────────────────────────────











































    # ── Model actions ─────────────────────────────────────────────────────
    def _is_mesh_input_key(self, key: str) -> bool:
        return key.endswith("_mesh")

    def mesh_points_to_percent(self, points: float) -> int:
        min_points = float(self.mesh_quality_min_points)
        mid_points = float(self.mesh_quality_mid_points)
        max_points = float(self.mesh_quality_max_points)
        points = min(max(float(points), min_points), max_points)
        if points <= mid_points:
            low_span = max(mid_points - min_points, 1.0)
            return int(round(((points - min_points) / low_span) * 50.0))
        high_span = max(max_points - mid_points, 1.0)
        return int(round(50.0 + ((points - mid_points) / high_span) * 50.0))

    def _mesh_percent_to_points_v2(self, percent: float) -> int:
        min_points = float(self.mesh_quality_min_points)
        legacy_max_points = 52.0
        percent = min(max(float(percent), 0.0), 100.0)
        return int(round(min_points + ((legacy_max_points - min_points) * (percent / 100.0))))

    def mesh_percent_to_points(self, percent: float) -> int:
        min_points = float(self.mesh_quality_min_points)
        mid_points = float(self.mesh_quality_mid_points)
        max_points = float(self.mesh_quality_max_points)
        percent = min(max(float(percent), 0.0), 100.0)
        if percent <= 50.0:
            low_span = max(mid_points - min_points, 1.0)
            return int(round(min_points + (low_span * (percent / 50.0))))
        high_span = max(max_points - mid_points, 1.0)
        return int(round(mid_points + (high_span * ((percent - 50.0) / 50.0))))

    def get_val(self, key: str) -> float:
        widget = self.inputs[key]
        text = widget.text()
        return float(text) if text else 0.0

    def _sandwich_values(self, mode: str) -> dict:
        toggle = self.inputs.get(f"{mode}_sandwich_en")
        thickness_key = f"{mode}_sandwich_thk"
        thickness = self.get_val(thickness_key) if thickness_key in self.inputs else 0.0
        enabled = bool(toggle is not None and hasattr(toggle, "isChecked") and toggle.isChecked())
        return {
            "sandwich_enabled": enabled,
            "sandwich_thickness": thickness,
        }

    def _with_sandwich(self, mode: str, values: dict) -> dict:
        values.update(self._sandwich_values(mode))
        return values

    def _apply_boundary_dimensions(self, values: dict) -> dict:
        boundary = values.get("boundary", "Cuboid")
        radius = max(float(values.get("radius", 0.0)), 0.0)
        if boundary == "Cylindrical":
            diameter = max(radius * 2.0, 1e-6)
            values["length"] = diameter
            values["width"] = diameter
        elif boundary == "Spherical":
            diameter = max(radius * 2.0, 1e-6)
            values["length"] = diameter
            values["width"] = diameter
            values["height"] = diameter
        return values

    def _boundary_combo_widgets(self) -> list[QComboBox]:
        widgets = []
        for key, widget in self.inputs.items():
            if key.endswith("_bound") and isinstance(widget, (QComboBox, _NoScrollComboBox)):
                widgets.append(widget)
        return widgets

    def _sync_imported_geometry_boundary_options(self, auto_select: bool = False) -> None:
        previous_label = self.imported_geometry_boundary_label
        current_label = self.imported_geometry.name if self.imported_geometry is not None else None
        self.imported_geometry_boundary_label = current_label
        base_items = ["Cuboid", "Cylindrical", "Spherical"]

        for combo in self._boundary_combo_widgets():
            selected = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(base_items)
            if current_label:
                combo.addItem(current_label)
            target = current_label if auto_select and current_label else selected
            if target == previous_label and previous_label and current_label is None:
                target = "Cuboid"
            index = combo.findText(target)
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.blockSignals(False)

        for mode in self.all_modes:
            if f"{mode}_bound" in self.inputs:
                self.update_radius_state(mode)

    def _is_fusion_mode(self, mode: str) -> bool:
        return mode in FUSION_METHOD_DEFAULTS

    def _sequential_mode_prefix(self, mode: str) -> str:
        if mode == "Hybrid":
            return "hybrid"
        if self._is_fusion_mode(mode):
            slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in mode).strip("_")
            return f"fusion_{slug}"
        return mode.lower()

    def _sequential_mode_state(self, mode: str) -> dict:
        prefix = self._sequential_mode_prefix(mode)
        return {
            "count_input_attr": f"{prefix}_count_input",
            "structure_widgets_attr": f"{prefix}_region_widgets",
            "merge_widgets_attr": f"{prefix}_merge_widgets",
        }

    def switch_main_tab(self, main_tab_id: str) -> None:
        if main_tab_id not in self.sub_tabs_by_main:
            return
        self.current_main_tab = main_tab_id
        self.page_builder.refresh_lattice_family_ui()
        available_modes = self.sub_tabs_by_main[main_tab_id]
        if self.current_mode not in available_modes:
            self.current_mode = available_modes[0]
        self.navigation_builder.refresh_sub_tabs()
        self.switch_sub_tab(self.current_mode, refresh_tabs=False)

    def switch_sub_tab(self, mode: str, refresh_tabs: bool = True) -> None:
        if mode not in self.page_index_by_mode:
            return
        if self.visual_preview_active:
            self._hide_visual_preview()
            if self.current_model is None:
                self.preview_hint.show()
        self.current_mode = mode
        self.live_preview_mode = mode
        self._ensure_mode_page(mode)
        self.stacked_widget.setCurrentIndex(self.page_index_by_mode[mode])
        if mode == "Region Studio":
            self.page_builder._region_studio_refresh_table()
        elif mode == "Contacts":
            self.page_builder._region_contacts_refresh()
        self._sync_sticky_mesh_control()
        if refresh_tabs:
            self.navigation_builder.refresh_sub_tabs()
        else:
            self.navigation_builder._apply_tab_styles()
        self._apply_mode_panel_width(mode)
        self.status.setText(self.tr("ready"))

    def _apply_mode_panel_width(self, mode: str) -> None:
        if not hasattr(self, "_set_input_panel_width"):
            return
        if mode in {"Region Studio", "Contacts"}:
            self._auto_region_panel_width = True
            self._programmatic_panel_resize = True
            try:
                self._set_input_panel_width(430, update_controls=True)
            finally:
                self._programmatic_panel_resize = False
        elif getattr(self, "_auto_region_panel_width", False):
            self._auto_region_panel_width = False
            self._programmatic_panel_resize = True
            try:
                self._set_input_panel_width(getattr(self, "left_panel_default_width", 500), update_controls=True)
            finally:
                self._programmatic_panel_resize = False

    def _sync_sticky_mesh_control(self) -> None:
        widget = self.inputs.get(f"{self.current_mode}_mesh")
        if widget is None or not hasattr(self, "sticky_mesh_input"):
            return
        try:
            value = int(float(widget.text()))
        except Exception:
            value = int(self.sticky_mesh_input.value())
        self.sticky_mesh_input.blockSignals(True)
        self.sticky_mesh_input.setValue(value)
        self.sticky_mesh_input.blockSignals(False)

    def _on_sticky_mesh_changed(self, value: int) -> None:
        widget = self.inputs.get(f"{self.current_mode}_mesh")
        if widget is None:
            return
        widget.setText(str(int(value)))

    def _collect_mode_values(self, mode: str) -> dict:
        if mode == "Waffle Slabs":
            return self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": "Cuboid",
                "radius": 0.0,
                "plate_thickness": self.get_val("waffle_top_thickness"),
                "rib_width": self.get_val("waffle_rib_width"),
                "rib_depth": self.get_val("waffle_rib_depth"),
                "spacing_x": self.get_val("waffle_spacing_x"),
                "spacing_y": self.get_val("waffle_spacing_y"),
                "edge_margin": self.get_val("waffle_edge_margin"),
                "pattern_repeat_x": self.get_val(f"{mode}_pattern_repeat_x"),
                "pattern_repeat_y": self.get_val(f"{mode}_pattern_repeat_y"),
                "tpms": mode,
                "lattice_family": "plate",
            })
        if mode == "Folded Plate Structures":
            return self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": "Cuboid",
                "radius": 0.0,
                "plate_thickness": self.get_val("folded_thickness"),
                "fold_count": self.get_val("folded_count"),
                "fold_amplitude": self.get_val("folded_amplitude"),
                "pattern_repeat_x": self.get_val(f"{mode}_pattern_repeat_x"),
                "pattern_repeat_y": self.get_val(f"{mode}_pattern_repeat_y"),
                "tpms": mode,
                "lattice_family": "plate",
            })
        if mode == "Shell Structures":
            return self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": "Cuboid",
                "radius": 0.0,
                "plate_thickness": self.get_val("shell_thickness"),
                "shell_type": self.inputs["shell_type"].currentText(),
                "shell_rise": self.get_val("shell_rise"),
                "pattern_repeat_x": self.get_val(f"{mode}_pattern_repeat_x"),
                "pattern_repeat_y": self.get_val(f"{mode}_pattern_repeat_y"),
                "tpms": mode,
                "lattice_family": "plate",
            })
        if mode == "Custom Field":
            return self._apply_boundary_dimensions(self._with_sandwich(mode, {
                "length": self.get_val("Custom Field_lx"),
                "width": self.get_val("Custom Field_ly"),
                "height": self.get_val("Custom Field_lz"),
                "mesh": self.get_val("Custom Field_mesh"),
                "boundary": self.inputs["Custom Field_bound"].currentText(),
                "radius": self.get_val("Custom Field_radius"),
                "cell": self.get_val("cf_cell"),
                "density": self.get_val("cf_density"),
                "tpms": "Custom Field",
                "custom_name": self.inputs["cf_name"].text().strip() or "Custom Field",
                "custom_enabled": True,
                "custom_equation": self.inputs["Custom Field_custom_eq"].toPlainText().strip(),
                "custom_parameters": self.inputs["cf_params"].toPlainText(),
            }))
        if mode == "Voronoi Cell":
            return self._apply_boundary_dimensions(self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": self.inputs[f"{mode}_bound"].currentText(),
                "radius": self.get_val(f"{mode}_radius"),
                "cell": self.get_val(f"{mode}_cell"),
                "density": self.get_val(f"{mode}_dens"),
                "seed_count": self.get_val("Voronoi_seed_count"),
                "random_seed": self.get_val("Voronoi_random_seed"),
                "tpms": mode,
                "lattice_family": "porous",
            }))
        if mode == "Advanced Voronoi":
            return self._apply_boundary_dimensions(self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": self.inputs[f"{mode}_bound"].currentText(),
                "radius": self.get_val(f"{mode}_radius"),
                "cell": self.get_val(f"{mode}_cell"),
                "density": self.get_val(f"{mode}_dens"),
                "seed_count": self.get_val("Advanced Voronoi_seed_count"),
                "random_seed": self.get_val("Advanced Voronoi_random_seed"),
                "weight_scale": self.get_val("Advanced Voronoi_weight_scale"),
                "centroidal_iterations": self.get_val("Advanced Voronoi_centroidal_iterations"),
                "weighted_voronoi": self.inputs["Advanced Voronoi_weighted"].isChecked(),
                "centroidal_voronoi": self.inputs["Advanced Voronoi_centroidal"].isChecked(),
                "tpms": mode,
                "lattice_family": "porous",
            }))
        if mode == "Stochastic Foam":
            return self._apply_boundary_dimensions(self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": self.inputs[f"{mode}_bound"].currentText(),
                "radius": self.get_val(f"{mode}_radius"),
                "cell": self.get_val(f"{mode}_cell"),
                "density": self.get_val(f"{mode}_dens"),
                "foam_sigma": self.get_val("Stochastic_sigma"),
                "random_seed": self.get_val("Stochastic_random_seed"),
                "tpms": mode,
                "lattice_family": "porous",
            }))
        if self._is_fusion_mode(mode):
            state = self._sequential_mode_state(mode)
            structure_widgets = getattr(self, state["structure_widgets_attr"], [])
            merge_widgets = getattr(self, state["merge_widgets_attr"], [])
            structures = []
            for region in structure_widgets:
                fam_text = region["family"].currentText().strip().lower()
                fam_key = "porous" if fam_text == "porous" else ("auxetic" if fam_text == "auxetic" else ("lattice" if fam_text == "lattice" else "tpms"))
                try:
                    dens = float(region["density"].text() or "30")
                except ValueError:
                    dens = 30.0
                structures.append({
                    "name": region["name"].text().strip() or (region["tpms"].currentData() or region["tpms"].currentText()),
                    "family": fam_key,
                    "tpms": region["tpms"].currentData() or region["tpms"].currentText(),
                    "density": dens,
                    "custom_enabled": region["custom"].isChecked(),
                    "custom_equation": region["eq"].toPlainText().strip(),
                    "color": self._sequential_structure_color(region, len(structures)),
                })
            merge_regions = []
            for merge in merge_widgets:
                parameters = {}
                for key, control in merge.get("param_widgets", {}).items():
                    if isinstance(control, (QComboBox, _NoScrollComboBox)):
                        parameters[key] = control.currentText()
                    elif isinstance(control, QDoubleSpinBox):
                        parameters[key] = float(control.value())
                    else:
                        try:
                            parameters[key] = float(control.text())
                        except ValueError:
                            parameters[key] = control.text()
                method_display = merge["method"].currentData() or merge["method"].currentText()
                merge_regions.append({
                    "method": merge_method_key_from_display(str(method_display)),
                    "contact_tolerance": float(merge.get("tolerance").value()) if merge.get("tolerance") is not None else 0.0,
                    "interphase_enabled": bool(merge.get("interphase_enabled").isChecked()) if merge.get("interphase_enabled") is not None else False,
                    "interphase_thickness": float(merge.get("interphase_thickness").value()) if merge.get("interphase_thickness") is not None else 0.0,
                    "interphase_family": str(merge.get("interphase_family").currentText()).strip().lower() if merge.get("interphase_family") is not None else "solid",
                    "interphase_structure": merge.get("interphase_structure").currentData() or merge.get("interphase_structure").currentText() if merge.get("interphase_structure") is not None else "Solid",
                    "interphase_cell": float(merge.get("interphase_cell").text() or 1.0) if merge.get("interphase_cell") is not None else 1.0,
                    "interphase_density": float(merge.get("interphase_density").text() or 30.0) if merge.get("interphase_density") is not None else 30.0,
                    "parameters": parameters,
                })
            n = len(structures)
            avg_density = sum(r["density"] for r in structures) / max(n, 1)
            return self._apply_boundary_dimensions(self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": self.inputs[f"{mode}_bound"].currentText(),
                "radius": self.get_val(f"{mode}_radius"),
                "cell": self.get_val(f"{mode}_cell"),
                "density": avg_density,
                "merge_axis": self.inputs[f"{mode}_axis"].currentText(),
                "structures": structures,
                "merge_regions": merge_regions,
                "tpms": mode,
                "lattice_family": "fusion",
            }))
        if mode in ADVANCED_POROUS_MODES:
            generator = get_advanced_porous_generator(mode)
            values = self._apply_boundary_dimensions(self._with_sandwich(mode, {
                "length": self.get_val(f"{mode}_lx"),
                "width": self.get_val(f"{mode}_ly"),
                "height": self.get_val(f"{mode}_lz"),
                "mesh": self.get_val(f"{mode}_mesh"),
                "boundary": self.inputs[f"{mode}_bound"].currentText(),
                "radius": self.get_val(f"{mode}_radius"),
                "density": self.get_val(f"{mode}_dens"),
                "tpms": mode,
                "lattice_family": "porous",
            }))
            for parameter in generator.parameter_definitions():
                values[parameter.key] = self.get_val(f"{mode}_{parameter.key}")
                values[f"advanced_param_{parameter.key}"] = values[parameter.key]
            return values

        family_modes = {"Auxetic", "Gradient", "Hybrid", "Anisotropic", "Graded", "Shift", "Hierarchic", "Normal"}
        if self.current_main_tab == "auxetic" and mode in family_modes:
            lattice_family = "auxetic"
        elif self.current_main_tab == "lattice" and mode in family_modes:
            lattice_family = "lattice"
        else:
            lattice_family = "tpms"

        values = {
            "length":         self.get_val(f"{mode}_lx"),
            "width":          self.get_val(f"{mode}_ly"),
            "height":         self.get_val(f"{mode}_lz"),
            "mesh":           self.get_val(f"{mode}_mesh"),
            "boundary":       self.inputs[f"{mode}_bound"].currentText(),
            "radius":         self.get_val(f"{mode}_radius"),
            "lattice_family": lattice_family,
        }
        type_widget = self.inputs.get(f"{mode}_type")
        if type_widget is not None:
            values["tpms"] = type_widget.currentText()
        custom_enabled_widget = self.inputs.get(f"{mode}_custom_enabled")
        custom_eq_widget = self.inputs.get(f"{mode}_custom_eq")
        if custom_enabled_widget is not None and custom_eq_widget is not None:
            values["custom_enabled"] = custom_enabled_widget.isChecked()
            values["custom_equation"] = custom_eq_widget.toPlainText().strip()

        twist_enabled_widget = self.inputs.get(f"{mode}_twist_enabled")
        after_twist_widget = self.inputs.get(f"{mode}_twist_after_generated")
        twist_enabled = bool(twist_enabled_widget is not None and twist_enabled_widget.isChecked())
        after_twist_enabled = bool(after_twist_widget is not None and after_twist_widget.isChecked())
        if twist_enabled or after_twist_enabled:
            twist_system = self.page_builder._coordinate_system_for_mode(mode)
            twist_axes = self.page_builder._twist_axes_for_system(twist_system)
            values["twist_enabled"] = twist_enabled
            values["twist_system"] = twist_system
            values["twist_after_generated"] = after_twist_enabled
            values["twist_components"] = {
                axis_key: self.get_val(f"{mode}_twist_{index}")
                for index, (axis_key, _label_key) in enumerate(twist_axes)
            }

        if mode == "Anisotropic":
            values.update({
                "cell_x":  self.get_val("aniso_cx"),
                "cell_y":  self.get_val("aniso_cy"),
                "cell_z":  self.get_val("aniso_cz"),
                "density": self.get_val("aniso_dens"),
            })
        elif mode == "Gradient":
            gmode = getattr(self, "_gradient_mode", "density")  # set by mode_pages toggle
            values.update({
                "cell":          self.get_val("g_cell"),
                "gradient_mode": gmode,
                "gradient_coord_system": getattr(self, "_gradient_coord_system", "cartesian"),
                "gradient_helical_enabled": self.inputs["g_helical_en"].isChecked(),
                "gradient_helical_turns": self.get_val("g_helical_turns"),
                "gradient_helical_soft": self.inputs["g_helical_soft"].isChecked(),
                "gradient_helical_softness": self.get_val("g_helical_softness"),
                "cp_density":    self.get_val("g_cp_dens") if gmode == "cell_pitch" else 30.0,
                "grad_x":  self.inputs["g_x_en"].isChecked(),
                "x_start": self.get_val("g_x_s"),
                "x_end":   self.get_val("g_x_e"),
                "grad_y":  self.inputs["g_y_en"].isChecked(),
                "y_start": self.get_val("g_y_s"),
                "y_end":   self.get_val("g_y_e"),
                "grad_z":  self.inputs["g_z_en"].isChecked(),
                "z_start": self.get_val("g_z_s"),
                "z_end":   self.get_val("g_z_e"),
            })
        elif mode == "Graded":
            values.update({
                "density":    self.get_val("gr_dens"),
                "grade_mode": getattr(self, "graded_mode_value", "mm"),
                "gr_xs": self.get_val("gr_xs"),
                "gr_xe": self.get_val("gr_xe"),
                "gr_ys": self.get_val("gr_ys"),
                "gr_ye": self.get_val("gr_ye"),
                "gr_zs": self.get_val("gr_zs"),
                "gr_ze": self.get_val("gr_ze"),
            })
        elif mode == "Hybrid":
            structures = []
            for r in getattr(self, "hybrid_region_widgets", []):
                if self.current_main_tab == "lattice":
                    family_key = "lattice"
                elif self.current_main_tab == "auxetic":
                    family_key = "auxetic"
                else:
                    family_key = "tpms"
                structures.append({
                    "name":            r["name"].text().strip() or (r["tpms"].currentData() or r["tpms"].currentText()),
                    "family":          family_key,
                    "tpms":            r["tpms"].currentData() or r["tpms"].currentText(),
                    "custom_enabled":  r["custom"].isChecked(),
                    "custom_equation": r["eq"].toPlainText().strip(),
                    "density":         float(r["density"].text() or "30"),
                    "color":           self._sequential_structure_color(r, len(structures)),
                })
            merge_regions = []
            for merge in getattr(self, "hybrid_merge_widgets", []):
                parameters = {}
                for key, control in merge.get("param_widgets", {}).items():
                    if isinstance(control, (QComboBox, _NoScrollComboBox)):
                        parameters[key] = control.currentText()
                    elif isinstance(control, QDoubleSpinBox):
                        parameters[key] = float(control.value())
                    else:
                        try:
                            parameters[key] = float(control.text())
                        except ValueError:
                            parameters[key] = control.text()
                method_display = merge["method"].currentData() or merge["method"].currentText()
                merge_regions.append({
                    "method": merge_method_key_from_display(str(method_display)),
                    "contact_tolerance": float(merge.get("tolerance").value()) if merge.get("tolerance") is not None else 0.0,
                    "interphase_enabled": bool(merge.get("interphase_enabled").isChecked()) if merge.get("interphase_enabled") is not None else False,
                    "interphase_thickness": float(merge.get("interphase_thickness").value()) if merge.get("interphase_thickness") is not None else 0.0,
                    "interphase_family": str(merge.get("interphase_family").currentText()).strip().lower() if merge.get("interphase_family") is not None else "solid",
                    "interphase_structure": merge.get("interphase_structure").currentData() or merge.get("interphase_structure").currentText() if merge.get("interphase_structure") is not None else "Solid",
                    "interphase_cell": float(merge.get("interphase_cell").text() or 1.0) if merge.get("interphase_cell") is not None else 1.0,
                    "interphase_density": float(merge.get("interphase_density").text() or 30.0) if merge.get("interphase_density") is not None else 30.0,
                    "parameters": parameters,
                })
            values.update({
                "cell":         self.get_val("hy_cell"),
                "merge_axis":   self.inputs["hy_axis"].currentText(),
                "structures":   structures,
                "merge_regions": merge_regions,
            })
        elif mode == "Hierarchic":
            secondary_family = self.inputs["hi_family2"].currentText().strip().lower()
            values.update({
                "cell":            self.get_val("hi_c1"),
                "density":         self.get_val("hi_dens"),
                "primary_cell":    self.get_val("hi_c1"),
                "secondary_cell":  self.get_val("hi_c2"),
                "blend_ratio":     self.get_val("hi_blend"),
                "secondary_family": "porous" if secondary_family == "porous" else ("auxetic" if secondary_family == "auxetic" else ("lattice" if secondary_family == "lattice" else "tpms")),
                "tpms_secondary":  self.inputs["hi_type2"].currentText(),
            })
        elif mode == "Shift":
            values.update({
                "cell":        self.get_val("Shift_cell"),
                "density":     self.get_val("Shift_dens"),
                "shift_angle": self.get_val("shift_angle"),
                "shift_axis":  self.inputs["shift_axis"].currentText(),
            })
        elif mode == "Auxetic":
            values.update({
                "cell":    self.get_val("Auxetic_cell"),
                "density": self.get_val("Auxetic_dens"),
                "tpms":    self.inputs[f"{mode}_type"].currentText(),
            })
        else:
            values.update({
                "cell":    self.get_val("Normal_cell"),
                "density": self.get_val("Normal_dens"),
            })

        return self._apply_boundary_dimensions(self._with_sandwich(mode, values))

    def register_live_preview_widget(self, widget, mode: str) -> None:
        def schedule():
            self.schedule_live_preview(mode)

        if isinstance(widget, QLineEdit):
            widget.textChanged.connect(lambda _text: schedule())
        elif isinstance(widget, QPlainTextEdit):
            widget.textChanged.connect(schedule)
        elif isinstance(widget, QCheckBox):
            widget.toggled.connect(lambda _checked: schedule())
        elif isinstance(widget, QPushButton) and widget.isCheckable():
            widget.toggled.connect(lambda _checked: schedule())
        elif isinstance(widget, QSlider):
            widget.valueChanged.connect(lambda _value: schedule())
        elif isinstance(widget, QDoubleSpinBox):
            widget.valueChanged.connect(lambda _value: schedule())
        elif isinstance(widget, (QComboBox, _NoScrollComboBox)):
            widget.currentTextChanged.connect(lambda _text: schedule())

    def schedule_slider_preview(self, mode: str) -> None:
        if self.current_mode != mode:
            return
        self.slider_preview_mode = mode
        self.slider_preview_timer.start()

    def _run_slider_preview(self) -> None:
        mode = self.slider_preview_mode
        if not mode:
            return
        self.run_generator(mode, preview=True)

    def schedule_live_preview(self, mode: str) -> None:
        if mode == "Custom Field":
            live_toggle_key = "cf_live_preview"
        else:
            live_toggle_key = f"{mode}_live_preview"
        live_toggle = self.inputs.get(live_toggle_key)
        if not live_toggle or not live_toggle.isChecked():
            self._live_preview_reset_pending.discard(mode)
            if self.visual_preview_active:
                self._hide_visual_preview()
                if self.current_model is None:
                    self.preview_hint.show()
            return
        if self.current_mode != mode:
            return
        sender = self.sender()
        if sender is live_toggle:
            self._live_preview_reset_pending.add(mode)
        self.live_preview_mode = mode
        self.live_preview_timer.start()

    def _run_live_preview(self) -> None:
        mode = self.live_preview_mode
        if not mode:
            return
        self.run_generator(mode, preview=True)

    def _cacheable_values(self, values: dict) -> dict:
        def _sanitize(value):
            if isinstance(value, np.ndarray):
                return value.tolist()
            if isinstance(value, dict):
                return {k: _sanitize(v) for k, v in value.items() if k != "imported_geometry"}
            if isinstance(value, list):
                return [_sanitize(v) for v in value]
            if hasattr(value, "path") and hasattr(value, "name"):
                return {"path": getattr(value, "path", ""), "name": getattr(value, "name", "")}
            return value

        return {key: _sanitize(value) for key, value in values.items() if key != "imported_geometry"}

    def _sequential_structure_color(self, widget: dict, index: int) -> str:
        default_colors = ["#E53935", "#1E88E5", "#43A047", "#FDD835", "#8E24AA", "#FB8C00", "#00ACC1", "#3949AB"]
        chip = widget.get("color_chip") if isinstance(widget, dict) else None
        if chip is not None:
            value = chip.property("structure_color")
            if isinstance(value, str) and value:
                return value
        if isinstance(widget, dict):
            value = widget.get("color")
            if isinstance(value, str) and value:
                return value
        return default_colors[index % len(default_colors)]

    def _build_model_cache_key(self, mode: str, values: dict, mesh_pts_override: int | None) -> str:
        payload = {
            "mode": mode,
            "mesh_override": mesh_pts_override,
            "point_budget": values.get("_point_budget"),
            "values": self._cacheable_values(values),
            "imported_geometry_path": self.imported_geometry.path if self.imported_geometry else None,
        }
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def _mesh_points_for_run(self, values: dict, preview: bool) -> int | None:
        if preview:
            return min(int(max(values.get("mesh", self.preview_mesh_points), 8)), self.preview_mesh_points)
        return None

    def _point_budget_for_run(self, preview: bool) -> int | None:
        return self.preview_point_budget if preview else None

    def _hide_visual_preview(self) -> None:
        self.visual_preview_active = False
        if hasattr(self, "preview_image_label"):
            self.preview_image_label.clear()
            self.preview_image_label.hide()
        if hasattr(self, "preview_vtk_widget"):
            self.preview_vtk_widget.show()
        self._update_gradient_button_state()

    def _show_visual_preview(self, pixmap: QPixmap, caption: str) -> None:
        if hasattr(self, "preview_image_label"):
            self.preview_image_label.setPixmap(pixmap)
            self.preview_image_label.show()
        if hasattr(self, "preview_vtk_widget"):
            self.preview_vtk_widget.hide()
        self.visual_preview_active = True
        self.preview_hint.setText(caption)
        self.preview_hint.show()
        self._update_gradient_button_state()

    def _build_pyvista_mesh(self, model) -> None:
        import pyvista as pv

        verts = np.asarray(model.vertices, dtype=float)
        padding = np.full((len(model.faces), 1), 3)
        faces_pv = np.hstack([padding, model.faces]).flatten()
        self.current_mesh = pv.PolyData(verts, faces_pv)

    def _update_gradient_button_state(self) -> None:
        available = self.current_model is not None and not self.visual_preview_active
        scalar_available = bool(available and self._gradient_data_available())
        self.gradient_button.blockSignals(True)
        self.gradient_button.setEnabled(scalar_available)
        if not scalar_available:
            self.gradient_enabled = False
            self.gradient_button.setChecked(False)
            self.gradient_button.setToolTip(
                self.tr("gradient_unavailable") if not available else "No scalar field is available for this model."
            )
        else:
            self.gradient_button.setChecked(self.gradient_enabled)
            self.gradient_button.setToolTip(self.tr("gradient_tooltip"))
        self.gradient_button.blockSignals(False)
        field_button = getattr(self, "field_view_button", None)
        if field_button is not None:
            field_available = scalar_available
            field_button.blockSignals(True)
            field_button.setEnabled(field_available)
            if not field_available:
                self.field_view_enabled = False
                field_button.setChecked(False)
                field_button.setToolTip("No scalar field is available for this model.")
            else:
                field_button.setChecked(self.field_view_enabled)
                field_button.setToolTip("Show the generated scalar field colors.")
            field_button.blockSignals(False)

    def toggle_gradient_overlay(self, checked: bool) -> None:
        self.gradient_enabled = checked
        if checked and getattr(self, "field_view_enabled", False):
            self.field_view_enabled = False
            if hasattr(self, "field_view_button"):
                self.field_view_button.blockSignals(True)
                self.field_view_button.setChecked(False)
                self.field_view_button.blockSignals(False)
        if hasattr(self, "field_view_button"):
            self.field_view_button.setEnabled(bool(self._gradient_data_available()))
        if self.current_model is not None:
            self._schedule_scalar_overlay_render()

    def toggle_field_view_overlay(self, checked: bool) -> None:
        self.field_view_enabled = checked
        if checked and self.gradient_enabled:
            self.gradient_enabled = False
            self.gradient_button.blockSignals(True)
            self.gradient_button.setChecked(False)
            self.gradient_button.blockSignals(False)
        if self.current_model is not None:
            self._schedule_scalar_overlay_render()

    def _schedule_scalar_overlay_render(self) -> None:
        if getattr(self, "_scalar_overlay_render_pending", False):
            return
        self._scalar_overlay_render_pending = True
        self.status.setText("Preparing scalar view...")
        QApplication.processEvents()

        def render_later() -> None:
            self._scalar_overlay_render_pending = False
            self.apply_render_settings(reset_camera=False)
            self._set_scalar_overlay_status()

        QTimer.singleShot(0, render_later)

    def _set_scalar_overlay_status(self) -> None:
        if not (self.gradient_enabled or self.field_view_enabled) or self.current_mesh is None:
            self.status.setText(self.tr("ready"))
            return
        try:
            values, vmin, vmax = self._cached_gradient_values_for_vertices(self.current_mesh)
            label = getattr(self.current_model, "visualization_label", None) or "Scalar field"
            mode = "Field" if self.field_view_enabled else "Gradient"
            if values.size and float(np.ptp(values)) <= 1e-9:
                self.status.setText(f"{mode}: {label} is constant ({float(values[0]):.4g}); visible color change is limited.")
            else:
                self.status.setText(f"{mode}: {label} [{float(vmin):.4g} - {float(vmax):.4g}]")
        except Exception:
            self.status.setText(self.tr("ready"))

    def _render_current_model(self, mode: str, preview: bool) -> None:
        if mode in {"Region Studio", "Contacts"}:
            self.gradient_enabled = False
            self.field_view_enabled = False
        self._hide_visual_preview()
        had_existing_mesh = self.current_mesh is not None
        self._build_pyvista_mesh(self.current_model)
        self._update_gradient_button_state()
        reset_camera = (not had_existing_mesh) or (preview and mode in self._live_preview_reset_pending)
        self.apply_render_settings(reset_camera=reset_camera)
        self._live_preview_reset_pending.discard(mode)
        self.preview_hint.hide()

        stats = self.current_model.stats
        profile = getattr(self.current_model, "profile", {})
        total_s = profile.get("total", 0.0)
        descriptor = (
            UI_LABELS[self.current_language]["custom_active"]
            if f"{mode}_custom_enabled" in self.inputs and self.inputs[f"{mode}_custom_enabled"].isChecked()
            else self.current_model.description
        )
        if preview:
            self.status.setText(
                f"{self.current_model.title} | Preview | Density: {stats.relative_density * 100:.2f}% | "
                f"Porosity: {stats.porosity * 100:.2f}% | Time: {total_s:.2f}s"
            )
        else:
            timing_summary = ""
            if profile:
                timing_summary = (
                    f" | Time: {total_s:.2f}s"
                    f" (grid {profile.get('grid', 0.0):.2f}s, field {profile.get('field', 0.0):.2f}s,"
                    f" thickness {profile.get('thickness', 0.0):.2f}s, mesh {profile.get('mesh_extract', 0.0):.2f}s)"
                )
            self.status.setText(
                UI_LABELS[self.current_language]["stats_format"].format(
                    title=self.current_model.title,
                    description=descriptor,
                    density=stats.relative_density * 100,
                    porosity=stats.porosity * 100,
                    area=stats.surface_area,
                    volume=stats.solid_volume,
                )
                + timing_summary
            )

    def _next_generation_id(self) -> int:
        self._generation_counter += 1
        return self._generation_counter

    def _prepare_generation_request(self, mode: str, preview: bool) -> dict:
        if mode == "Region Studio":
            self.page_builder._region_studio_generate(preview=preview)
            return {}
        values = self._collect_mode_values(mode)
        values["_preview"] = preview
        if self.imported_geometry is not None and values.get("boundary") == self.imported_geometry.name:
            values["imported_geometry"] = self.imported_geometry
        mesh_override = self._mesh_points_for_run(values, preview)
        point_budget = self._point_budget_for_run(preview)
        values["_point_budget"] = point_budget
        return {
            "generation_id": self._next_generation_id(),
            "mode": mode,
            "preview": preview,
            "values": values,
            "mesh_override": mesh_override,
            "point_budget": point_budget,
            "performance_profile": self.performance_profile,
            "cache_key": self._build_model_cache_key(mode, values, mesh_override),
        }

    def _queue_generation_request(self, request: dict) -> None:
        self._pending_generation_request = request
        if request["preview"]:
            self.status.setText(f"{self.mode_titles[request['mode']]} preview queued...")
        else:
            self.status.setText(f"{self.mode_titles[request['mode']]} generation queued...")

    def _start_generation_request(self, request: dict) -> None:
        cached_model = self.model_cache.get(request["cache_key"])
        if cached_model is not None:
            self.current_model = cached_model
            self._render_current_model(request["mode"], request["preview"])
            if hasattr(self, 'spinner'):
                self.spinner.hide()
            return

        self._active_generation_request = request
        self._generation_thread = QThread(self)
        from services.generation_worker import ModelGenerationWorker

        self._generation_worker = ModelGenerationWorker(request)
        self._generation_worker.moveToThread(self._generation_thread)
        self._generation_thread.started.connect(self._generation_worker.run)
        self._generation_worker.finished.connect(self._handle_generation_finished)
        self._generation_worker.failed.connect(self._handle_generation_failed)
        self._generation_worker.finished.connect(self._generation_thread.quit)
        self._generation_worker.failed.connect(self._generation_thread.quit)
        self._generation_thread.finished.connect(self._generation_worker.deleteLater)
        self._generation_thread.finished.connect(self._generation_thread.deleteLater)
        self._generation_thread.finished.connect(self._handle_generation_thread_finished)
        self._generation_thread.start()

    def _handle_generation_finished(self, generation_id: int, mode: str, preview: bool, cache_key: str, model) -> None:
        if generation_id in self._cancelled_generation_ids:
            return
        if not self._active_generation_request or self._active_generation_request["generation_id"] != generation_id:
            return
        self.model_cache[cache_key] = model
        if len(self.model_cache) > self.model_cache_limit:
            oldest_key = next(iter(self.model_cache))
            self.model_cache.pop(oldest_key, None)
        self.current_model = model
        self._render_current_model(mode, preview)

    def _handle_generation_failed(self, generation_id: int, mode: str, preview: bool, error: str) -> None:
        if generation_id in self._cancelled_generation_ids:
            return
        if not self._active_generation_request or self._active_generation_request["generation_id"] != generation_id:
            return
        reason, _details = self._split_error_message(error)
        if reason == "Generation cancelled.":
            self.status.setText(reason)
            return
        label = "preview" if preview else self.mode_titles[mode]
        if self.current_language == "TR":
            headline = f"{label} olusturulamadi."
            window_title = "Olusturma Hatasi"
        else:
            headline = f"Failed to generate {label}."
            window_title = "Generation Error"
        self._report_error(
            self.tr("error").format(mode=label, error="{reason}"),
            window_title,
            headline,
            error,
        )

    def _handle_generation_thread_finished(self) -> None:
        cancelled_request = self._active_generation_request
        self._generation_thread = None
        self._generation_worker = None
        self._active_generation_request = None
        if cancelled_request is not None:
            self._cancelled_generation_ids.discard(cancelled_request["generation_id"])
        if self._pending_generation_request is not None:
            next_request = self._pending_generation_request
            self._pending_generation_request = None
            self._generation_cancel_in_progress = False
            self._start_generation_request(next_request)
        else:
            if hasattr(self, '_progress_timer'):
                self._progress_timer.stop()
            if hasattr(self, 'spinner'):
                if self._generation_cancel_in_progress:
                    self.spinner.hide()
                else:
                    self.spinner.setValue(100)
                    QTimer.singleShot(800, self.spinner.hide)
            self._generation_cancel_in_progress = False

    def cancel_active_generation(self) -> bool:
        if self._generation_thread is None or self._active_generation_request is None:
            return False

        generation_id = self._active_generation_request["generation_id"]
        mode = self._active_generation_request["mode"]
        self._cancelled_generation_ids.add(generation_id)
        self._generation_cancel_in_progress = True
        self._pending_generation_request = None

        if self._generation_worker is not None:
            self._generation_worker.cancel()

        self._generation_thread.requestInterruption()
        self.status.setText(f"{self.mode_titles.get(mode, mode)} generation is cancelling...")
        if hasattr(self, "_progress_timer"):
            self._progress_timer.stop()
        if hasattr(self, "spinner"):
            self.spinner.hide()
        return True

    def run_generator(self, mode: str, preview: bool = False) -> None:
        if mode in {"Region Studio", "Contacts"}:
            try:
                self.page_builder._region_studio_generate(preview=preview)
            except Exception as exc:
                self._report_error(
                    self.tr("error").format(mode="Region Studio", error="{reason}"),
                    "Generation Error",
                    "Failed to generate Region Studio.",
                    exc,
                )
            return
        if mode in self.placeholder_modes:
            self.status.setText(f"{self.mode_titles[mode]} module is reserved for a future release.")
            return
        try:
            request = self._prepare_generation_request(mode, preview)
            if not request:
                return
            if preview:
                self.status.setText(f"{self.mode_titles[mode]} preview is updating...")
            else:
                self.status.setText(self.tr("status_generating").format(mode=self.mode_titles[mode]))
            
            if hasattr(self, 'spinner'):
                self.spinner.setValue(0)
                self.spinner.show()
                if hasattr(self, '_progress_timer'):
                    self._progress_timer.start(100)
                
            QApplication.processEvents()

            if self._generation_thread is not None:
                self._queue_generation_request(request)
                return

            self._start_generation_request(request)
        except Exception as exc:
            label = self.mode_titles[mode]
            if self.current_language == "TR":
                headline = f"{label} olusturulamadi."
                window_title = "Olusturma Hatasi"
            else:
                headline = f"Failed to generate {label}."
                window_title = "Generation Error"
            self._report_error(
                self.tr("error").format(mode=label, error="{reason}"),
                window_title,
                headline,
                exc,
            )
            if hasattr(self, 'spinner'):
                self.spinner.hide()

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
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Upload Custom Geometry",
            "",
            "Mesh Files (*.stl *.ply *.obj)",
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
        self.plotter.clear()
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
        filename, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("save_title"),
            "Advanced_Lattice_Designer_output.stl",
            UI_LABELS[self.current_language]["export_filter"],
        )
        if not filename:
            return
        if not filename.lower().endswith(".stl"):
            filename += ".stl"
        try:
            export_binary_stl(filename, self.current_model.vertices, self.current_model.faces)
            self.status.setText(self.tr("saved").format(path=filename))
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

    def _serialize_widget_value(self, widget):
        if isinstance(widget, QLineEdit):
            return widget.text()
        if isinstance(widget, QDoubleSpinBox):
            return widget.value()
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText()
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(widget, QPushButton) and widget.isCheckable():
            return widget.isChecked()
        if isinstance(widget, (QComboBox, _NoScrollComboBox)):
            return widget.currentText()
        return None

    def _apply_widget_value(self, widget, value) -> None:
        if value is None:
            return
        if isinstance(widget, QLineEdit):
            widget.setText(str(value))
        elif isinstance(widget, QDoubleSpinBox):
            try:
                widget.setValue(float(value))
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
                regions.append({
                    "name": region["name"].text().strip() or f"Structure {index}",
                    "family": region["family"].currentText(),
                    "tpms": region["tpms"].currentData() or region["tpms"].currentText(),
                    "custom_enabled": region["custom"].isChecked(),
                    "custom_equation": region["eq"].toPlainText(),
                    "density": region["density"].text(),
                    "color": self._sequential_structure_color(region, index - 1),
                })
            merge_regions = []
            for region in getattr(self, state["merge_widgets_attr"], []):
                merge_regions.append({
                    "method": region["method"].currentData() or region["method"].currentText(),
                    "contact_tolerance": region["tolerance"].value() if region.get("tolerance") is not None else 0.0,
                    "interphase_enabled": bool(region.get("interphase_enabled").isChecked()) if region.get("interphase_enabled") is not None else False,
                    "interphase_thickness": float(region.get("interphase_thickness").value()) if region.get("interphase_thickness") is not None else 0.0,
                    "interphase_family": str(region.get("interphase_family").currentText()).strip() if region.get("interphase_family") is not None else "Solid",
                    "interphase_structure": region.get("interphase_structure").currentData() or region.get("interphase_structure").currentText() if region.get("interphase_structure") is not None else "Solid",
                    "interphase_cell": region.get("interphase_cell").text() if region.get("interphase_cell") is not None else "1",
                    "interphase_density": region.get("interphase_density").text() if region.get("interphase_density") is not None else "30",
                    "parameters": {
                        key: (
                            widget.currentText()
                            if isinstance(widget, (QComboBox, _NoScrollComboBox))
                            else (widget.value() if isinstance(widget, QDoubleSpinBox) else widget.text())
                        )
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
            for mode in self.sub_tabs_by_main.get("fusion", [])
            if self._is_fusion_mode(mode)
        }

        return {
            "version": 4,
            "language": self.current_language,
            "main_tab_id": self.current_main_tab,
            "sub_tab_id": self.current_mode,
            "inputs": inputs,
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
                "theme_colors": self.theme_colors,
                "tone": self.current_tone,
                "lighting": self.current_lighting,
                "matte_enabled": self.matte_enabled,
                "matte_strength": self.matte_strength,
                "gradient_enabled": self.gradient_enabled,
                "field_view_enabled": self.field_view_enabled,
                "section_enabled": self.section_enabled,
                "section_axis": self.section_axis,
                "section_position": self.section_position,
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

        for key, value in state.get("inputs", {}).items():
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
        for index, merge_state in enumerate(hybrid_merge_regions):
            if index >= len(getattr(self, "hybrid_merge_widgets", [])):
                break
            region = self.hybrid_merge_widgets[index]
            self._apply_widget_value(region["method"], merge_state.get("method"))
            self._apply_widget_value(region.get("tolerance"), merge_state.get("contact_tolerance"))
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
        for mode in self.sub_tabs_by_main.get("fusion", []):
            if not self._is_fusion_mode(mode):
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
            for index, merge_state in enumerate(merge_state_list):
                if index >= len(merge_widgets):
                    break
                region = merge_widgets[index]
                self._apply_widget_value(region["method"], merge_state.get("method"))
                self._apply_widget_value(region.get("tolerance"), merge_state.get("contact_tolerance"))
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
            theme_colors = appearance.get("theme_colors")
            if isinstance(theme_colors, dict):
                self.theme_colors.update({str(k): str(v) for k, v in theme_colors.items()})
                self._apply_theme()
            self.current_color = appearance.get("color", self.current_color)
            self.current_tone = int(appearance.get("tone", self.current_tone))
            self.current_lighting = int(appearance.get("lighting", self.current_lighting))
            self.matte_enabled = bool(appearance.get("matte_enabled", self.matte_enabled))
            self.matte_strength = int(appearance.get("matte_strength", self.matte_strength))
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
            self.gradient_enabled = bool(appearance.get("gradient_enabled", self.gradient_enabled))
            self.field_view_enabled = bool(appearance.get("field_view_enabled", self.field_view_enabled))
            if self.gradient_enabled and self.field_view_enabled:
                self.field_view_enabled = False
            self.section_enabled = bool(appearance.get("section_enabled", self.section_enabled))
            self.section_axis = str(appearance.get("section_axis", self.section_axis))
            self.section_position = int(appearance.get("section_position", self.section_position))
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
        filename, _ = QFileDialog.getSaveFileName(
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
        filename, _ = QFileDialog.getOpenFileName(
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

    def update_radius_state(self, mode: str) -> None:
        boundary = self.inputs[f"{mode}_bound"].currentText()
        radius_widget = self.inputs[f"{mode}_radius"]
        length_widget = self.inputs[f"{mode}_lx"]
        width_widget = self.inputs[f"{mode}_ly"]
        height_widget = self.inputs[f"{mode}_lz"]
        radius_meta = self.input_meta[f"{mode}_radius"]
        length_meta = self.input_meta[f"{mode}_lx"]
        width_meta = self.input_meta[f"{mode}_ly"]
        height_meta = self.input_meta[f"{mode}_lz"]
        is_tr = self.current_language == "TR"

        if boundary == "Cuboid" or (self.imported_geometry is not None and boundary == self.imported_geometry.name):
            radius_widget.setEnabled(False)
            length_widget.setEnabled(True)
            width_widget.setEnabled(True)
            height_widget.setEnabled(True)
            radius_meta["row"].setVisible(False)
            length_meta["row"].setVisible(True)
            width_meta["row"].setVisible(True)
            height_meta["row"].setVisible(True)
            if self.imported_geometry is not None and boundary == self.imported_geometry.name:
                length_meta["label"].setText("Geometri Uzunlugu" if is_tr else "Geometry Length")
                width_meta["label"].setText("Geometri Genisligi" if is_tr else "Geometry Width")
                height_meta["label"].setText("Geometri Yuksekligi" if is_tr else "Geometry Height")
            else:
                length_meta["label"].setText("Numune Uzunlugu" if is_tr else "Sample Length")
                width_meta["label"].setText("Numune Genisligi" if is_tr else "Sample Width")
                height_meta["label"].setText("Numune Yuksekligi" if is_tr else "Sample Height")
            radius_meta["label"].setText("Yaricap" if is_tr else "Radius")
        elif boundary == "Cylindrical":
            radius_widget.setEnabled(True)
            length_widget.setEnabled(False)
            width_widget.setEnabled(False)
            height_widget.setEnabled(True)
            radius_meta["row"].setVisible(True)
            length_meta["row"].setVisible(False)
            width_meta["row"].setVisible(False)
            height_meta["row"].setVisible(True)
            radius_meta["label"].setText("Silindir Yaricapi" if is_tr else "Cylinder Radius")
            height_meta["label"].setText("Silindir Yuksekligi" if is_tr else "Cylinder Height")
        else:
            radius_widget.setEnabled(True)
            length_widget.setEnabled(False)
            width_widget.setEnabled(False)
            height_widget.setEnabled(False)
            radius_meta["row"].setVisible(True)
            length_meta["row"].setVisible(False)
            width_meta["row"].setVisible(False)
            height_meta["row"].setVisible(False)
            radius_meta["label"].setText("Kure Yaricapi" if is_tr else "Sphere Radius")

        selector_groups = getattr(self, "coordinate_selector_buttons", {})
        if mode in selector_groups:
            if mode == "Gradient":
                active_system = getattr(self, "_gradient_coord_system", "cartesian")
            else:
                active_system = getattr(self, "coordinate_systems", {}).get(mode, "cartesian")
            for key, button in selector_groups[mode].items():
                button.setStyleSheet(self.page_builder._gradient_coord_button_style(key == active_system))

        if hasattr(self.page_builder, "_update_coord_note"):
            self.page_builder._update_coord_note(mode)
        if hasattr(self.page_builder, "_update_twist_ui_for_mode"):
            self.page_builder._update_twist_ui_for_mode(mode)

    # ── Language ──────────────────────────────────────────────────────────

    def set_language(self, language: str) -> None:
        self.current_language = language
        self.apply_language()

    def apply_language(self) -> None:
        ui = UI_LABELS[self.current_language]
        section_titles = PAGE_TITLES[self.current_language]
        field_labels = FIELD_LABELS.get(self.current_language, {})
        is_tr = self.current_language == "TR"
        self.setWindowTitle("Lattice Designer")
        self.title_label.setText("Lattice Designer")
        self.subtitle_label.setText(ui["app_subtitle"])
        self.btn_open_project.setText("Ac" if is_tr else "Open")
        self.btn_save_project.setText("Kaydet" if is_tr else "Save")
        self.btn_upload_geometry.setText("Yukle" if is_tr else "Upload")
        self.btn_clear_geometry.setText("Temizle" if is_tr else "Clear")
        self.btn_settings.setText(ui.get("settings", "Settings"))
        if hasattr(self, "btn_academics"):
            self.btn_academics.setText("Academics")
        if self.imported_geometry is None:
            self.imported_geometry_label.setText("")
            self.imported_geometry_label.hide()
        else:
            self.imported_geometry_label.show()
        self.btn_about.setText(self.tr("about"))
        self.status.setText(self.tr("ready"))
        self.preview_hint.setText(ui["view_empty"])
        self.color_label.setText(ui["color"])
        self.tone_label.setText(ui["tone"])
        self.lighting_label.setText(ui["lighting"])
        self.view_group.setTitle(field_labels.get("View", "View"))
        self.display_group.setTitle(ui.get("display_panel", "Display"))
        self.appearance_button.setText(ui.get("display_panel", "Display"))
        self.gradient_button.setText(ui["gradient_button"])
        if hasattr(self, "field_view_button"):
            self.field_view_button.setText("Field")
        self.section_button.setText("Kesit" if is_tr else "Section")
        if hasattr(self, "sticky_actions_title"):
            self.sticky_actions_title.setText(section_titles.get("actions", "Actions"))
            self.sticky_mesh_label.setText(field_labels.get("Mesh Density Points", "Mesh Density Points"))
            self.sticky_generate_btn.setText(ui["generate"])
            self.sticky_preview_btn.setText(ui["preview"])
            self.sticky_save_btn.setText(ui["save_stl"])
            self.sticky_stop_btn.setText(ui["reset_view"])
        if hasattr(self, "_gradient_helical_button"):
            self._gradient_helical_button.setText(field_labels.get("Helical", "Helical"))
        if hasattr(self, "_gradient_soft_button"):
            self._gradient_soft_button.setText(field_labels.get("Soft", "Soft"))
        if hasattr(self, "section_quick_position_label"):
            self.section_quick_position_label.setText("Konum" if is_tr else "Position")
        self.appearance_dialog.setWindowTitle(ui.get("display_panel", "Display"))
        self.appearance_dialog_group.setTitle(ui.get("display_panel", "Display"))
        if self.theme_dialog is not None:
            self.theme_dialog.setWindowTitle("Tema Ayarlari" if is_tr else "Theme Settings")
        if hasattr(self, "section_group"):
            self.section_group.setTitle("Kesit" if is_tr else "Section Cut")
            self.section_toggle.setText("Kesiti Etkinlestir" if is_tr else "Enable Section")
            self.section_position_label.setText("Konum" if is_tr else "Position")
        self.roughness_label.setText(field_labels.get("Roughness", "Roughness"))
        self.metallic_label.setText(field_labels.get("Metallic", "Metallic"))
        self.light_az_label.setText(field_labels.get("Light Az.", "Light Az."))
        self.light_el_label.setText(field_labels.get("Light El.", "Light El."))
        self.presets_label.setText(field_labels.get("Presets", "Presets"))
        for name, btn in self.view_buttons.items():
            btn.setText(field_labels.get(name, name))
        for name, btn in getattr(self, "viewport_view_buttons", {}).items():
            btn.setText(field_labels.get(name, name))
        for name, btn in self.light_preset_buttons.items():
            btn.setText(field_labels.get(name, name))
        if hasattr(self, "hybrid_count_label"):
            self.hybrid_count_label.setText(field_labels.get("Number of Regions", "Number of Regions"))
        if hasattr(self, "hybrid_apply_btn"):
            self.hybrid_apply_btn.setText("Uygula" if self.current_language == "TR" else "Apply")
        for selector_buttons in getattr(self, "coordinate_selector_buttons", {}).values():
            selector_buttons["cartesian"].setText("Kartezyen" if is_tr else "Cartesian")
            selector_buttons["cylindrical"].setText("Silindirik" if is_tr else "Cylindrical")
            selector_buttons["spherical"].setText("Kuresel" if is_tr else "Spherical")
        if hasattr(self, "graded_mode_buttons"):
            self.graded_mode_buttons["mm"].setText("Milimetre" if self.current_language == "TR" else "Millimeters")
            self.graded_mode_buttons["count"].setText("Unit Cell")
            self.page_builder._refresh_graded_mode_buttons()
        self._update_gradient_button_state()

        for key, meta in self.input_meta.items():
            base_text = meta.get("base_text", "")
            if meta.get("label") is not None:
                meta["label"].setText(field_labels.get(base_text, base_text))
        sequential_groups = ["hybrid_region_widgets"]
        sequential_groups.extend(
            self._sequential_mode_state(mode)["structure_widgets_attr"]
            for mode in self.sub_tabs_by_main.get("fusion", [])
            if self._is_fusion_mode(mode)
        )
        for group_name in sequential_groups:
            for idx, region in enumerate(getattr(self, group_name, []), start=1):
                current_name = region["name"].text().strip()
                if group_name == "hybrid_region_widgets":
                    default_en = f"S{idx}"
                    default_tr = default_en
                else:
                    default_en = f"Structure {idx}"
                    default_tr = f"Yapi {idx}"
                if not current_name or current_name in {default_en, default_tr, f"Structure {idx}", f"Yapi {idx}"}:
                    region["name"].setText(default_tr if is_tr else default_en)
                if group_name == "hybrid_region_widgets":
                    region["custom"].setText(ui.get("equation_toggle", "Equation"))
                else:
                    region["custom"].setText(field_labels.get("Custom Eq.", "Custom Eq."))

        for mode in self.all_modes:
            meta = self.page_meta.get(mode)
            if meta is None:
                continue
            meta["subtitle"].setText(self.page_builder._subtitle_for_mode(mode))
            if "custom_toggle" in meta:
                meta["custom_toggle"].setText(ui.get("equation_toggle", "Equation"))
                meta["custom_editor"].setPlaceholderText(ui["custom_placeholder"])
            for section_key, group in meta["section_titles"].items():
                if group is not None and section_key in section_titles:
                    group.setTitle(section_titles[section_key])
        for mode in getattr(self, "twist_controls", {}).keys():
            self.page_builder._update_twist_ui_for_mode(mode)

    # ── About dialog ──────────────────────────────────────────────────────

    def show_about(self) -> None:
        ui = UI_LABELS[self.current_language]
        dialog = QDialog(self)
        dialog.setWindowTitle("About Lattice Designer" if self.current_language == "EN" else "Lattice Designer Hakkinda")
        dialog.setFixedSize(460, 320)
        dialog.setStyleSheet(f"background-color: {C_BG_SOFT};")

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(14)

        header = QLabel("Lattice Designer")
        header.setStyleSheet(
            f"color: {C_TEXT_BLUE}; font-size: 22px; font-weight: 700; letter-spacing: 0px;"
        )
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(header)

        version_label = QLabel(f"V{APP_VERSION}")
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_label.setStyleSheet("color: #5F6B7C; font-size: 11px; font-weight: 600;")
        version_label.setContentsMargins(0, -7, 0, 0)
        layout.addWidget(version_label)

        content = QLabel(ui["about_body"])
        content.setWordWrap(True)
        content.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.setStyleSheet("color: #403A28; font-size: 12px;")
        layout.addWidget(content)

        developer_title = QLabel(ui["developer"])
        developer_title.setStyleSheet(f"font-weight: 700; color: {C_BTN_GREEN}; font-size: 13px;")
        layout.addWidget(developer_title)
        developer_body = QLabel(
            "Dr. Ahmet Serdar Guldibi<br>"
            "<a href='mailto:aserdarguldibi@karabuk.edu.tr'>aserdarguldibi@karabuk.edu.tr</a><br>"
            "Karabuk University"
        )
        developer_body.setOpenExternalLinks(True)
        developer_body.setStyleSheet("color: #302A1A; font-size: 12px;")
        layout.addWidget(developer_body)

        close_btn = QPushButton(ui["close"])
        close_btn.setFixedHeight(36)
        close_btn.setStyleSheet(
            f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; border-radius: 7px; }}"
            f"QPushButton:hover {{ border: 1.5px solid rgba(255,255,255,0.40); }}"
            f"QPushButton:pressed {{ padding: 0px; }}"
        )
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)

        dialog.exec()

    def show_academics(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Academics")
        dialog.resize(780, 620)
        dialog.setStyleSheet(f"background-color: {C_BG_SOFT};")

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        header = QLabel("Academics")
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.setStyleSheet(f"color: {C_TEXT_BLUE}; font-size: 22px; font-weight: 700;")
        layout.addWidget(header)

        subtitle = QLabel("Calculation notes, visualization meanings, merge methods, and lattice equations.")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #4A5568; font-size: 12px;")
        layout.addWidget(subtitle)

        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(self._build_academics_text())
        text.setStyleSheet(
            "QPlainTextEdit { background: #FFFFFF; color: #172033; border: 1px solid #C9D3DF; "
            "border-radius: 6px; padding: 8px; font-family: Consolas, 'Courier New', monospace; font-size: 10pt; }"
        )
        layout.addWidget(text, 1)

        close_btn = QPushButton("Close")
        close_btn.setFixedHeight(35)
        close_btn.setStyleSheet(
            f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; border-radius: 6px; padding: 0px; }}"
            "QPushButton:pressed { padding: 0px; }"
        )
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)

        dialog.exec()

    def _build_academics_text(self) -> str:
        sections = [
            "LATTICE DESIGNER - ACADEMIC NOTES",
            "",
            "1. Geometry generation model",
            "The program represents TPMS, lattice, porous, auxetic, hybrid, and CAD-derived regions as scalar fields or imported triangle meshes.",
            "For implicit structures, a field phi(x,y,z) is sampled on a Cartesian grid. A target density is converted to an iso-threshold, and the final surface is extracted as an iso-surface. Mesh Density Points controls sampling resolution: higher values preserve details but increase memory, generation time, and render cost.",
            "",
            "2. Display and visualization buttons",
            "Preview: generates a lower-cost view for inspection.",
            "Generate: generates the current model with the selected mesh density and parameters.",
            "Export Mesh: writes the visible generated mesh to STL or the relevant export target.",
            "Section: applies a clipping plane in the viewport. In the fast view this uses renderer clipping, so it is quick and non-destructive.",
            "Front / Side / Top / Iso: camera presets. Front, Side, and Top are intended for orthographic inspection of geometric errors.",
            "Rotate left/right: rolls the current camera by 90 degrees without changing the model.",
            "Vedo: opens the higher-quality rendering view with lighting, axes, and visual controls.",
            "",
            "3. Field button",
            "Field displays the model's stored or generating scalar field. For stochastic porous structures this can be the random, filtered, phase, occupancy, or reconstruction field that produced the final thresholded geometry. For CAD Region Studio it can be an overlap or penetration-related scalar used to inspect contact intensity.",
            "Academically, Field is the closest view to the underlying continuous quantity before or during surface extraction. It answers: which scalar values created this geometry, and where is the field high or low in the generated domain?",
            "Field uses a broad field palette, currently blue -> cyan -> green -> yellow -> orange -> red, so it reads like a scientific scalar-map view rather than a material color assignment.",
            "",
            "4. Gradient button",
            "Gradient displays a diagnostic scalar overlay on the visible mesh. It samples the available visualization field at mesh vertices and maps the sampled values onto the extracted surface. In Hybrid/Fusion this is commonly the merge, blend, thickness, or transition scalar; in CAD it can be used to inspect overlap-aware contact or penetration effects when such a scalar is available.",
            "Academically, Gradient is an interpretation layer for spatial variation on the final surface. It answers: how does the relevant density, transition, thickness, merge, or contact scalar vary across the visible mesh?",
            "Gradient uses the engineering ramp green -> yellow -> orange -> red. Low values are greenish; high values become warmer. It is not a separate material by itself and does not change the exported geometry.",
            "Important distinction: in models that store only one visualization scalar, Field and Gradient may use the same numerical scalar values. In that case the main practical difference is the intended interpretation and color map. When separate raw-field and transition/gradient scalars are stored in future models, Field should show the raw generating field, while Gradient should show the derived engineering/transition diagnostic.",
            "",
            "5. CAD Region Studio",
            "Imported geometry is split into regions R1, R2, ... when separate mesh components can be detected. Each region can be kept Solid or converted to TPMS, Lattice, Porous, or Auxetic. Region color affects the card background and the rendered mesh region for easier inspection.",
            "Transparent and Invisible controls are display states. They do not delete geometry; they help inspect contacts and internal areas.",
            "Local region Generate regenerates the selected region only when possible. Full Generate evaluates the full Region Studio project and should be used when contact/merge relations must be recomputed consistently.",
            "",
            "6. Contact and merge interpretation",
            "Contacts define which region pairs physically interact. Merge tolerance is interpreted as penetration/transition depth at a specified contact, not as a global shape scaling parameter. A contact can have a method, tolerance, penetrating side, and method-specific parameters.",
            "CAD Interphase is separate from tolerance. When enabled for a contact, the program inserts an additional interphase material band between the two selected regions. The MVP uses an axis-aligned contact band from the pair bounding boxes; Solid creates a dense solid band, while TPMS, Lattice, Porous, and Auxetic fill that band with the chosen structure, cell size, and density.",
            "",
            self._academic_merge_methods_text(),
            "",
            "7. Hybrid and Fusion",
            "Hybrid/Fusion combine multiple structures along a selected merge axis. Each S region has its own structure type, density, optional custom equation, and color. The colored card background and rendered colored bands help track which scalar field belongs to which structure.",
            "Hybrid Interphase creates a controlled transition band between adjacent scalar-field structures. The thickness is entered in millimeters and converted to a normalized merge width along the selected merge axis. Solid is the default because it represents a dense physical interphase layer. Blend remains available as a lightweight mathematical option: it widens and smooths the scalar transition only, without inserting an additional material structure. TPMS, Lattice, Porous, and Auxetic modes evaluate an intermediate structured field and merge through it in two stages.",
            "Hybrid does not use contact tolerance as physical penetration. CAD Contacts keep tolerance because they operate on explicit region contact pairs and can apply local penetration.",
            "The Field button in Hybrid/Fusion shows the merge/thickness scalar, while normal color rendering shows assigned structure colors across the merge axis.",
            "",
            "8. Structure families and equations",
            self._academic_structure_equations_text(),
            "",
            "9. Parameter interpretation",
            "Cell / Unit Cell Size: spatial period of the implicit lattice pattern.",
            "Density: target relative density or porosity-derived threshold target depending on family.",
            "Mesh: sampling resolution; high mesh improves detail but slows generation and rendering.",
            "Blend / transition width: the normalized distance over which neighboring fields are mixed.",
            "Interphase thickness: physical transition-band thickness in millimeters for Hybrid merges. With Solid or structured interphase types it defines the intermediate material band. With Blend it only controls the width of the mathematical scalar transition.",
            "Shift / center shift: moves a transition center along the merge coordinate.",
            "Smoothing factor / smoothness: controls how sharp or soft a contact blend becomes.",
            "Random seed: fixes stochastic generation so a random porous geometry can be reproduced.",
            "Opacity controls in cards affect UI/card readability only; transparent/invisible controls affect viewport display.",
            "",
            "10. Practical interpretation",
            "Use structure colors to verify region assignment. Use Field/Gradient to inspect scalar intensity, transition quality, overlap, and stochastic field behavior. Use section and orthographic camera views to inspect geometric errors. Use full Generate when changes affect global relationships, and local Generate only for isolated region edits.",
        ]
        return "\n".join(sections)

    def _academic_merge_methods_text(self) -> str:
        lines = ["Merge methods:"]
        for display_name in merge_method_options():
            method = merge_method_by_display_name(display_name)
            lines.append(f"- {method.display_name}")
            if method.equation_text:
                lines.append(f"  Equation: {method.equation_text}")
            if method.academic_note:
                lines.append(f"  Academic note: {method.academic_note}")
            params = method.parameter_definitions()
            if params:
                lines.append("  Parameters:")
                for param in params:
                    span = ""
                    if param.minimum is not None or param.maximum is not None:
                        span = f" [{param.minimum if param.minimum is not None else '-inf'}..{param.maximum if param.maximum is not None else '+inf'}]"
                    unit = f" {param.unit}" if param.unit else ""
                    tooltip = f" - {param.tooltip}" if param.tooltip else ""
                    lines.append(f"    {param.label} ({param.key}) default={param.default}{unit}{span}{tooltip}")
        return "\n".join(lines)

    def _academic_structure_equations_text(self) -> str:
        groups = [
            ("TPMS", "tpms", TPMS_ITEMS[:8]),
            ("Lattice", "lattice", LATTICE_ITEMS[:8]),
            ("Auxetic", "auxetic", AUXETIC_ITEMS[:8]),
            ("Porous", "porous", POROUS_ITEMS[:8]),
        ]
        lines = []
        for title, family, items in groups:
            lines.append(f"{title}:")
            for name in items:
                equation = get_lattice_equation(name, family)
                compact = " ".join(str(equation).split())
                if len(compact) > 240:
                    compact = compact[:237] + "..."
                lines.append(f"- {name}: {compact}")
            lines.append("")
        if ADVANCED_POROUS_MODES:
            lines.append("Advanced porous generators:")
            for mode in ADVANCED_POROUS_MODES:
                generator = get_advanced_porous_generator(mode)
                params = ", ".join(param.label for param in generator.parameter_definitions()) or "no exposed parameters"
                lines.append(f"- {mode}: {getattr(generator, 'summary', mode)} Parameters: {params}.")
        return "\n".join(lines).strip()


if __name__ == "__main__":
    if "--interphase-worker" in sys.argv:
        arg_index = sys.argv.index("--interphase-worker")
        if arg_index + 2 >= len(sys.argv):
            sys.exit(2)
        from services.region_project_interphase_worker import main as interphase_worker_main

        sys.exit(interphase_worker_main([sys.argv[0], sys.argv[arg_index + 1], sys.argv[arg_index + 2]]))
    if "--region-project-worker" in sys.argv:
        arg_index = sys.argv.index("--region-project-worker")
        if arg_index + 2 >= len(sys.argv):
            sys.exit(2)
        from services.region_project_worker import main as region_project_worker_main

        sys.exit(region_project_worker_main([sys.argv[0], sys.argv[arg_index + 1], sys.argv[arg_index + 2]]))

    from PySide6.QtGui import QSurfaceFormat
    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(0)
    QSurfaceFormat.setDefaultFormat(fmt)

    app = QApplication(sys.argv)
    icon_path = resource_path("ALD_icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    region_project_arg = None
    if "--region-project" in sys.argv:
        arg_index = sys.argv.index("--region-project")
        if arg_index + 1 < len(sys.argv):
            region_project_arg = sys.argv[arg_index + 1]

    if region_project_arg:
        from ui_components.region_designer_dialog import RegionDesignerDialog

        dialog = RegionDesignerDialog(None, project_path=region_project_arg)
        dialog.show()
        sys.exit(app.exec())

    splash = None
    splash_path = resource_path("ALD.png")
    if splash_path.exists():
        splash_pixmap = QPixmap(str(splash_path))
        if not splash_pixmap.isNull():
            scaled = splash_pixmap.scaled(
                820,
                447,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            splash = QSplashScreen(_build_splash_pixmap(scaled))
            splash.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            splash.show()
            app.processEvents()

    window = ALDAdvancedLatticeDesignerApp()
    window.show()
    if splash is not None:
        splash.finish(window)
    sys.exit(app.exec())
