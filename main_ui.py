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

from constants import (
    C_BG_MAIN, C_BG_SOFT, C_BG_PANEL, C_BG_HEADER, C_BG_HEADER_DARK, C_BORDER,
    C_BTN_GREEN, C_BTN_BEIGE, C_BTN_RED, C_BTN_BLUE, C_TEXT_BLUE,
    MODEL_COLOR,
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
        self.section_enabled = False
        self.section_axis = "Z"
        self.section_position = 0
        self.gradient_enabled = False
        self.key_light = None
        self.fill_lights = []
        self.compare_windows = []
        self.appearance_dialog = None
        self.current_project_path = None
        self.imported_geometry = None
        self.imported_geometry_boundary_label = None
        self.multibody_imported_geometries = {}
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
        self.input_panel_width_px = 430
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
        self._sync_sticky_mesh_control()
        if refresh_tabs:
            self.navigation_builder.refresh_sub_tabs()
        else:
            self.navigation_builder._apply_tab_styles()
        self.status.setText(self.tr("ready"))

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
        if mode == "Standard":
            _mb_ws = getattr(self, "multibody_body_widgets", [])
            if getattr(self, "multibody_mode", "") == "nested_auto":
                try:
                    sample_size = float(self.multibody_size_input.text() or "100")
                except (AttributeError, ValueError):
                    sample_size = 100.0
                sample_size = max(sample_size, 1.0)
                sample_x0 = sample_y0 = sample_z0 = 0.0
                sample_lx = sample_ly = sample_lz = sample_size
            elif _mb_ws:
                sample_x0, sample_y0, sample_z0, sample_lx, sample_ly, sample_lz = self._multibody_sample_bounds(_mb_ws)
            else:
                sample_x0, sample_y0, sample_z0 = 0.0, 0.0, 0.0
                sample_lx, sample_ly, sample_lz = 100.0, 100.0, 80.0
            shared_base = {
                "length": sample_lx,
                "width":  sample_ly,
                "height": sample_lz,
                "mesh":   self.get_val("Standard_mesh"),
                "boundary": "Cuboid",
                "radius": 0.0,
                "tpms": "Standard",
                **self._sandwich_values(mode),
            }

            def _read_merge_params(params_dict):
                from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit
                result = {}
                for key, ctrl in params_dict.items():
                    if isinstance(ctrl, QComboBox):
                        result[key] = ctrl.currentText()
                    elif isinstance(ctrl, QCheckBox):
                        result[key] = ctrl.isChecked()
                    elif isinstance(ctrl, QLineEdit):
                        try:
                            result[key] = float(ctrl.text())
                        except ValueError:
                            result[key] = ctrl.text()
                    else:
                        result[key] = ctrl
                return result

            bodies = []
            for index, widget in enumerate(getattr(self, "multibody_body_widgets", []), start=1):
                def _f(ctrl, default):
                    try:
                        return float(ctrl.text() or str(default))
                    except ValueError:
                        return float(default)
                if getattr(self, "multibody_mode", "") == "nested_auto":
                    body_scale = max((len(_mb_ws) - (index - 1)) / max(len(_mb_ws), 1), 1.0 / max(len(_mb_ws), 1))
                    body_lx = sample_lx * body_scale
                    body_ly = sample_ly * body_scale
                    body_lz = sample_lz * body_scale
                    x_lo = (sample_lx - body_lx) / 2.0
                    x_hi = x_lo + body_lx
                    y_lo = (sample_ly - body_ly) / 2.0
                    y_hi = y_lo + body_ly
                    z_lo = (sample_lz - body_lz) / 2.0
                    z_hi = z_lo + body_lz
                    body_cx = (x_lo + x_hi) / 2.0
                    body_cy = (y_lo + y_hi) / 2.0
                    body_cz = (z_lo + z_hi) / 2.0
                    shape_value = "Cuboid"
                    merge_value = "Auto Nested"
                    imported_geometry = None
                else:
                    x_start = _f(widget["x_start"], 0.0)
                    x_end   = _f(widget["x_end"],   sample_lx)
                    y_start = _f(widget["y_start"], 0.0)
                    y_end   = _f(widget["y_end"],   sample_ly)
                    z_start = _f(widget["z_start"], 0.0)
                    z_end   = _f(widget["z_end"],   sample_lz)
                    x_lo, x_hi = sorted((x_start, x_end))
                    y_lo, y_hi = sorted((y_start, y_end))
                    z_lo, z_hi = sorted((z_start, z_end))
                    body_lx = max(x_hi - x_lo, 0.1)
                    body_ly = max(y_hi - y_lo, 0.1)
                    body_lz = max(z_hi - z_lo, 0.1)
                    body_cx = (x_lo + x_hi) / 2.0 - sample_x0
                    body_cy = (y_lo + y_hi) / 2.0 - sample_y0
                    body_cz = (z_lo + z_hi) / 2.0 - sample_z0
                    x_lo -= sample_x0
                    x_hi -= sample_x0
                    y_lo -= sample_y0
                    y_hi -= sample_y0
                    z_lo -= sample_z0
                    z_hi -= sample_z0
                    shape_value = widget["shape"].currentText() if hasattr(widget["shape"], "currentText") else "Cuboid"
                    merge_value = widget["merge"].currentData() or widget["merge"].currentText()
                    imported_geometry = self.multibody_imported_geometries.get(index - 1)
                bodies.append({
                    "name": widget["name"].text().strip() or f"Body {index}",
                    "shape": shape_value,
                    "family": widget["family"].currentData() or widget["family"].currentText().strip().lower(),
                    "tpms": widget["structure"].currentText(),
                    "density": _f(widget["density"], 30.0),
                    "cell": _f(widget["cell"], 2.0),
                    "sx": min(body_lx / sample_lx, 1.0),
                    "sy": min(body_ly / sample_ly, 1.0),
                    "sz": min(body_lz / sample_lz, 1.0),
                    "ox": body_cx - sample_lx / 2.0,
                    "oy": body_cy - sample_ly / 2.0,
                    "oz": body_cz - sample_lz / 2.0,
                    "x_lo": x_lo, "x_hi": x_hi,
                    "y_lo": y_lo, "y_hi": y_hi,
                    "z_lo": z_lo, "z_hi": z_hi,
                    "merge_to_next": merge_value,
                    "merge_parameters": _read_merge_params(widget.get("merge_params") or {}),
                    "imported_geometry": imported_geometry,
                })
            _outer_shell_chk = getattr(self, "multibody_outer_shell_chk", None)
            return {
                **shared_base,
                "bodies": bodies,
                "body_count": len(bodies),
                "outer_shell": _outer_shell_chk.isChecked() if _outer_shell_chk else True,
                "nested_shells": getattr(self, "multibody_mode", "") == "nested_auto",
                "lattice_family": "multibody",
            }
        hyb_ws = getattr(self, "multibody_hybrid_body_widgets", [])
        if mode == "Hybrid" and hyb_ws:

            def _fh(ctrl, default):
                try:
                    return float(ctrl.text() or str(default))
                except (ValueError, AttributeError):
                    return float(default)

            bodies = []
            x_all, y_all, z_all = [], [], []

            for idx, w in enumerate(hyb_ws, start=1):
                shape = w["shape"].currentText()
                cx = _fh(w["pos_x"], 0.0)
                cy = _fh(w["pos_y"], 0.0)
                cz = _fh(w["pos_z"], 0.0)

                if shape == "Cuboid":
                    wx = _fh(w["dim_wx"], 50.0)
                    dy = _fh(w["dim_dy"], 50.0)
                    hz = _fh(w["dim_hz"], 40.0)
                    x_lo, x_hi = cx - wx / 2, cx + wx / 2
                    y_lo, y_hi = cy - dy / 2, cy + dy / 2
                    z_lo, z_hi = cz - hz / 2, cz + hz / 2
                elif shape == "Cylinder":
                    r = _fh(w["cyl_r"], 25.0)
                    h = _fh(w["cyl_h"], 40.0)
                    x_lo, x_hi = cx - r, cx + r
                    y_lo, y_hi = cy - r, cy + r
                    z_lo, z_hi = cz - h / 2, cz + h / 2
                elif shape == "Sphere":
                    r = _fh(w["sph_r"], 25.0)
                    x_lo, x_hi = cx - r, cx + r
                    y_lo, y_hi = cy - r, cy + r
                    z_lo, z_hi = cz - r, cz + r
                elif shape == "Cone":
                    r_bot = _fh(w["cone_r_bot"], 25.0)
                    r_top = _fh(w["cone_r_top"], 5.0)
                    h = _fh(w["cone_h"], 40.0)
                    r_max = max(r_bot, r_top)
                    x_lo, x_hi = cx - r_max, cx + r_max
                    y_lo, y_hi = cy - r_max, cy + r_max
                    z_lo, z_hi = cz - h / 2, cz + h / 2
                elif shape == "Torus":
                    tor_R = _fh(w["tor_R"], 30.0)
                    tor_r = _fh(w["tor_r"], 10.0)
                    outer = tor_R + tor_r
                    x_lo, x_hi = cx - outer, cx + outer
                    y_lo, y_hi = cy - outer, cy + outer
                    z_lo, z_hi = cz - tor_r, cz + tor_r
                else:  # Imported — use 50×50×40 placeholder
                    x_lo, x_hi = cx - 25, cx + 25
                    y_lo, y_hi = cy - 25, cy + 25
                    z_lo, z_hi = cz - 20, cz + 20

                x_all += [x_lo, x_hi]
                y_all += [y_lo, y_hi]
                z_all += [z_lo, z_hi]
                bodies.append({
                    "shape":      shape,
                    "name":       w["name"].text().strip() or f"Body {idx}",
                    "family":     w["family"].currentData() or w["family"].currentText().strip().lower(),
                    "tpms":       w["structure"].currentText(),
                    "density":    _fh(w["density"], 30.0),
                    "cell":       _fh(w["cell"], 2.0),
                    "x_lo": x_lo, "x_hi": x_hi,
                    "y_lo": y_lo, "y_hi": y_hi,
                    "z_lo": z_lo, "z_hi": z_hi,
                    "merge_to_next": w["merge"].currentData() or w["merge"].currentText(),
                    "merge_parameters": {},
                    "imported_geometry": getattr(self, "multibody_imported_geometries", {}).get(idx - 1),
                    # shape-specific raw params for backend masking
                    "pos_x": cx, "pos_y": cy, "pos_z": cz,
                    "dim_wx":    _fh(w["dim_wx"], 50.0),
                    "dim_dy":    _fh(w["dim_dy"], 50.0),
                    "dim_hz":    _fh(w["dim_hz"], 40.0),
                    "cyl_r":     _fh(w["cyl_r"], 25.0),
                    "cyl_h":     _fh(w["cyl_h"], 40.0),
                    "sph_r":     _fh(w["sph_r"], 25.0),
                    "cone_r_bot": _fh(w["cone_r_bot"], 25.0),
                    "cone_r_top": _fh(w["cone_r_top"], 5.0),
                    "cone_h":    _fh(w["cone_h"], 40.0),
                    "tor_R":     _fh(w["tor_R"], 30.0),
                    "tor_r":     _fh(w["tor_r"], 10.0),
                })

            if bodies:
                s_x0, s_y0, s_z0 = min(x_all), min(y_all), min(z_all)
                sample_lx = max(max(x_all) - s_x0, 1e-6)
                sample_ly = max(max(y_all) - s_y0, 1e-6)
                sample_lz = max(max(z_all) - s_z0, 1e-6)
            else:
                s_x0 = s_y0 = s_z0 = 0.0
                sample_lx = sample_ly = sample_lz = 100.0

            for body in bodies:
                body_lx = max(body["x_hi"] - body["x_lo"], 0.1)
                body_ly = max(body["y_hi"] - body["y_lo"], 0.1)
                body_lz = max(body["z_hi"] - body["z_lo"], 0.1)
                body_cx = (body["x_lo"] + body["x_hi"]) / 2.0
                body_cy = (body["y_lo"] + body["y_hi"]) / 2.0
                body_cz = (body["z_lo"] + body["z_hi"]) / 2.0
                body["x_lo"] -= s_x0; body["x_hi"] -= s_x0
                body["y_lo"] -= s_y0; body["y_hi"] -= s_y0
                body["z_lo"] -= s_z0; body["z_hi"] -= s_z0
                body["sx"] = min(body_lx / sample_lx, 1.0)
                body["sy"] = min(body_ly / sample_ly, 1.0)
                body["sz"] = min(body_lz / sample_lz, 1.0)
                body["ox"] = (body_cx - s_x0) - sample_lx / 2.0
                body["oy"] = (body_cy - s_y0) - sample_ly / 2.0
                body["oz"] = (body_cz - s_z0) - sample_lz / 2.0

            return {
                "length": sample_lx,
                "width":  sample_ly,
                "height": sample_lz,
                "mesh":   self.get_val("Hybrid_mesh"),
                "boundary": "Cuboid",
                "radius": 0.0,
                "tpms":   "Hybrid",
                **self._sandwich_values(mode),
                "bodies": bodies,
                "body_count": len(bodies),
                "outer_shell": True,
                "lattice_family": "multibody",
            }
        if mode == "Advanced":
            sample_lx, sample_ly, sample_lz = 20.0, 20.0, 20.0
            shared_base = {
                "length": sample_lx,
                "width":  sample_ly,
                "height": sample_lz,
                "mesh":   self.get_val("Advanced_mesh"),
                "boundary": "Cuboid",
                "radius": 0.0,
                "tpms": "Advanced",
                **self._sandwich_values(mode),
            }
            adv = getattr(self, "multibody_adv_widgets", {})
            _FAMILY_KEY = {
                "TPMS": "tpms", "Lattice": "lattice",
                "Auxetic": "auxetic", "Porous": "porous",
            }
            def _fkey_adv(combo_key):
                ctrl = adv.get(combo_key)
                if ctrl is None:
                    return "tpms"
                return _FAMILY_KEY.get(ctrl.currentText(), ctrl.currentText().strip().lower())
            def _fval_adv(edit_key, default):
                ctrl = adv.get(edit_key)
                if ctrl is None:
                    return default
                try:
                    return float(ctrl.text() or str(default))
                except ValueError:
                    return default
            return {
                **shared_base,
                "lattice_family": "multibody_void",
                "advanced_mode": True,
                "mat1": {
                    "family":  _fkey_adv("family1"),
                    "tpms":    adv["structure1"].currentText() if "structure1" in adv else "Gyroid",
                    "density": _fval_adv("density1", 30.0),
                    "cell":    _fval_adv("cell1", 2.0),
                },
                "mat2": {
                    "family":  _fkey_adv("family2"),
                    "tpms":    adv["structure2"].currentText() if "structure2" in adv else "Gyroid",
                    "density": _fval_adv("density2", 30.0),
                    "cell":    _fval_adv("cell2", 2.0),
                },
            }
        if mode == "Multibody":
            _mb_ws2 = getattr(self, "multibody_body_widgets", [])
            if getattr(self, "multibody_mode", "") == "nested_auto":
                try:
                    sample_size = float(self.multibody_size_input.text() or "100")
                except (AttributeError, ValueError):
                    sample_size = 100.0
                sample_size = max(sample_size, 1.0)
                sample_x0 = sample_y0 = sample_z0 = 0.0
                sample_lx = sample_ly = sample_lz = sample_size
            elif _mb_ws2:
                sample_x0, sample_y0, sample_z0, sample_lx, sample_ly, sample_lz = self._multibody_sample_bounds(_mb_ws2)
            else:
                sample_x0, sample_y0, sample_z0 = 0.0, 0.0, 0.0
                sample_lx, sample_ly, sample_lz = 100.0, 100.0, 80.0
            shared_base = {
                "length": sample_lx,
                "width": sample_ly,
                "height": sample_lz,
                "mesh": self.get_val("Multibody_mesh"),
                "boundary": "Cuboid",
                "radius": 0.0,
                "tpms": mode,
                **self._sandwich_values(mode),
            }

            # --- Advanced (void-fill) tab ---
            tab_widget = getattr(self, "multibody_tab_widget", None)
            if tab_widget is not None and tab_widget.currentIndex() == 1:
                adv = getattr(self, "multibody_adv_widgets", {})

                _FAMILY_KEY = {
                    "TPMS": "tpms", "Lattice": "lattice",
                    "Auxetic": "auxetic", "Porous": "porous",
                }

                def _fkey(combo_key):
                    ctrl = adv.get(combo_key)
                    if ctrl is None:
                        return "tpms"
                    return _FAMILY_KEY.get(ctrl.currentText(), ctrl.currentText().strip().lower())

                def _fval_adv(edit_key, default):
                    ctrl = adv.get(edit_key)
                    if ctrl is None:
                        return default
                    try:
                        return float(ctrl.text() or str(default))
                    except ValueError:
                        return default

                mat1_family = _fkey("family1")
                mat2_family = _fkey("family2")
                return {
                    **shared_base,
                    "lattice_family": "multibody_void",
                    "advanced_mode": True,
                    "mat1": {
                        "family":  mat1_family,
                        "tpms":    adv["structure1"].currentText() if "structure1" in adv else "Gyroid",
                        "density": _fval_adv("density1", 30.0),
                        "cell":    _fval_adv("cell1", 2.0),
                    },
                    "mat2": {
                        "family":  mat2_family,
                        "tpms":    adv["structure2"].currentText() if "structure2" in adv else "Gyroid",
                        "density": _fval_adv("density2", 30.0),
                        "cell":    _fval_adv("cell2", 2.0),
                    },
                }

            # --- Standard (concentric bodies) tab ---
            def _read_merge_params(params_dict):
                from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit
                result = {}
                for key, ctrl in params_dict.items():
                    if isinstance(ctrl, QComboBox):
                        result[key] = ctrl.currentText()
                    elif isinstance(ctrl, QCheckBox):
                        result[key] = ctrl.isChecked()
                    elif isinstance(ctrl, QLineEdit):
                        try:
                            result[key] = float(ctrl.text())
                        except ValueError:
                            result[key] = ctrl.text()
                    else:
                        result[key] = ctrl
                return result

            bodies = []
            for index, widget in enumerate(getattr(self, "multibody_body_widgets", []), start=1):
                def _f(ctrl, default):
                    try:
                        return float(ctrl.text() or str(default))
                    except ValueError:
                        return float(default)
                if getattr(self, "multibody_mode", "") == "nested_auto":
                    body_scale = max((len(_mb_ws2) - (index - 1)) / max(len(_mb_ws2), 1), 1.0 / max(len(_mb_ws2), 1))
                    body_lx = sample_lx * body_scale
                    body_ly = sample_ly * body_scale
                    body_lz = sample_lz * body_scale
                    x_lo = (sample_lx - body_lx) / 2.0
                    x_hi = x_lo + body_lx
                    y_lo = (sample_ly - body_ly) / 2.0
                    y_hi = y_lo + body_ly
                    z_lo = (sample_lz - body_lz) / 2.0
                    z_hi = z_lo + body_lz
                    body_cx = (x_lo + x_hi) / 2.0
                    body_cy = (y_lo + y_hi) / 2.0
                    body_cz = (z_lo + z_hi) / 2.0
                    shape_value = "Cuboid"
                    merge_value = "Auto Nested"
                    imported_geometry = None
                else:
                    x_start = _f(widget["x_start"], 0.0)
                    x_end   = _f(widget["x_end"],   sample_lx)
                    y_start = _f(widget["y_start"], 0.0)
                    y_end   = _f(widget["y_end"],   sample_ly)
                    z_start = _f(widget["z_start"], 0.0)
                    z_end   = _f(widget["z_end"],   sample_lz)
                    x_lo, x_hi = sorted((x_start, x_end))
                    y_lo, y_hi = sorted((y_start, y_end))
                    z_lo, z_hi = sorted((z_start, z_end))
                    body_lx = max(x_hi - x_lo, 0.1)
                    body_ly = max(y_hi - y_lo, 0.1)
                    body_lz = max(z_hi - z_lo, 0.1)
                    body_cx = (x_lo + x_hi) / 2.0 - sample_x0
                    body_cy = (y_lo + y_hi) / 2.0 - sample_y0
                    body_cz = (z_lo + z_hi) / 2.0 - sample_z0
                    x_lo -= sample_x0
                    x_hi -= sample_x0
                    y_lo -= sample_y0
                    y_hi -= sample_y0
                    z_lo -= sample_z0
                    z_hi -= sample_z0
                    shape_value = widget["shape"].currentText() if hasattr(widget["shape"], "currentText") else "Cuboid"
                    merge_value = widget["merge"].currentData() or widget["merge"].currentText()
                    imported_geometry = self.multibody_imported_geometries.get(index - 1)
                bodies.append({
                    "name": widget["name"].text().strip() or f"Body {index}",
                    "shape": shape_value,
                    "family": widget["family"].currentData() or widget["family"].currentText().strip().lower(),
                    "tpms": widget["structure"].currentText(),
                    "density": _f(widget["density"], 30.0),
                    "cell": _f(widget["cell"], 2.0),
                    "sx": min(body_lx / sample_lx, 1.0),
                    "sy": min(body_ly / sample_ly, 1.0),
                    "sz": min(body_lz / sample_lz, 1.0),
                    "ox": body_cx - sample_lx / 2.0,
                    "oy": body_cy - sample_ly / 2.0,
                    "oz": body_cz - sample_lz / 2.0,
                    "x_lo": x_lo, "x_hi": x_hi,
                    "y_lo": y_lo, "y_hi": y_hi,
                    "z_lo": z_lo, "z_hi": z_hi,
                    "merge_to_next": merge_value,
                    "merge_parameters": _read_merge_params(widget.get("merge_params") or {}),
                    "imported_geometry": imported_geometry,
                })
            _outer_shell_chk2 = getattr(self, "multibody_outer_shell_chk", None)
            return {
                **shared_base,
                "bodies": bodies,
                "body_count": len(bodies),
                "outer_shell": _outer_shell_chk2.isChecked() if _outer_shell_chk2 else True,
                "nested_shells": getattr(self, "multibody_mode", "") == "nested_auto",
                "lattice_family": "multibody",
            }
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
                })
            merge_regions = []
            for merge in merge_widgets:
                parameters = {}
                for key, control in merge.get("param_widgets", {}).items():
                    if isinstance(control, (QComboBox, _NoScrollComboBox)):
                        parameters[key] = control.currentText()
                    else:
                        try:
                            parameters[key] = float(control.text())
                        except ValueError:
                            parameters[key] = control.text()
                merge_regions.append({
                    "method": merge["method"].currentText(),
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
                })
            merge_regions = []
            for merge in getattr(self, "hybrid_merge_widgets", []):
                parameters = {}
                for key, control in merge.get("param_widgets", {}).items():
                    if isinstance(control, (QComboBox, _NoScrollComboBox)):
                        parameters[key] = control.currentText()
                    else:
                        try:
                            parameters[key] = float(control.text())
                        except ValueError:
                            parameters[key] = control.text()
                merge_regions.append({
                    "method": merge["method"].currentText(),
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

    def _multibody_sample_bounds(self, widgets, default_lengths=(100.0, 100.0, 80.0)):
        if not widgets:
            return 0.0, 0.0, 0.0, *default_lengths

        def _read_float(ctrl, default):
            try:
                return float(ctrl.text() or str(default))
            except ValueError:
                return float(default)

        xs_min, ys_min, zs_min = float("inf"), float("inf"), float("inf")
        xs_max, ys_max, zs_max = float("-inf"), float("-inf"), float("-inf")
        default_lx, default_ly, default_lz = default_lengths

        for widget in widgets:
            x_start = _read_float(widget["x_start"], 0.0)
            x_end = _read_float(widget["x_end"], default_lx)
            y_start = _read_float(widget["y_start"], 0.0)
            y_end = _read_float(widget["y_end"], default_ly)
            z_start = _read_float(widget["z_start"], 0.0)
            z_end = _read_float(widget["z_end"], default_lz)

            x_lo, x_hi = sorted((x_start, x_end))
            y_lo, y_hi = sorted((y_start, y_end))
            z_lo, z_hi = sorted((z_start, z_end))

            xs_min = min(xs_min, x_lo)
            ys_min = min(ys_min, y_lo)
            zs_min = min(zs_min, z_lo)
            xs_max = max(xs_max, x_hi)
            ys_max = max(ys_max, y_hi)
            zs_max = max(zs_max, z_hi)

        if xs_min == float("inf"):
            return 0.0, 0.0, 0.0, *default_lengths

        sample_lx = max(xs_max - xs_min, 1e-6)
        sample_ly = max(ys_max - ys_min, 1e-6)
        sample_lz = max(zs_max - zs_min, 1e-6)
        return xs_min, ys_min, zs_min, sample_lx, sample_ly, sample_lz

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
        self.gradient_button.blockSignals(True)
        self.gradient_button.setEnabled(available)
        if not available:
            self.gradient_enabled = False
            self.gradient_button.setChecked(False)
            self.gradient_button.setToolTip(self.tr("gradient_unavailable"))
        else:
            self.gradient_button.setChecked(self.gradient_enabled)
            self.gradient_button.setToolTip(self.tr("gradient_tooltip"))
        self.gradient_button.blockSignals(False)

    def toggle_gradient_overlay(self, checked: bool) -> None:
        self.gradient_enabled = checked
        if self.current_model is not None:
            self.apply_render_settings(reset_camera=False)

    def _render_current_model(self, mode: str, preview: bool) -> None:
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
        if mode == "Region Studio":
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

    def upload_multibody_geometry(self, index: int) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Upload Body Geometry",
            "",
            "Mesh Files (*.stl *.ply *.obj)",
        )
        if not filename:
            return
        try:
            from services.import_geometry import load_imported_geometry

            geometry = load_imported_geometry(filename)
            self.multibody_imported_geometries[index] = geometry
            for idx, widget in enumerate(getattr(self, "multibody_body_widgets", [])):
                if idx == index:
                    widget["shape"].setCurrentText("Imported")
                    widget["upload_label"].setText(geometry.name)
                    widget["upload_label"].setToolTip(geometry.path)
                    break
            self.status.setText(f"Body geometry loaded: {geometry.name}")
        except Exception as exc:
            if self.current_language == "TR":
                self._report_error(
                    "Govde geometrisi yuklenemedi: {reason}",
                    "Ice Aktarma Hatasi",
                    "Govde geometrisi yuklenemedi.",
                    exc,
                )
            else:
                self._report_error(
                    "Body geometry import failed: {reason}",
                    "Import Error",
                    "Body geometry could not be loaded.",
                    exc,
                )

    def clear_current_model(self) -> None:
        if self.cancel_active_generation():
            return
        self._close_compare_windows()
        self._hide_visual_preview()
        self.current_model = None
        self.current_mesh = None
        self.current_vedo_mesh = None
        self.gradient_enabled = False
        self._update_gradient_button_state()
        self.plotter.clear()
        self.plotter.renderer.SetBackground(0.93, 0.93, 0.93)
        self.plotter.render()
        self.preview_hint.show()
        self.status.setText(UI_LABELS[self.current_language]["status_cleared"])

    def save_current_stl(self) -> None:
        if self.current_mode == "Region Studio" and getattr(self, "region_studio_project", None) is not None:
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
                })
            merge_regions = []
            for region in getattr(self, state["merge_widgets_attr"], []):
                merge_regions.append({
                    "method": region["method"].currentText(),
                    "parameters": {
                        key: (widget.currentText() if isinstance(widget, (QComboBox, _NoScrollComboBox)) else widget.text())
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
                "gradient_enabled": self.gradient_enabled,
                "section_enabled": self.section_enabled,
                "section_axis": self.section_axis,
                "section_position": self.section_position,
                "roughness": self.roughness_slider.value(),
                "metallic": self.metallic_slider.value(),
                "light_az": self.light_az_slider.value(),
                "light_el": self.light_el_slider.value(),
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
            self.color_preview.setStyleSheet(
                f"background: {self.current_color}; border: 1px solid #9D9171; border-radius: 6px;"
            )
            self.tone_slider.setValue(self.current_tone)
            self.lighting_slider.setValue(self.current_lighting)
            self.gradient_enabled = bool(appearance.get("gradient_enabled", self.gradient_enabled))
            self.section_enabled = bool(appearance.get("section_enabled", self.section_enabled))
            self.section_axis = str(appearance.get("section_axis", self.section_axis))
            self.section_position = int(appearance.get("section_position", self.section_position))
            self.roughness_slider.setValue(int(appearance.get("roughness", self.roughness_slider.value())))
            self.metallic_slider.setValue(int(appearance.get("metallic", self.metallic_slider.value())))
            self.light_az_slider.setValue(int(appearance.get("light_az", self.light_az_slider.value())))
            self.light_el_slider.setValue(int(appearance.get("light_el", self.light_el_slider.value())))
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

        title_panel = QFrame()
        title_panel.setObjectName("AboutTitlePanel")
        title_panel.setStyleSheet(
            "QFrame#AboutTitlePanel { "
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 #F3E7C0, stop:0.5 #FFF9EA, stop:1 #F3E7C0); "
            "border: 2px solid #B79A4F; border-radius: 8px; }"
        )
        title_layout = QHBoxLayout(title_panel)
        title_layout.setContentsMargins(15, 8, 15, 8)
        title_layout.setSpacing(10)

        left_ornament = QLabel("◆")
        left_ornament.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left_ornament.setStyleSheet("color: #B79A4F; font-size: 18px; font-weight: 700;")
        header = QLabel("Lattice Designer")
        header.setStyleSheet(
            f"color: {C_TEXT_BLUE}; font-size: 22px; font-weight: 700; letter-spacing: 0px;"
        )
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_ornament = QLabel("◆")
        right_ornament.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_ornament.setStyleSheet("color: #B79A4F; font-size: 18px; font-weight: 700;")
        title_layout.addWidget(left_ornament)
        title_layout.addWidget(header, 1)
        title_layout.addWidget(right_ornament)
        layout.addWidget(title_panel)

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


if __name__ == "__main__":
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
