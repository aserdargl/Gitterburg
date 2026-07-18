from __future__ import annotations

import csv
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QSpinBox,
    QTableWidgetItem,
    QToolButton,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)
from services.file_dialog_history import get_save_file_name
from services.window_size_state import bind_window_size_state

from constants import (
    SECTION_AXIS_ITEMS,
    SECTION_CAP_COLOR,
    SECTION_CAP_COLOR_OPTIONS,
    SECTION_COARSE_STEP,
    SECTION_PROFILE_AXIS_COLOR,
    SECTION_PROFILE_BACKGROUND_COLOR,
    SECTION_DIALOG_WIDTH,
    SECTION_FINE_STEP,
    SECTION_CAP_COLOR_PICKER_TITLE,
    SECTION_AREA_DISABLED_TEXT,
    SECTION_AREA_UNAVAILABLE_TEXT,
    SECTION_AREA_LABEL,
    SECTION_AREA_UNIT,
    SECTION_ADVANCED_DIALOG_HEIGHT,
    SECTION_ADVANCED_DIALOG_WIDTH,
    SECTION_ADVANCED_AXIS_MENU_BUTTON_WIDTH,
    SECTION_ADVANCED_AXIS_LABEL,
    SECTION_ADVANCED_ACTION_BUTTON_WIDTH,
    SECTION_ADVANCED_CALCULATE_LABEL,
    SECTION_ADVANCED_CALCULATING_STATUS,
    SECTION_ADVANCED_CONTROL_LABEL_HEIGHT,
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
    WINDOW_GEOMETRY_KEY_SECTION_ADVANCED_DIALOG,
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
from .button_styles import action_button_style, family_for_action_color, set_button_family
from .copyable_table_widget import CopyableTableWidget
from .custom_widgets import _NoScrollSlider
from styles import get_section_advanced_stylesheet, get_section_control_stylesheet


class SectionControlDialog(QDialog):
    """Standard window for section controls with fine position adjustment."""

    def __init__(self, app) -> None:
        super().__init__(app)
        self.app = app
        self.axis_buttons: dict[str, QPushButton] = {}
        self.setObjectName("SectionControlDialog")
        self.setWindowFlags(
            Qt.Window
            | Qt.WindowCloseButtonHint
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowMaximizeButtonHint
        )
        self.setWindowTitle("Section Controls")
        self.setMinimumWidth(SECTION_DIALOG_WIDTH)
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_SECTION_CONTROL_DIALOG)
        self._build_layout()

    def _build_layout(self) -> None:
        theme = getattr(self.app, "ui_theme", None)
        self.setStyleSheet(get_section_control_stylesheet(theme))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        layout.addLayout(self._build_toggle_row())
        layout.addLayout(self._build_color_row())
        layout.addLayout(self._build_axis_row())
        layout.addLayout(self._build_position_row())
        layout.addWidget(self._build_area_bar())

    def _build_toggle_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        self.section_toggle_button = QPushButton("Section")
        self.advanced_button = QPushButton("Advanced")
        self.section_toggle_button.setCheckable(True)
        for button in (self.section_toggle_button, self.advanced_button):
            button.setFixedHeight(28)
            button.setMinimumWidth(92)
        self.section_toggle_button.clicked.connect(self._on_section_toggle_clicked)
        self.advanced_button.clicked.connect(self.app.open_section_advanced_dialog)
        row.addWidget(self.section_toggle_button)
        row.addWidget(self.advanced_button)
        row.addStretch(1)
        return row

    def _build_color_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        title = QLabel("Cut color")
        title.setObjectName("sectionHeader")
        row.addWidget(title)
        self.color_preview = QPushButton()
        self.color_preview.setFixedSize(26, 24)
        self.color_preview.setObjectName("sectionColorPreview")
        self.color_preview.clicked.connect(self._on_color_pick)
        self.color_preview.setToolTip(SECTION_CAP_COLOR_PICKER_TITLE)
        row.addWidget(self.color_preview)
        self.color_combo = QComboBox()
        for label, color in SECTION_CAP_COLOR_OPTIONS:
            self.color_combo.addItem(label, color)
        self.color_combo.currentIndexChanged.connect(self._on_color_changed)
        row.addWidget(self.color_combo, 1)
        return row

    def _build_axis_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        title = QLabel("Axis")
        title.setObjectName("sectionHeader")
        row.addWidget(title)
        for axis in SECTION_AXIS_ITEMS:
            button = QPushButton(axis)
            button.setObjectName("sectionAxisButton")
            button.setCheckable(True)
            button.setFixedSize(34, 26)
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
        title = QLabel("Position")
        title.setObjectName("sectionHeader")
        row.addWidget(title)
        row.addWidget(self.minus_button)
        row.addWidget(self.slider, 1)
        row.addWidget(self.plus_button)
        row.addWidget(self.spin)
        return row

    def _create_position_widgets(self) -> None:
        self.minus_button = QPushButton("-")
        self.plus_button = QPushButton("+")
        self.minus_button.setObjectName("sectionStepButton")
        self.plus_button.setObjectName("sectionStepButton")
        self.minus_button.setFixedSize(30, 24)
        self.plus_button.setFixedSize(30, 24)
        self.slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.spin = QDoubleSpinBox()

    def _configure_position_widgets(self) -> None:
        self.slider.setRange(SECTION_POSITION_MIN, SECTION_POSITION_MAX)
        self.slider.setSingleStep(SECTION_FINE_STEP)
        self.slider.setPageStep(SECTION_COARSE_STEP)
        self.spin.setRange(SECTION_POSITION_MIN, SECTION_POSITION_MAX)
        self.spin.setSingleStep(SECTION_FINE_STEP)
        self.spin.setDecimals(1)
        self.spin.setSuffix("%")
        self.spin.setFixedSize(SECTION_PERCENT_SPINBOX_WIDTH, 24)

    def _connect_position_widgets(self) -> None:
        self.minus_button.clicked.connect(lambda: self.app._nudge_section_position(-SECTION_COARSE_STEP))
        self.plus_button.clicked.connect(lambda: self.app._nudge_section_position(SECTION_COARSE_STEP))
        self.slider.valueChanged.connect(self.app._on_section_slider_changed)
        self.spin.valueChanged.connect(self._on_spin_changed)

    def _on_section_toggle_clicked(self) -> None:
        self.app._on_section_toggle_changed(self.section_toggle_button.isChecked())

    def _on_spin_changed(self, value: float) -> None:
        self.app._on_section_slider_changed(round(value))

    def _on_color_pick(self) -> None:
        self.app._choose_section_cap_color()

    def _on_color_changed(self) -> None:
        color = self.color_combo.currentData()
        if color:
            self.app._set_section_cap_color(str(color))

    def sync_from_app(self) -> None:
        """Refresh dialog widgets from the main application section state."""
        self._sync_toggles()
        self._sync_color()
        self._sync_position()
        self._sync_axis_buttons()
        self._sync_area_value()

    def _build_area_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("sectionAreaBar")
        bar.setFixedHeight(28)
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(8, 3, 8, 3)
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
        self.advanced_button.setEnabled(mesh_ready)
        self._apply_toggle_style(self.advanced_button, self._is_advanced_dialog_visible())
        self.section_toggle_button.blockSignals(False)

    def _is_advanced_dialog_visible(self) -> bool:
        dialog = getattr(self.app, "section_advanced_dialog", None)
        return bool(dialog is not None and dialog.isVisible())

    def _apply_toggle_style(self, button: QPushButton, active: bool) -> None:
        color = C_BTN_GREEN if active else C_BTN_BEIGE
        set_button_family(button, family_for_action_color(color))
        button.setStyleSheet(action_button_style(color, 11))

    def _sync_color(self) -> None:
        configured_color = str(getattr(self.app, "section_cap_color", SECTION_CAP_COLOR))
        color = str(getattr(self.app, "_section_cap_render_color", lambda: configured_color)())
        self.color_preview.setStyleSheet(
            f"background: {color}; border: 1px solid #0f172a; border-radius: 6px;"
        )
        self.color_preview.setEnabled(bool(self.app.section_enabled and self.app.section_cap_enabled))
        index = self.color_combo.findData(configured_color)
        self.color_combo.setEnabled(bool(self.app.section_enabled and self.app.section_cap_enabled))
        if index >= 0:
            self.color_combo.blockSignals(True)
            self.color_combo.setCurrentIndex(index)
            self.color_combo.blockSignals(False)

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
        self.setMinimumHeight(190)
        self.setStyleSheet(
            f"background: {SECTION_PROFILE_BACKGROUND_COLOR}; border: 1px solid #D8E1EA; border-radius: 8px;"
        )
        self.profile: list[tuple[float, float | None]] = []

    def set_profile(self, profile: list[tuple[float, float | None]]) -> None:
        """Set the section-area profile used by the chart."""
        self.profile = profile
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.profile:
            self._draw_empty_state(painter, "No data")
            return
        points = self._valid_profile_points()
        if not points:
            self._draw_empty_state(painter, "No exact section area found")
            return
        bounds = self._profile_bounds(points)
        plot = self._plot_rect()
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

    def _plot_rect(self) -> tuple[int, int, int, int]:
        left, top, right, bottom = 68, 34, 18, 42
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
        painter.drawText(8, 18, SECTION_PROFILE_TITLE)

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
        painter.drawText(8, y + 4, f"{y_min + (y_max - y_min) * ratio:.2f}")
        painter.drawText(x - 10, top + height + 16, f"{x_min + (x_max - x_min) * ratio:.0f}")

    def _draw_axis_labels(self, painter: QPainter, plot) -> None:
        left, top, width, height = plot
        painter.setPen(QPen(QColor("#1F2937"), 1))
        painter.drawText(left + max(0, width // 2 - 42), self.height() - 8, SECTION_PROFILE_X_LABEL)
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


class SectionAdvancedDialog(QDialog):
    """Show section area profile across 0-100 and export data."""

    def __init__(self, app, parent: QWidget | None = None) -> None:
        super().__init__(parent or app)
        self.app = app
        self.profile: list[tuple[float, float | None]] = []
        self.setObjectName("SectionAdvancedDialog")
        self.setWindowTitle("Section Advanced")
        self.setMinimumWidth(SECTION_ADVANCED_DIALOG_WIDTH)
        self.setMinimumHeight(SECTION_ADVANCED_DIALOG_HEIGHT)
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_SECTION_ADVANCED_DIALOG)
        self._build_layout()

    def _build_layout(self) -> None:
        theme = getattr(self.app, "ui_theme", None)
        self.setStyleSheet(get_section_advanced_stylesheet(theme))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        settings_row = self._build_settings_row()
        status_row = self._build_status_row()
        self.chart = SectionProfileChart()
        self.table = CopyableTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Position (%)", f"Area ({SECTION_AREA_UNIT})"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(190)
        layout.addLayout(settings_row)
        layout.addLayout(status_row)
        layout.addWidget(self._build_progress_bar())
        layout.addWidget(self.chart)
        layout.addWidget(self.table)
        self.set_status(SECTION_ADVANCED_READY_STATUS, ready=True)

    def _build_status_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.status_label = QLabel(SECTION_ADVANCED_READY_STATUS)
        self.status_label.setObjectName("sectionAdvancedStatus")
        row.addWidget(self.status_label, 1)
        return row

    def _build_settings_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self._add_sample_control(row)
        self._add_axis_control(row)
        self._add_percent_control(row, SECTION_ADVANCED_START_LABEL, "start_percent_spin", SECTION_POSITION_MIN)
        self._add_percent_control(row, SECTION_ADVANCED_END_LABEL, "end_percent_spin", SECTION_POSITION_MAX)
        self.precision_spin = QSpinBox()
        self._configure_precision_spin()
        row.addWidget(self._labeled_control(SECTION_ADVANCED_PRECISION_LABEL, self.precision_spin))
        self._create_toolbar_buttons()
        row.addWidget(self._aligned_button_control(self.calculate_button))
        row.addWidget(self._aligned_button_control(self.export_button))
        row.addStretch(1)
        return row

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
        self.axis_button.setFixedSize(SECTION_ADVANCED_AXIS_MENU_BUTTON_WIDTH, 26)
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

    def _add_percent_control(self, row: QHBoxLayout, label: str, attr_name: str, value: int) -> None:
        spin = QSpinBox()
        spin.setObjectName("sectionAdvancedRangeSpin")
        spin.setRange(SECTION_POSITION_MIN, SECTION_POSITION_MAX)
        spin.setSuffix("%")
        spin.setValue(value)
        spin.setFixedWidth(SECTION_PERCENT_SPINBOX_WIDTH)
        self._apply_datawert_stepper_runtime(spin)
        setattr(self, attr_name, spin)
        row.addWidget(self._labeled_control(label, spin))

    def _create_toolbar_buttons(self) -> None:
        self.calculate_button = QPushButton(SECTION_ADVANCED_CALCULATE_LABEL)
        self.calculate_button.setObjectName("sectionAdvancedCalculateButton")
        self.calculate_button.setFixedSize(SECTION_ADVANCED_ACTION_BUTTON_WIDTH, 26)
        self.calculate_button.setToolTip(SECTION_ADVANCED_CALCULATE_LABEL)
        self.calculate_button.clicked.connect(self.app.calculate_section_profile)
        self.export_button = QPushButton(SECTION_ADVANCED_EXPORT_LABEL)
        self.export_button.setObjectName("sectionAdvancedExportButton")
        self.export_button.setFixedSize(SECTION_ADVANCED_ACTION_BUTTON_WIDTH, 26)
        self.export_button.setToolTip(SECTION_ADVANCED_EXPORT_LABEL)
        self.export_button.clicked.connect(self._export_csv)

    def _labeled_control(self, label_text: str, control: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        label = QLabel(label_text)
        label.setObjectName("sectionAdvancedControlLabel")
        label.setFixedHeight(SECTION_ADVANCED_CONTROL_LABEL_HEIGHT)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
        layout.addWidget(control)
        return box

    def _aligned_button_control(self, button: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        spacer = QWidget()
        spacer.setFixedHeight(SECTION_ADVANCED_CONTROL_LABEL_HEIGHT)
        layout.addWidget(spacer)
        layout.addWidget(button)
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
        self._apply_datawert_stepper_runtime(self.precision_spin)

    @staticmethod
    def _apply_datawert_stepper_runtime(spin: QSpinBox) -> None:
        spin.setProperty("stepperFamily", "DataWertStepper")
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
