from __future__ import annotations

import csv
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QTableWidgetItem,
    QToolButton,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)
from services.file_dialog_history import get_save_file_name
from services.window_size_state import bind_window_size_state
from .compact_button_tooltip_constants import DECREASE_VALUE_TOOLTIP, INCREASE_VALUE_TOOLTIP
from .compact_button_tooltips import set_axis_selection_purpose, set_button_purpose

from constants import (
    SECTION_AXIS_ITEMS,
    SECTION_COARSE_STEP,
    SECTION_CAP_COLOR,
    SECTION_CAP_COLOR_OPTIONS,
    SECTION_PROFILE_AXIS_COLOR,
    SECTION_DIALOG_WIDTH,
    SECTION_FINE_STEP,
    SECTION_AREA_DISABLED_TEXT,
    SECTION_AREA_UNAVAILABLE_TEXT,
    SECTION_AREA_LABEL,
    SECTION_AREA_UNIT,
    SECTION_ADVANCED_AXIS_MENU_BUTTON_WIDTH,
    SECTION_ADVANCED_AXIS_LABEL,
    SECTION_ADVANCED_ACTION_BUTTON_WIDTH,
    SECTION_ADVANCED_CALCULATE_LABEL,
    SECTION_ADVANCED_CALCULATING_STATUS,
    SECTION_ADVANCED_DONE_STATUS,
    SECTION_ADVANCED_END_LABEL,
    SECTION_ADVANCED_EXPORT_LABEL,
    SECTION_ADVANCED_PROGRESS_HEIGHT,
    SECTION_ADVANCED_PRECISION_SPINBOX_WIDTH,
    SECTION_ADVANCED_PRECISION_LABEL,
    SECTION_ADVANCED_READY_STATUS,
    SECTION_ADVANCED_SAMPLE_COMBO_WIDTH,
    SECTION_ADVANCED_SAMPLE_LABEL,
    SECTION_ADVANCED_START_LABEL,
    SECTION_ANALYSIS_SAMPLE_COUNT,
    SECTION_ANALYSIS_SAMPLE_MAX,
    SECTION_ANALYSIS_SAMPLE_MIN,
    SECTION_ANALYSIS_SAMPLE_STEP,
    SECTION_POSITION_MAX,
    SECTION_POSITION_MIN,
    WINDOW_GEOMETRY_KEY_SECTION_CONTROL_DIALOG,
    SECTION_PERCENT_SPINBOX_WIDTH,
    SECTION_PROFILE_POSITION_DECIMALS,
    C_BTN_BEIGE,
    C_BTN_GREEN,
    SECTION_PROFILE_GRID_COLOR,
    SECTION_PROFILE_MARKER_COLOR,
    SECTION_PROFILE_MARKER_SIZE,
    SECTION_PROFILE_TICK_COUNT,
    SECTION_PROFILE_TITLE,
    SECTION_PROFILE_X_LABEL,
    SECTION_PROFILE_Y_LABEL,
    SECTION_PROFILE_CHART_LINE_COLOR,
    SECTION_PROFILE_CHART_LINE_WIDTH,
)
from .button_styles import family_for_action_color, set_button_family
from .copyable_table_widget import CopyableTableWidget
from .custom_widgets import _NoScrollSlider
from styles import get_section_advanced_stylesheet, get_section_control_stylesheet


_CONTROL_HEIGHT = 25
_WINDOW_FLAGS = (
    Qt.Window
    | Qt.WindowCloseButtonHint
    | Qt.WindowMinimizeButtonHint
    | Qt.WindowMaximizeButtonHint
)


class _SectionCommandShadow(QGraphicsDropShadowEffect):
    """Keep command elevation subtle and remove it for pressed/disabled buttons."""

    def __init__(self, button: QPushButton) -> None:
        super().__init__(button)
        self.setBlurRadius(2)
        self.setOffset(0, 1)
        self.setColor(QColor(15, 23, 42, 28))
        button.setGraphicsEffect(self)
        button.installEventFilter(self)
        button.pressed.connect(lambda: self.setEnabled(False))
        button.released.connect(lambda: self.setEnabled(button.isEnabled()))
        self.setEnabled(button.isEnabled())

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.EnabledChange:
            self.setEnabled(watched.isEnabled() and not watched.isDown())
        return super().eventFilter(watched, event)


class SectionControlDialog(QDialog):
    """Standard window for section controls with fine position adjustment."""

    def __init__(self, app) -> None:
        super().__init__(app)
        self.app = app
        self._automatic_height_change: tuple[int, int] | None = None
        self.axis_buttons: dict[str, QPushButton] = {}
        self.setObjectName("SectionControlDialog")
        self.setWindowFlags(_WINDOW_FLAGS)
        self.setMinimumWidth(SECTION_DIALOG_WIDTH)
        self._build_layout()
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_SECTION_CONTROL_DIALOG)

    def _build_layout(self) -> None:
        theme = getattr(self.app, "ui_theme", None)
        self.setStyleSheet(get_section_control_stylesheet(theme))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(7)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        layout.addWidget(self.tabs)
        section = QWidget()
        self.tabs.addTab(section, "Section")
        self.advanced_page = SectionAdvancedPage(self.app)
        self.tabs.addTab(self.advanced_page, "Advanced")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._build_section_page(section)
        self._fit_active_tab(0)
        self.apply_language(getattr(self.app, "current_language", "EN") == "TR")
        self.resize(SECTION_DIALOG_WIDTH, self.sizeHint().height())

    def _build_section_page(self, section: QWidget) -> None:
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 7, 0, 0)
        layout.setSpacing(7)
        self.section_toggle_button = QPushButton()
        self.section_toggle_button.setCheckable(True)
        self.section_toggle_button.setFixedSize(104, _CONTROL_HEIGHT)
        _SectionCommandShadow(self.section_toggle_button)
        self.section_toggle_button.clicked.connect(self._on_section_toggle_clicked)
        layout.addWidget(self.section_toggle_button, alignment=Qt.AlignmentFlag.AlignLeft)
        panel = QFrame()
        panel.setObjectName("sectionSettingsPanel")
        settings = QGridLayout(panel)
        settings.setContentsMargins(8, 6, 8, 6)
        settings.setHorizontalSpacing(8)
        settings.setVerticalSpacing(3)
        settings.setColumnStretch(1, 1)
        self.axis_label = QLabel()
        settings.addWidget(self.axis_label, 0, 0)
        settings.addLayout(self._build_axis_row(), 0, 1)
        position_label = self.position_label = QLabel()
        settings.addWidget(position_label, 1, 0)
        settings.addLayout(self._build_position_row(), 1, 1)
        position_label.setBuddy(self.spin)
        settings.addLayout(self._build_color_row(), 2, 0, 1, 2)
        layout.addWidget(panel)
        layout.addWidget(self._build_area_bar())
        layout.addStretch()

    def apply_language(self, is_tr: bool) -> None:
        self.setWindowTitle("Kesit Ayarlari" if is_tr else "Section Controls")
        self.tabs.setTabText(0, "Kesit" if is_tr else "Section")
        self.tabs.setTabText(1, "Gelişmiş" if is_tr else "Advanced")
        self.section_toggle_button.setText("Kesiti Aç" if is_tr else "Enable Section")
        self.axis_label.setText("Eksen" if is_tr else "Axis")
        self.position_label.setText("Konum" if is_tr else "Position")
        self.cap_checkbox.setText("Kesik yüzeyi boya" if is_tr else "Paint cut surface")
        picker_label = "Kesit rengi seç" if is_tr else "Choose cut color"
        self.color_preview.setToolTip(picker_label)
        self.color_preview.setAccessibleName(picker_label)
        self.color_combo.setAccessibleName(picker_label)
        labels = ("Malzeme", "Altın", "Mavi", "Yeşil", "Kırmızı") if is_tr else None
        for index, (label, _) in enumerate(SECTION_CAP_COLOR_OPTIONS):
            self.color_combo.setItemText(index, labels[index] if labels else label)

    def _on_tab_changed(self, index: int) -> None:
        if index == 1:
            self.app._sync_section_advanced_sample_options(self.advanced_page)
        self._fit_active_tab(index)

    def _fit_active_tab(self, index: int) -> None:
        old_height = self.height()
        old_minimum_height = self.minimumHeight()
        for tab in range(self.tabs.count()):
            page = self.tabs.widget(tab)
            vertical = QSizePolicy.Policy.Preferred if tab == index else QSizePolicy.Policy.Ignored
            page.setSizePolicy(page.sizePolicy().horizontalPolicy(), vertical)
        if self.isMaximized() or self.isMinimized():
            self._automatic_height_change = None
            return
        page = self.tabs.currentWidget()
        content_margins = self.contentsMargins()
        layout_margins = self.layout().contentsMargins()
        required_height = (
            page.minimumSizeHint().height() + self.tabs.tabBar().sizeHint().height()
            + content_margins.top() + content_margins.bottom()
            + layout_margins.top() + layout_margins.bottom()
        )
        if index == 1 and required_height > old_height:
            self.resize(self.width(), required_height)
            self._automatic_height_change = old_height, self.height()
        elif index == 0 and self._automatic_height_change is not None:
            before, expanded = self._automatic_height_change
            self._automatic_height_change = None
            if old_height <= max(expanded, old_minimum_height):
                self.resize(self.width(), max(before, required_height))

    def _build_color_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.cap_checkbox = QCheckBox()
        self.cap_checkbox.toggled.connect(self.app._on_section_cap_toggle_changed)
        self.color_preview = QPushButton()
        self.color_preview.setFixedSize(26, _CONTROL_HEIGHT)
        self.color_preview.clicked.connect(self._choose_cut_color)
        self.color_combo = QComboBox()
        self.color_combo.setFixedHeight(_CONTROL_HEIGHT)
        for label, color in SECTION_CAP_COLOR_OPTIONS:
            self.color_combo.addItem(label, color)
        self.color_combo.activated.connect(self._on_color_selected)
        row.addWidget(self.cap_checkbox)
        row.addStretch(1)
        row.addWidget(self.color_preview)
        row.addWidget(self.color_combo)
        return row

    def _choose_cut_color(self) -> None:
        color = QColorDialog.getColor(
            QColor(self._cut_render_color()), self, self.color_preview.toolTip(),
            QColorDialog.ColorDialogOption.DontUseNativeDialog,
        )
        if color.isValid():
            self.app._set_section_cap_color(color.name())

    def _on_color_selected(self, index: int) -> None:
        self.app._set_section_cap_color(self.color_combo.itemData(index))

    def _cut_render_color(self) -> str:
        render_color = getattr(self.app, "_section_cap_render_color", None)
        return render_color() if callable(render_color) else SECTION_CAP_COLOR_OPTIONS[1][1]

    def _build_axis_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        for axis in SECTION_AXIS_ITEMS:
            button = QPushButton(axis)
            set_axis_selection_purpose(button, axis)
            button.setObjectName("sectionAxisButton")
            button.setCheckable(True)
            button.setFixedSize(34, _CONTROL_HEIGHT)
            button.clicked.connect(lambda _checked=False, value=axis: self.app._set_section_axis(value))
            self.axis_buttons[axis] = button
            row.addWidget(button)
        row.addStretch()
        return row

    def _build_position_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self._create_position_widgets()
        self._configure_position_widgets()
        self._connect_position_widgets()
        row.addWidget(self.minus_button)
        row.addWidget(self.slider, 1)
        row.addWidget(self.plus_button)
        row.addWidget(self.spin)
        return row

    def _create_position_widgets(self) -> None:
        self.minus_button = QPushButton("-")
        self.plus_button = QPushButton("+")
        set_button_purpose(self.minus_button, DECREASE_VALUE_TOOLTIP)
        set_button_purpose(self.plus_button, INCREASE_VALUE_TOOLTIP)
        self.minus_button.setObjectName("sectionStepButton")
        self.plus_button.setObjectName("sectionStepButton")
        self.minus_button.setFixedSize(34, _CONTROL_HEIGHT)
        self.plus_button.setFixedSize(34, _CONTROL_HEIGHT)
        self.slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Section position")
        self.spin = QDoubleSpinBox()

    def _configure_position_widgets(self) -> None:
        self.slider.setRange(SECTION_POSITION_MIN, SECTION_POSITION_MAX)
        self.slider.setSingleStep(SECTION_FINE_STEP)
        self.slider.setPageStep(SECTION_COARSE_STEP)
        self.spin.setRange(SECTION_POSITION_MIN, SECTION_POSITION_MAX)
        self.spin.setSingleStep(SECTION_FINE_STEP)
        self.spin.setDecimals(1)
        self.spin.setSuffix("%")
        self.spin.setFixedSize(SECTION_PERCENT_SPINBOX_WIDTH, _CONTROL_HEIGHT)

    def _connect_position_widgets(self) -> None:
        self.minus_button.clicked.connect(lambda: self.app._nudge_section_position(-SECTION_COARSE_STEP))
        self.plus_button.clicked.connect(lambda: self.app._nudge_section_position(SECTION_COARSE_STEP))
        self.slider.valueChanged.connect(self.app._on_section_slider_changed)
        self.slider.sliderPressed.connect(self.app._on_section_slider_pressed)
        self.slider.sliderReleased.connect(self.app._on_section_slider_released)
        self.spin.valueChanged.connect(self._on_spin_changed)

    def _on_section_toggle_clicked(self) -> None:
        self.app._on_section_toggle_changed(self.section_toggle_button.isChecked())

    def _on_spin_changed(self, value: float) -> None:
        self.app._on_section_slider_changed(round(value))

    def sync_from_app(self) -> None:
        """Refresh dialog widgets from the main application section state."""
        self._sync_toggles()
        self._sync_cut_color()
        self._sync_position()
        self._sync_axis_buttons()
        self._sync_area_value()

    def _build_area_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("sectionAreaBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(8, 4, 8, 4)
        bar_layout.setSpacing(0)
        self.section_area_value = QLabel(f"{SECTION_AREA_DISABLED_TEXT} {SECTION_AREA_UNIT}")
        self.section_area_value.setObjectName("sectionAreaLabel")
        bar_layout.addWidget(self.section_area_value)
        return bar

    def _sync_toggles(self) -> None:
        section_enabled = bool(self.app.section_enabled)
        mesh_ready = getattr(self.app, "current_mesh", None) is not None
        self.section_toggle_button.blockSignals(True)
        self.section_toggle_button.setChecked(section_enabled)
        self._apply_toggle_style(self.section_toggle_button, section_enabled)
        self.tabs.setTabEnabled(1, mesh_ready)
        if not mesh_ready:
            self.tabs.setCurrentIndex(0)
        self.section_toggle_button.blockSignals(False)

    def _sync_cut_color(self) -> None:
        enabled = bool(self.app.section_enabled)
        cap_enabled = bool(getattr(self.app, "section_cap_enabled", False))
        self.cap_checkbox.setEnabled(enabled)
        self.cap_checkbox.blockSignals(True)
        self.cap_checkbox.setChecked(cap_enabled)
        self.cap_checkbox.blockSignals(False)
        self.color_combo.setEnabled(enabled and cap_enabled)
        self.color_preview.setEnabled(enabled and cap_enabled)
        self.color_preview.setStyleSheet(
            f"QPushButton {{ background: {self._cut_render_color()}; }}"
            "QPushButton:disabled { background: #E9EDF2; }"
        )
        color = getattr(self.app, "section_cap_color", SECTION_CAP_COLOR)
        preset = self.color_combo.findData(color)
        preset_count = len(SECTION_CAP_COLOR_OPTIONS)
        if preset < 0:
            if self.color_combo.count() > preset_count:
                self.color_combo.removeItem(preset_count)
            self.color_combo.addItem(color, color)
            preset = preset_count
        elif preset < preset_count and self.color_combo.count() > preset_count:
            self.color_combo.removeItem(preset_count)
        self.color_combo.setCurrentIndex(preset)

    def _apply_toggle_style(self, button: QPushButton, active: bool) -> None:
        color = C_BTN_GREEN if active else C_BTN_BEIGE
        set_button_family(button, family_for_action_color(color))
        background = C_BTN_GREEN if active else "#F1F5F9"
        button.setStyleSheet(
            f"QPushButton {{ background: {background}; color: #0F172A; }}"
            "QPushButton:pressed { background: #D7E6F6; }"
            "QPushButton:disabled { background: #E9EDF2; color: #526174; }"
        )

    def _sync_position(self) -> None:
        value = int(self.app.section_position)
        self.slider.setEnabled(bool(self.app.section_enabled))
        self.slider.blockSignals(True)
        self.slider.setValue(value)
        self.slider.blockSignals(False)
        self.spin.setEnabled(bool(self.app.section_enabled))
        self.spin.blockSignals(True)
        self.spin.setValue(value)
        self.spin.blockSignals(False)

    def _sync_axis_buttons(self) -> None:
        for axis, button in self.axis_buttons.items():
            checked = axis == self.app.section_axis
            button.setEnabled(bool(self.app.section_enabled))
            button.blockSignals(True)
            button.setChecked(checked)
            button.blockSignals(False)

    def _sync_area_value(self) -> None:
        if not bool(self.app.section_enabled):
            self.section_area_value.setText(f"{SECTION_AREA_DISABLED_TEXT} {SECTION_AREA_UNIT}")
            return
        area_is_exact = bool(getattr(self.app, "section_area_is_exact", False))
        if not area_is_exact:
            self.section_area_value.setText(f"{SECTION_AREA_UNAVAILABLE_TEXT} {SECTION_AREA_UNIT}")
            return
        area = float(getattr(self.app, "section_area", 0.0) or 0.0)
        self.section_area_value.setText(
            f"{SECTION_AREA_LABEL}: {area:.3f} {SECTION_AREA_UNIT}"
        )


class SectionProfileChart(QWidget):
    """Academic-style line chart for section area profile."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sectionProfileChart")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumHeight(160)
        self.profile: list[tuple[float, float | None]] = []

    def set_profile(self, profile: list[tuple[float, float | None]]) -> None:
        """Set the section-area profile used by the chart."""
        self.profile = profile
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(self.font())
        if not self.profile:
            self._draw_empty_state(painter, "No data")
            return
        points = self._valid_profile_points()
        if not points:
            self._draw_empty_state(painter, "No exact section area found")
            return
        bounds = self._profile_bounds(points)
        plot = self._plot_rect(bounds)
        self._draw_chart_frame(painter, plot, bounds)
        self._draw_profile_line(painter, plot, bounds, points)

    def _valid_profile_points(self) -> list[tuple[float, float]]:
        return [(float(x), float(y)) for x, y in self.profile if y is not None]

    def _profile_bounds(self, points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
        x_values = [point[0] for point in points]
        y_values = [point[1] for point in points]
        x_min, x_max = min(x_values), max(x_values)
        y_min, y_max = float(min(y_values)), float(max(y_values))
        if y_max < 0.0:
            y_min, y_max = y_max, y_min
        if y_max == y_min:
            y_min = 0.0
            y_max = max(1.0, y_max)
        if x_max == x_min:
            x_max = x_min + 1.0
        return x_min, x_max, y_min, y_max

    def _plot_rect(self, bounds) -> tuple[int, int, int, int]:
        metrics = self.fontMetrics()
        _, _, y_min, y_max = bounds
        left = max(metrics.horizontalAdvance(f"{value:.2f}") for value in (y_min, y_max)) + 18
        top, right, bottom = 2 * metrics.height() + 14, 22, 2 * metrics.height() + 14
        return left, top, max(1, self.width() - left - right), max(1, self.height() - top - bottom)

    def _draw_empty_state(self, painter: QPainter, message: str) -> None:
        painter.setPen(QPen(QColor(SECTION_PROFILE_AXIS_COLOR), 1))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, message)

    def _draw_chart_frame(self, painter: QPainter, plot, bounds) -> None:
        self._draw_chart_title(painter)
        self._draw_grid_and_ticks(painter, plot, bounds)
        self._draw_axis_labels(painter, plot)

    def _draw_chart_title(self, painter: QPainter) -> None:
        painter.setPen(QPen(QColor("#1F2937"), 1))
        painter.drawText(8, 8, self.width() - 16, self.fontMetrics().height(),
                         Qt.AlignmentFlag.AlignHCenter, SECTION_PROFILE_TITLE)

    def _draw_grid_and_ticks(self, painter: QPainter, plot, bounds) -> None:
        left, top, width, height = plot
        x_min, x_max, y_min, y_max = bounds
        for index in range(SECTION_PROFILE_TICK_COUNT):
            ratio = index / float(SECTION_PROFILE_TICK_COUNT - 1)
            self._draw_grid_tick(painter, plot, ratio, x_min, x_max, y_min, y_max)
        painter.setPen(QPen(QColor(SECTION_PROFILE_AXIS_COLOR), 1))
        painter.drawLine(left, top, left, top + height)
        painter.drawLine(left, top + height, left + width, top + height)

    def _draw_grid_tick(self, painter: QPainter, plot, ratio: float, x_min, x_max, y_min, y_max) -> None:
        left, top, width, height = plot
        x = left + int(width * ratio)
        y = top + height - int(height * ratio)
        painter.setPen(QPen(QColor(SECTION_PROFILE_GRID_COLOR), 1))
        painter.drawLine(left, y, left + width, y)
        painter.drawLine(x, top, x, top + height)
        self._draw_tick_labels(painter, plot, ratio, x_min, x_max, y_min, y_max)

    def _draw_tick_labels(self, painter: QPainter, plot, ratio: float, x_min, x_max, y_min, y_max) -> None:
        left, top, width, height = plot
        x = left + int(width * ratio)
        y = top + height - int(height * ratio)
        painter.setPen(QPen(QColor(SECTION_PROFILE_AXIS_COLOR), 1))
        metrics = self.fontMetrics()
        y_text = f"{y_min + (y_max - y_min) * ratio:.2f}"
        x_text = f"{x_min + (x_max - x_min) * ratio:.0f}"
        painter.drawText(left - 8 - metrics.horizontalAdvance(y_text), y + metrics.ascent() // 2, y_text)
        painter.drawText(x - metrics.horizontalAdvance(x_text) // 2, top + height + metrics.height() + 3, x_text)

    def _draw_axis_labels(self, painter: QPainter, plot) -> None:
        left, top, width, height = plot
        painter.setPen(QPen(QColor("#1F2937"), 1))
        text_width = self.fontMetrics().horizontalAdvance(SECTION_PROFILE_X_LABEL)
        painter.drawText(left + (width - text_width) // 2, self.height() - 7, SECTION_PROFILE_X_LABEL)
        painter.drawText(8, top - 8, f"{SECTION_PROFILE_Y_LABEL} ({SECTION_AREA_UNIT})")

    def _draw_profile_line(self, painter: QPainter, plot, bounds, points) -> None:
        screen_points = [self._map_point(point, plot, bounds) for point in points]
        if len(screen_points) >= 2:
            path = QPainterPath()
            path.moveTo(*screen_points[0])
            for x, y in screen_points[1:]:
                path.lineTo(x, y)
            painter.setPen(QPen(QColor(SECTION_PROFILE_CHART_LINE_COLOR), SECTION_PROFILE_CHART_LINE_WIDTH))
            painter.drawPath(path)
        self._draw_markers(painter, screen_points)

    def _map_point(self, point, plot, bounds) -> tuple[int, int]:
        left, top, width, height = plot
        x_min, x_max, y_min, y_max = bounds
        x = left + int((point[0] - x_min) / (x_max - x_min) * width)
        y = top + height - int((point[1] - y_min) / (y_max - y_min) * height)
        return x, y

    def _draw_markers(self, painter: QPainter, screen_points) -> None:
        painter.setPen(QPen(QColor(SECTION_PROFILE_CHART_LINE_COLOR), 1))
        painter.setBrush(QColor(SECTION_PROFILE_MARKER_COLOR))
        step = max(1, len(screen_points) // 12)
        for x, y in screen_points[::step]:
            diameter = SECTION_PROFILE_MARKER_SIZE * 2
            painter.drawEllipse(x - SECTION_PROFILE_MARKER_SIZE, y - SECTION_PROFILE_MARKER_SIZE, diameter, diameter)


class SectionAdvancedPage(QWidget):
    """Show section area profile across 0-100 and export data."""

    def __init__(self, app) -> None:
        super().__init__()
        self.app = app
        self.profile: list[tuple[float, float | None]] = []
        self._build_layout()

    def _build_layout(self) -> None:
        theme = getattr(self.app, "ui_theme", None)
        self.setStyleSheet(get_section_advanced_stylesheet(theme))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 7, 0, 0)
        layout.setSpacing(7)
        self.chart = SectionProfileChart()
        self.table = CopyableTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Position (%)", f"Area ({SECTION_AREA_UNIT})"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(110)
        layout.addWidget(self._build_settings_panel())
        layout.addWidget(self.chart, 3)
        layout.addWidget(self.table, 2)
        layout.addWidget(self._build_command_panel())
        self.set_status(SECTION_ADVANCED_READY_STATUS, ready=True)

    def _build_command_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("sectionCommandPanel")
        row = QHBoxLayout(panel)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(8)
        status = QVBoxLayout()
        status.setSpacing(3)
        self.status_label = QLabel(SECTION_ADVANCED_READY_STATUS)
        self.status_label.setObjectName("sectionAdvancedStatus")
        status.addWidget(self.status_label)
        status.addWidget(self._build_progress_bar())
        row.addLayout(status, 1)
        self._create_toolbar_buttons()
        row.addWidget(self.calculate_button)
        row.addWidget(self.export_button)
        return panel

    def _build_settings_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("sectionSettingsPanel")
        row = QHBoxLayout(panel)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(5)
        self._add_sample_control(row)
        self._add_axis_control(row)
        self._add_percent_control(row, SECTION_ADVANCED_START_LABEL, "start_percent_spin", SECTION_POSITION_MIN)
        self._add_percent_control(row, SECTION_ADVANCED_END_LABEL, "end_percent_spin", SECTION_POSITION_MAX)
        self.precision_spin = QSpinBox()
        self._configure_precision_spin()
        row.addWidget(self._labeled_control(SECTION_ADVANCED_PRECISION_LABEL, self.precision_spin))
        row.addStretch(1)
        return panel

    def _add_sample_control(self, row: QHBoxLayout) -> None:
        self.sample_combo = QComboBox()
        self.sample_combo.setObjectName("sectionAdvancedSampleCombo")
        self.sample_combo.setFixedWidth(SECTION_ADVANCED_SAMPLE_COMBO_WIDTH)
        row.addWidget(self._labeled_control(SECTION_ADVANCED_SAMPLE_LABEL, self.sample_combo))
        self.sample_combo.parentWidget().setVisible(False)

    def set_sample_options(self, options: list[tuple[int, str]], selected_index: int) -> None:
        """Set the Multiple sample choices shown by this dialog."""
        self.sample_combo.blockSignals(True)
        self.sample_combo.clear()
        for index, label in options:
            self.sample_combo.addItem(label, int(index))
        self._select_sample_index(selected_index)
        self.sample_combo.blockSignals(False)
        self.sample_combo.parentWidget().setVisible(bool(options))

    def _select_sample_index(self, selected_index: int) -> None:
        index = self.sample_combo.findData(int(selected_index))
        if index >= 0:
            self.sample_combo.setCurrentIndex(index)
        elif self.sample_combo.count():
            self.sample_combo.setCurrentIndex(0)

    def _add_axis_control(self, row: QHBoxLayout) -> None:
        self.axis_button = QToolButton()
        self.axis_button.setObjectName("sectionAdvancedAxisButton")
        self.axis_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.axis_button.setFixedSize(SECTION_ADVANCED_AXIS_MENU_BUTTON_WIDTH, _CONTROL_HEIGHT)
        self.axis_menu = self._build_axis_menu()
        self.axis_button.setMenu(self.axis_menu)
        self._set_axis_button_text(str(getattr(self.app, "section_axis", "Z")))
        row.addWidget(self._labeled_control(SECTION_ADVANCED_AXIS_LABEL, self.axis_button))

    def _build_axis_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setObjectName("sectionAdvancedAxisMenu")
        for axis in SECTION_AXIS_ITEMS:
            action = QWidgetAction(menu)
            action.setText(axis)
            button = QPushButton(axis)
            set_axis_selection_purpose(button, axis)
            button.setObjectName("sectionAdvancedAxisMenuItem")
            button.setFixedSize(36, 24)
            button.clicked.connect(lambda _checked=False, value=axis, menu_ref=menu: self._choose_axis(value, menu_ref))
            action.setDefaultWidget(button)
            menu.addAction(action)
        return menu

    def _choose_axis(self, axis: str, menu: QMenu) -> None:
        self._set_axis_button_text(axis)
        menu.close()

    def _set_axis_button_text(self, axis: str) -> None:
        axis = axis if axis in SECTION_AXIS_ITEMS else "Z"
        self.axis_button.setText(axis)
        set_axis_selection_purpose(self.axis_button, axis)

    def _add_percent_control(self, row: QHBoxLayout, label: str, attr_name: str, value: int) -> None:
        spin = QSpinBox()
        spin.setObjectName("sectionAdvancedRangeSpin")
        spin.setRange(SECTION_POSITION_MIN, SECTION_POSITION_MAX)
        spin.setSuffix("%")
        spin.setValue(value)
        spin.setFixedWidth(SECTION_PERCENT_SPINBOX_WIDTH)
        self._apply_compact_stepper_runtime(spin)
        setattr(self, attr_name, spin)
        row.addWidget(self._labeled_control(label, spin))

    def _create_toolbar_buttons(self) -> None:
        self.calculate_button = QPushButton(SECTION_ADVANCED_CALCULATE_LABEL)
        self.calculate_button.setObjectName("sectionAdvancedCalculateButton")
        self.calculate_button.setProperty("primary", True)
        self.calculate_button.setFixedSize(SECTION_ADVANCED_ACTION_BUTTON_WIDTH, _CONTROL_HEIGHT)
        self.calculate_button.setToolTip(SECTION_ADVANCED_CALCULATE_LABEL)
        self.calculate_button.clicked.connect(self.app.calculate_section_profile)
        self.export_button = QPushButton(SECTION_ADVANCED_EXPORT_LABEL)
        self.export_button.setObjectName("sectionAdvancedExportButton")
        self.export_button.setFixedSize(SECTION_ADVANCED_ACTION_BUTTON_WIDTH, _CONTROL_HEIGHT)
        self.export_button.setToolTip(SECTION_ADVANCED_EXPORT_LABEL)
        self.export_button.clicked.connect(self._export_csv)
        _SectionCommandShadow(self.calculate_button)
        _SectionCommandShadow(self.export_button)

    def _labeled_control(self, label_text: str, control: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        label = QLabel(label_text)
        label.setObjectName("sectionAdvancedControlLabel")
        label.setBuddy(control)
        if not control.accessibleName():
            control.setAccessibleName(label_text)
        control.setFixedHeight(_CONTROL_HEIGHT)
        layout.addWidget(label)
        layout.addWidget(control)
        return box

    def _build_progress_bar(self) -> QProgressBar:
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("sectionAdvancedProgressBar")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedHeight(SECTION_ADVANCED_PROGRESS_HEIGHT)
        self.progress_bar.setTextVisible(False)
        return self.progress_bar

    def _configure_precision_spin(self) -> None:
        self.precision_spin.setObjectName("sectionAdvancedPrecisionSpin")
        self.precision_spin.setRange(SECTION_ANALYSIS_SAMPLE_MIN, SECTION_ANALYSIS_SAMPLE_MAX)
        self.precision_spin.setSingleStep(SECTION_ANALYSIS_SAMPLE_STEP)
        self.precision_spin.setValue(SECTION_ANALYSIS_SAMPLE_COUNT)
        self.precision_spin.setFixedWidth(SECTION_ADVANCED_PRECISION_SPINBOX_WIDTH)
        self._apply_compact_stepper_runtime(self.precision_spin)

    @staticmethod
    def _apply_compact_stepper_runtime(spin: QSpinBox) -> None:
        spin.setProperty("stepperFamily", "GitterburgCompactStepper")
        spin.setKeyboardTracking(False)
        spin.setAccelerated(True)
        spin.setButtonSymbols(QSpinBox.ButtonSymbols.UpDownArrows)
        line_edit = spin.lineEdit()
        if line_edit is not None:
            line_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
            line_edit.setTextMargins(0, 0, 0, 0)

    def profile_sample_count(self) -> int:
        """Return the requested section profile sample count."""
        return int(self.precision_spin.value())

    def selected_sample_index(self) -> int | None:
        """Return the selected Multiple sample index, when the selector is visible."""
        if self.sample_combo.parentWidget().isHidden():
            return None
        data = self.sample_combo.currentData()
        return int(data) if data is not None else None

    def analysis_axis(self) -> str:
        """Return the selected section profile axis."""
        axis = str(self.axis_button.text() or "Z")
        return axis if axis in SECTION_AXIS_ITEMS else "Z"

    def profile_start_percent(self) -> int:
        """Return the lower selected section profile percentage."""
        return min(int(self.start_percent_spin.value()), int(self.end_percent_spin.value()))

    def profile_end_percent(self) -> int:
        """Return the upper selected section profile percentage."""
        return max(int(self.start_percent_spin.value()), int(self.end_percent_spin.value()))

    def set_profile(self, profile: list[tuple[float, float | None]]) -> None:
        """Set the calculated section profile and refresh the table."""
        self.profile = profile
        self.chart.set_profile(profile)
        self.export_button.setEnabled(bool(profile))
        if profile:
            self.set_progress(100)
            self.set_status(SECTION_ADVANCED_DONE_STATUS)
        self._refresh_table()

    def set_status(self, message: str, *, ready: bool = False, calculating: bool = False) -> None:
        """Show calculation status and keep action buttons in sync."""
        self.status_label.setText(message)
        self.calculate_button.setEnabled(not calculating)
        self.export_button.setEnabled(not calculating and bool(self.profile))
        if ready:
            self.set_progress(0)
            self.export_button.setEnabled(False)

    def set_progress(self, percent: int) -> None:
        """Set the visible section profile calculation progress."""
        self.progress_bar.setValue(max(0, min(100, int(percent))))

    def set_profile_progress(self, step: int, total: int) -> None:
        """Update progress text for the active section profile run."""
        if total <= 0:
            return
        pct = int((step / float(total)) * 100)
        self.set_progress(pct)
        self.set_status(f"{SECTION_ADVANCED_CALCULATING_STATUS}... {pct}%", calculating=True)

    def _refresh_table(self) -> None:
        self.table.setRowCount(0)
        for position, area in self.profile:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(self._format_position(position)))
            self.table.setItem(row, 1, QTableWidgetItem("" if area is None else f"{area:.6f}"))

    def _export_csv(self) -> None:
        if not self.profile:
            return
        filepath = get_save_file_name(
            self,
            "Export section profile",
            "section_profile.csv",
            "CSV Files (*.csv)",
        )
        if not filepath:
            return
        with open(filepath, "w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["position", "area_mm2"])
            for position, area in self.profile:
                writer.writerow([self._format_position(position), "" if area is None else f"{area:.6f}"])
        self.app.status.setText(f"Exported section profile: {filepath}")

    def _format_position(self, position: float) -> str:
        return f"{float(position):.{SECTION_PROFILE_POSITION_DECIMALS}f}"
