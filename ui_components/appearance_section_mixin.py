from services.qt_thread_retention import retain_thread
import re

from PyQt6.QtCore import QEvent, QObject, QThread, Qt, QTimer, pyqtSignal as Signal, pyqtSlot as Slot
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)
from services.window_size_state import bind_window_size_state
from .compact_button_tooltips import set_axis_selection_purpose, set_color_swatch_purpose

from constants import (
    APPEARANCE_SECTION_AXIS_BUTTON_SIZE,
    APPEARANCE_SECTION_AXIS_GROUP_WIDTH,
    APPEARANCE_SECTION_AXIS_SPACING,
    APPEARANCE_SECTION_BUTTON_HEIGHT,
    APPEARANCE_SECTION_FINE_BUTTON_WIDTH,
    APPEARANCE_SECTION_GROUP_HEIGHT,
    APPEARANCE_SECTION_ROW_SPACING,
    APPEARANCE_SECTION_TOGGLE_BUTTON_WIDTH,
    DISPLAY_TONE_SLIDER_ABS_MAX,
    SECTION_AXIS_ITEMS, SECTION_POSITION_MAX, SECTION_POSITION_MIN,
    SECTION_ADVANCED_CALCULATING_STATUS,
    SECTION_ADVANCED_DONE_STATUS,
    SECTION_ADVANCED_READY_STATUS,
    SECTION_RENDER_DEBOUNCE_MS,
    APPEARANCE_DIALOG_HEIGHT,
    APPEARANCE_DIALOG_WIDTH,
    APPEARANCE_FIELD_LABEL_FONT_WEIGHT,
    APPEARANCE_OPACITY_GROUP_HEIGHT,
    DISPLAY_MATERIAL_OPACITY_LABEL,
    DISPLAY_MESH_COLOR_LABEL,
    DISPLAY_OPACITY_GROUP_TITLE,
    WINDOW_GEOMETRY_KEY_APPEARANCE_DIALOG,
    WINDOW_GEOMETRY_KEY_SECTION_ADVANCED_DIALOG,
    WINDOW_GEOMETRY_KEY_SECTION_CONTROL_DIALOG,
    MATERIAL_COLOR_DEFAULT_BUTTON_TEXT,
    MATERIAL_COLOR_DEFAULT_BUTTON_TOOLTIP,
    MATERIAL_COLOR_SWATCHES,
    MATERIAL_COLOR_SWATCH_SIZE,
)
from localization import UI_LABELS
from ui_components.main_window_state_constants import (
    DEFAULT_CURRENT_TONE,
    DEFAULT_DESIGNER_RENDER_ENABLED,
    DEFAULT_LIGHT_AZIMUTH_DEGREES,
    DEFAULT_LIGHT_ELEVATION_DEGREES,
    DEFAULT_MATERIAL_METALLIC,
    DEFAULT_MATERIAL_ROUGHNESS,
)
from .button_styles import ButtonFamily, axis_button_style, display_toggle_button_style, set_button_family, view_tool_button_style
from .custom_widgets import _NoScrollSlider, _azimuth_to_slider, _elevation_to_slider
from .render_style_constants import (
    LIGHTING_SLIDER_DEFAULT,
    LIGHTING_SLIDER_MAX,
    LIGHTING_SLIDER_MIN,
    MATERIAL_OPACITY_DEFAULT,
    MATERIAL_OPACITY_MAX,
    MATERIAL_OPACITY_MIN,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_COLOR_SWATCHES,
    SURFACE_MESH_EDGE_OPACITY,
)
from .section_control_dialog import SectionAdvancedDialog, SectionControlDialog
from services.multiple_design_constants import (
    MULTIPLE_MODE,
    MULTIPLE_OVERLAY_MODE,
    MULTIPLE_OVERLAY_MODE_KEY,
    MULTIPLE_OVERLAY_REGIONS_KEY,
    MULTIPLE_REGION_END_KEY,
    MULTIPLE_REGION_START_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
)
from services.responsiveness_constants import SECTION_AREA_STATUS, SECTION_AREA_TASK_ID
from services.ui_performance_constants import (
    UI_ACTION_SECTION_AREA,
    UI_ACTION_SECTION_RENDER,
    UI_STEP_RENDER_SCENE_REBUILT,
    UI_STEP_SECTION_AREA_COMPLETED,
    UI_STEP_SECTION_CLIPPING_APPLIED,
)
from services.ui_performance_log import begin_ui_performance, finish_ui_performance


class _SectionProfileWorker(QObject):
    """Background worker that calculates section profile area values."""

    profile_ready = Signal(int, list)
    progress = Signal(int, int, int)
    failed = Signal(int, str)
    finished = Signal(int)

    def __init__(
        self,
        app,
        axis: str,
        start_percent: int,
        end_percent: int,
        steps: int,
        run_id: int,
        sample_index: int | None = None,
    ) -> None:
        super().__init__()
        self.app = app
        self.axis = axis if axis in SECTION_AXIS_ITEMS else "Z"
        self.start_percent = max(0.0, min(100.0, float(start_percent)))
        self.end_percent = max(0.0, min(100.0, float(end_percent)))
        self.steps = max(2, int(steps))
        self.run_id = run_id
        self.sample_index = sample_index
        self._cancel_requested = False

    @Slot()
    def run(self) -> None:
        profile: list[tuple[float, float | None]] = []
        mesh = getattr(self.app, "current_mesh", None)
        if mesh is None or getattr(self.app, "current_model", None) is None:
            self.failed.emit(self.run_id, "No mesh loaded for section profile.")
            self.profile_ready.emit(self.run_id, profile)
            self.finished.emit(self.run_id)
            return
        for index in range(self.steps):
            if self._cancel_requested:
                self.finished.emit(self.run_id)
                return
            position = self._profile_position(index)
            ratio = position / 100.0
            normal, origin = self.app._section_profile_origin(self.axis, ratio, self.sample_index)
            section_mesh, area_is_exact = self.app._section_profile_mesh_with_quality(
                normal, origin, self.sample_index
            )
            area = self._area_value(section_mesh, area_is_exact)
            profile.append((position, area))
            self.progress.emit(self.run_id, index + 1, self.steps)
        self.profile_ready.emit(self.run_id, profile)
        self.finished.emit(self.run_id)

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def _area_value(self, section_mesh, area_is_exact: bool) -> float | None:
        if not area_is_exact or section_mesh is None:
            return None
        return self.app._cross_section_area(section_mesh)

    def _profile_position(self, index: int) -> float:
        if self.steps <= 1:
            return self.start_percent
        ratio = float(index) / float(self.steps - 1)
        return self.start_percent + (self.end_percent - self.start_percent) * ratio


class _SettingsWheelBlocker(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            return True
        return super().eventFilter(obj, event)

def _section_inline_button_style(active: bool, radius: int = 6, horizontal_padding: int = 8) -> str:
    # QSS min-height is content height; the two border pixels complete 24 px.
    content_height = APPEARANCE_SECTION_BUTTON_HEIGHT - 2
    return axis_button_style(active, font_px=10, radius=radius) + (
        f"QPushButton {{ min-height: {content_height}px; padding: 0px {horizontal_padding}px; }}"
    )


class AppearanceSectionMixin:
        def _apply_widget_font_px(self, widget, font_px: int) -> None:
            """Apply the input text size to widgets styled with bare declarations.

            Widgets whose stylesheet is a selector block (``QCheckBox { ... }``), such as
            mode-page titles and the Negative toggle, own a fixed font and are left
            untouched; appending a declaration after the block used to make their whole
            stylesheet invalid and drop their font size.
            """
            style = widget.styleSheet() or ""
            if "{" in style:
                return
            declaration = f"font-size: {font_px}px;"
            if re.search(r"font-size:\s*\d+px;", style):
                style = re.sub(r"font-size:\s*\d+px;", declaration, style)
            else:
                style = f"{style} {declaration}"
            widget.setStyleSheet(style.strip())

        def _build_appearance_dialog(self) -> None:
            self.appearance_dialog = QDialog(self)
            self.appearance_dialog.setModal(False)
            self.appearance_dialog.setWindowTitle(UI_LABELS["EN"]["display_panel"])
            self.appearance_dialog.setObjectName("AppearanceDialog")
            self.appearance_dialog.setFont(QFont("Arial", 9))
            self.appearance_dialog.resize(APPEARANCE_DIALOG_WIDTH, APPEARANCE_DIALOG_HEIGHT)
            self.appearance_dialog.setStyleSheet(
                "QDialog#AppearanceDialog { background: #F7F3E6; }"
                "QDialog#AppearanceDialog QLabel, QDialog#AppearanceDialog QPushButton, "
                "QDialog#AppearanceDialog QGroupBox { font-family: Arial; }"
                "QGroupBox#AppearanceControlsGroup, QGroupBox#AppearanceOpacityGroup, "
                "QGroupBox#AppearanceSectionGroup { "
                "background: #FFFCF3; border: 1px solid #D0BF83; border-radius: 7px; "
                "margin-top: 7px; font-size: 11px; font-weight: 800; color: #2A3C18; }"
                "QGroupBox#AppearanceControlsGroup::title, QGroupBox#AppearanceOpacityGroup::title, "
                "QGroupBox#AppearanceSectionGroup::title { "
                "subcontrol-origin: margin; left: 10px; padding: 0 4px; background: #FFFCF3; }"
                f"QLabel#AppearanceFieldLabel {{ color: #283549; font-size: 10px; "
                f"font-weight: {APPEARANCE_FIELD_LABEL_FONT_WEIGHT}; }}"
            )
            bind_window_size_state(self.appearance_dialog, WINDOW_GEOMETRY_KEY_APPEARANCE_DIALOG)

            dialog_layout = QVBoxLayout(self.appearance_dialog)
            dialog_layout.setContentsMargins(12, 10, 12, 12)
            dialog_layout.setSpacing(8)

            controls = QGroupBox(UI_LABELS["EN"]["display_panel"])
            controls.setObjectName("AppearanceControlsGroup")
            dialog_layout.addWidget(controls)
            self.appearance_dialog_group = controls
            appearance_layout = QGridLayout(controls)
            appearance_layout.setContentsMargins(10, 14, 10, 10)
            appearance_layout.setHorizontalSpacing(8)
            appearance_layout.setVerticalSpacing(6)

            self.color_label = QLabel("Color")
            self.color_pick_button = QPushButton("Color")
            self.color_pick_button.setFixedSize(
                APPEARANCE_SECTION_TOGGLE_BUTTON_WIDTH,
                APPEARANCE_SECTION_BUTTON_HEIGHT,
            )
            self.color_pick_button.clicked.connect(self.select_color)
            self.color_default_button = QPushButton(MATERIAL_COLOR_DEFAULT_BUTTON_TEXT)
            self.color_default_button.setFixedSize(75, 24)
            self.color_default_button.setToolTip(MATERIAL_COLOR_DEFAULT_BUTTON_TOOLTIP)
            self.color_default_button.setStyleSheet(view_tool_button_style(False))
            self.color_default_button.clicked.connect(self.reset_material_color_to_default)
            color_row = QHBoxLayout()
            color_row.setContentsMargins(0, 0, 0, 0)
            color_row.setSpacing(6)
            color_row.addWidget(self.color_pick_button)
            color_row.addWidget(self.color_default_button)
            self._add_material_color_swatches(color_row)
            color_row.addStretch()
            color_widget = QWidget()
            color_widget.setLayout(color_row)

            self.tone_label = QLabel("Tone")
            self.tone_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.tone_slider.setRange(-DISPLAY_TONE_SLIDER_ABS_MAX, DISPLAY_TONE_SLIDER_ABS_MAX)
            self.tone_slider.setValue(DEFAULT_CURRENT_TONE)
            self.tone_slider.setFixedHeight(16)
            self.tone_slider.valueChanged.connect(self.on_tone_changed)

            self.lighting_label = QLabel("Lighting")
            self.lighting_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.lighting_slider.setRange(LIGHTING_SLIDER_MIN, LIGHTING_SLIDER_MAX)
            self.lighting_slider.setValue(LIGHTING_SLIDER_DEFAULT)
            self.lighting_slider.setFixedHeight(16)
            self.lighting_slider.valueChanged.connect(self.on_lighting_changed)

            self.designer_render_label = QLabel("Designer")
            self.designer_render_button = QPushButton("Designer")
            self.designer_render_button.setCheckable(True)
            self.designer_render_button.setChecked(
                bool(getattr(self, "designer_render_enabled", DEFAULT_DESIGNER_RENDER_ENABLED))
            )
            self.designer_render_button.setFixedSize(
                APPEARANCE_SECTION_TOGGLE_BUTTON_WIDTH,
                APPEARANCE_SECTION_BUTTON_HEIGHT,
            )
            set_button_family(self.designer_render_button, ButtonFamily.DISPLAY_TOGGLE)
            self.designer_render_button.setStyleSheet(display_toggle_button_style(False))
            self.designer_render_button.toggled.connect(self.on_designer_render_toggled)

            self.roughness_label = QLabel("Roughness")
            self.roughness_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.roughness_slider.setRange(0, 100)
            self.roughness_slider.setValue(DEFAULT_MATERIAL_ROUGHNESS)
            self.roughness_slider.setFixedHeight(16)
            self.roughness_slider.valueChanged.connect(self._fast_update_color)

            self.metallic_label = QLabel("Metallic")
            self.metallic_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.metallic_slider.setRange(0, 100)
            self.metallic_slider.setValue(DEFAULT_MATERIAL_METALLIC)
            self.metallic_slider.setFixedHeight(16)
            self.metallic_slider.valueChanged.connect(self._fast_update_color)

            self.light_az_label = QLabel("Light Az.")
            self.light_az_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.light_az_slider.setRange(-100, 100)
            self.light_az_slider.setValue(_azimuth_to_slider(DEFAULT_LIGHT_AZIMUTH_DEGREES))
            self.light_az_slider.setFixedHeight(16)
            self.light_az_slider.valueChanged.connect(self._update_key_light)

            self.light_el_label = QLabel("Light El.")
            self.light_el_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.light_el_slider.setRange(-100, 100)
            self.light_el_slider.setValue(_elevation_to_slider(DEFAULT_LIGHT_ELEVATION_DEGREES))
            self.light_el_slider.setFixedHeight(16)
            self.light_el_slider.valueChanged.connect(self._update_key_light)

            preset_row = QHBoxLayout()
            preset_row.setSpacing(3)
            self.light_preset_buttons = {}
            for label, az, el in [("Front", 45, 35), ("Top", 10, 80), ("Side", 150, 20), ("Drama", 110, 10)]:
                btn = QPushButton(label)
                btn.setFixedHeight(20)
                btn.setStyleSheet(
                    "QPushButton { background: #F0ECD8; color: #2A2010; font-size: 10px; "
                    "border: 1px solid #C8B87A; border-radius: 4px; }"
                    "QPushButton:hover { background: #DED090; }"
                    "QPushButton:pressed { background: #C8B464; }"
                )
                btn.clicked.connect(lambda _, a=az, e=el: self._set_light_preset(a, e))
                self.light_preset_buttons[label] = btn
                preset_row.addWidget(btn)

            appearance_layout.addWidget(self.color_label,      0, 0)
            appearance_layout.addWidget(color_widget,          0, 1)
            appearance_layout.addWidget(self.tone_label,       1, 0)
            appearance_layout.addWidget(self.tone_slider,      1, 1)
            appearance_layout.addWidget(self.lighting_label,   2, 0)
            appearance_layout.addWidget(self.lighting_slider,  2, 1)
            appearance_layout.addWidget(self.designer_render_label, 3, 0)
            appearance_layout.addWidget(self.designer_render_button, 3, 1)
            appearance_layout.addWidget(self.roughness_label,  4, 0)
            appearance_layout.addWidget(self.roughness_slider, 4, 1)
            appearance_layout.addWidget(self.metallic_label,   5, 0)
            appearance_layout.addWidget(self.metallic_slider,  5, 1)
            appearance_layout.addWidget(self.light_az_label,   6, 0)
            appearance_layout.addWidget(self.light_az_slider,  6, 1)
            appearance_layout.addWidget(self.light_el_label,   7, 0)
            appearance_layout.addWidget(self.light_el_slider,  7, 1)
            preset_widget = QWidget()
            preset_widget.setLayout(preset_row)
            self.presets_label = QLabel("Presets")
            for label in (
                self.color_label, self.tone_label, self.lighting_label, self.designer_render_label,
                self.roughness_label, self.metallic_label, self.light_az_label,
                self.light_el_label, self.presets_label,
            ):
                label.setObjectName("AppearanceFieldLabel")
            appearance_layout.addWidget(self.presets_label, 8, 0)
            appearance_layout.addWidget(preset_widget,      8, 1)
            if hasattr(self, "_sync_material_color_controls"):
                self._sync_material_color_controls()
            if hasattr(self, "_refresh_designer_render_controls"):
                self._refresh_designer_render_controls()

            dialog_layout.addWidget(self._build_opacity_mesh_group())
            self.section_group = QGroupBox("Section Cut")
            self.section_group.setObjectName("AppearanceSectionGroup")
            self.section_group.setFixedHeight(APPEARANCE_SECTION_GROUP_HEIGHT)
            dialog_layout.addWidget(self.section_group)
            section_layout = QHBoxLayout(self.section_group)
            section_layout.setContentsMargins(8, 11, 8, 8)
            section_layout.setSpacing(APPEARANCE_SECTION_ROW_SPACING)
            section_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

            self.section_toggle = QPushButton("Section")
            self.section_toggle.setCheckable(True)
            self.section_toggle.setFixedSize(
                APPEARANCE_SECTION_TOGGLE_BUTTON_WIDTH,
                APPEARANCE_SECTION_BUTTON_HEIGHT,
            )
            self.section_toggle.setStyleSheet(_section_inline_button_style(False))
            self.section_toggle.toggled.connect(self._on_section_toggle_changed)
            section_layout.addWidget(self.section_toggle)
            self.section_axis_widget = QWidget()
            self.section_axis_widget.setFixedSize(
                APPEARANCE_SECTION_AXIS_GROUP_WIDTH,
                APPEARANCE_SECTION_BUTTON_HEIGHT,
            )
            section_axis_row = QHBoxLayout(self.section_axis_widget)
            section_axis_row.setContentsMargins(0, 0, 0, 0)
            section_axis_row.setSpacing(APPEARANCE_SECTION_AXIS_SPACING)
            self.section_axis_buttons = {}
            for axis in SECTION_AXIS_ITEMS:
                btn = QPushButton(axis)
                set_axis_selection_purpose(btn, axis)
                btn.setCheckable(True)
                btn.setFixedSize(
                    APPEARANCE_SECTION_AXIS_BUTTON_SIZE,
                    APPEARANCE_SECTION_AXIS_BUTTON_SIZE,
                )
                set_button_family(btn, ButtonFamily.AXIS)
                btn.setStyleSheet(_section_inline_button_style(False, radius=5, horizontal_padding=0))
                btn.clicked.connect(lambda _checked=False, a=axis: self._set_section_axis(a))
                self.section_axis_buttons[axis] = btn
                section_axis_row.addWidget(btn)
            section_layout.addWidget(self.section_axis_widget)

            self.section_controls_button = QPushButton("Fine Controls")
            self.section_controls_button.setFixedSize(
                APPEARANCE_SECTION_FINE_BUTTON_WIDTH,
                APPEARANCE_SECTION_BUTTON_HEIGHT,
            )
            self.section_controls_button.setStyleSheet(_section_inline_button_style(False))
            self.section_controls_button.clicked.connect(self.open_section_control_dialog)
            section_layout.addWidget(self.section_controls_button)
            section_layout.addStretch()
            for widget in self.appearance_dialog.findChildren(QWidget):
                widget.setFont(QFont("Arial", 9))
            self._refresh_section_controls()

        def _build_opacity_mesh_group(self) -> QGroupBox:
            group = QGroupBox(DISPLAY_OPACITY_GROUP_TITLE)
            group.setObjectName("AppearanceOpacityGroup")
            group.setFixedHeight(APPEARANCE_OPACITY_GROUP_HEIGHT)
            layout = QGridLayout(group)
            layout.setContentsMargins(10, 14, 10, 8)
            layout.setHorizontalSpacing(8)
            layout.setVerticalSpacing(5)
            self._add_material_opacity_controls(layout)
            self._add_mesh_opacity_controls(layout)
            self._add_mesh_color_controls(layout)
            self._sync_display_opacity_controls()
            return group

        def _add_material_opacity_controls(self, layout: QGridLayout) -> None:
            self.material_opacity_label = QLabel(DISPLAY_MATERIAL_OPACITY_LABEL)
            self.material_opacity_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.material_opacity_slider.setRange(MATERIAL_OPACITY_MIN, MATERIAL_OPACITY_MAX)
            value = int(getattr(self, "material_opacity", MATERIAL_OPACITY_DEFAULT))
            self.material_opacity_slider.setValue(value)
            self.material_opacity_slider.valueChanged.connect(self.on_material_opacity_changed)
            self.material_opacity_value_label = QLabel(f"{value}%")
            self._add_opacity_row(layout, 0, self.material_opacity_label, self.material_opacity_slider, self.material_opacity_value_label)

        def _add_mesh_opacity_controls(self, layout: QGridLayout) -> None:
            self.appearance_mesh_edges_button = self._make_display_mesh_edges_button(False)
            self.appearance_mesh_opacity_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
            self.appearance_mesh_opacity_slider.setRange(MATERIAL_OPACITY_MIN, MATERIAL_OPACITY_MAX)
            value = int(getattr(self, "surface_mesh_edge_opacity", SURFACE_MESH_EDGE_OPACITY))
            self.appearance_mesh_opacity_slider.setValue(value)
            self.appearance_mesh_opacity_slider.valueChanged.connect(self._set_surface_mesh_edge_opacity)
            self.mesh_line_opacity_value_label = QLabel(f"{value}%")
            self._add_opacity_row(layout, 1, self.appearance_mesh_edges_button, self.appearance_mesh_opacity_slider, self.mesh_line_opacity_value_label)

        @staticmethod
        def _add_opacity_row(layout, row: int, label, slider, value_label) -> None:
            slider.setFixedHeight(16)
            value_label.setMinimumWidth(34)
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            layout.addWidget(label, row, 0)
            layout.addWidget(slider, row, 1)
            layout.addWidget(value_label, row, 2)

        def _add_mesh_color_controls(self, layout: QGridLayout) -> None:
            label = QLabel(DISPLAY_MESH_COLOR_LABEL)
            color_row = QHBoxLayout()
            color_row.setContentsMargins(0, 0, 0, 0)
            color_row.setSpacing(5)
            self.mesh_color_swatch_buttons = {}
            for color in SURFACE_MESH_EDGE_COLOR_SWATCHES:
                button = self._create_mesh_color_swatch(color)
                self.mesh_color_swatch_buttons[color] = button
                color_row.addWidget(button)
            color_row.addStretch()
            layout.addWidget(label, 2, 0)
            layout.addLayout(color_row, 2, 1, 1, 2)

        def _create_mesh_color_swatch(self, color: str) -> QPushButton:
            button = QPushButton()
            set_color_swatch_purpose(button, "mesh line", color)
            button.setFixedSize(22, 18)
            button.clicked.connect(lambda _checked=False, value=color: self._set_surface_mesh_edge_color(value))
            return button

        def _sync_display_opacity_controls(self) -> None:
            self._sync_opacity_slider("material_opacity_slider", "material_opacity_value_label", self.material_opacity)
            self._sync_opacity_slider("appearance_mesh_opacity_slider", "mesh_line_opacity_value_label", self.surface_mesh_edge_opacity)
            self._sync_mesh_color_swatches()

        def _sync_opacity_slider(self, slider_name: str, label_name: str, value: int) -> None:
            slider = getattr(self, slider_name, None)
            label = getattr(self, label_name, None)
            if slider is not None:
                slider.blockSignals(True)
                slider.setValue(int(value))
                slider.blockSignals(False)
            if label is not None:
                label.setText(f"{int(value)}%")

        def _sync_mesh_color_swatches(self) -> None:
            selected = str(getattr(self, "surface_mesh_edge_color", SURFACE_MESH_EDGE_COLOR)).upper()
            for color, button in getattr(self, "mesh_color_swatch_buttons", {}).items():
                border = "#111827" if color.upper() == selected else "#CBD5E1"
                button.setStyleSheet(f"background: {color}; border: 1px solid {border}; border-radius: 4px;")

        def _add_material_color_swatches(self, layout: QHBoxLayout) -> None:
            """Add the shared basic material colors to the Display dialog."""
            self.material_color_swatch_buttons = {}
            for name, color in MATERIAL_COLOR_SWATCHES:
                button = self._create_material_color_swatch(name, color)
                self.material_color_swatch_buttons[color] = button
                layout.addWidget(button)

        def _create_material_color_swatch(self, name: str, color: str) -> QPushButton:
            """Create one compact material-color preset button."""
            button = QPushButton()
            button.setFixedSize(MATERIAL_COLOR_SWATCH_SIZE, MATERIAL_COLOR_SWATCH_SIZE)
            set_color_swatch_purpose(button, "material", name)
            button.setStyleSheet(self._material_color_swatch_style(color, False))
            button.clicked.connect(lambda _checked=False, value=color: self._select_material_color(value))
            return button

        def _select_material_color(self, color: str) -> None:
            """Apply a basic color through the canonical material render path."""
            self.current_color = color
            self._fast_update_color(update_surface_material=False)

        def _sync_material_color_swatches(self) -> None:
            """Show which basic material color is currently selected."""
            selected = str(getattr(self, "current_color", "")).upper()
            for color, button in getattr(self, "material_color_swatch_buttons", {}).items():
                button.setStyleSheet(self._material_color_swatch_style(color, color.upper() == selected))

        def _material_color_swatch_style(self, color: str, selected: bool) -> str:
            """Return the compact material-color swatch style."""
            border = "#111827" if selected else "#94A3B8"
            width = 2 if selected else 1
            return f"QPushButton {{ background: {color}; border: {width}px solid {border}; border-radius: 3px; }}"

        def _refresh_section_controls(self) -> None:
            if hasattr(self, "section_button"):
                self.section_button.blockSignals(True)
                self.section_button.setChecked(self.section_enabled)
                self.section_button.setText("Kesit" if getattr(self, "current_language", "EN") == "TR" else "Section")
                self.section_button.blockSignals(False)
            if hasattr(self, "section_toggle"):
                self.section_toggle.blockSignals(True)
                self.section_toggle.setChecked(self.section_enabled)
                self.section_toggle.setEnabled(True)
                self.section_toggle.setStyleSheet(_section_inline_button_style(self.section_enabled))
                self.section_toggle.blockSignals(False)
            if hasattr(self, "section_axis_widget"):
                self.section_axis_widget.setVisible(self.section_enabled)
            if hasattr(self, "section_controls_button"):
                self.section_controls_button.setEnabled(self.section_enabled)
            if hasattr(self, "section_axis_buttons"):
                for axis, button in self.section_axis_buttons.items():
                    checked = axis == self.section_axis
                    button.blockSignals(True)
                    button.setChecked(checked)
                    button.blockSignals(False)
                    button.setStyleSheet(_section_inline_button_style(checked, radius=5, horizontal_padding=0))
            dialog = getattr(self, "section_control_dialog", None)
            if dialog is not None:
                dialog.sync_from_app()

        def _on_section_button_toggled(self, checked: bool) -> None:
            self.section_enabled = checked
            self._refresh_section_controls()
            if checked:
                self.open_section_control_dialog()
                QTimer.singleShot(0, self._apply_section_plane_now)
                return
            self._apply_section_plane_now()

        def _on_section_toggle_changed(self, checked: bool) -> None:
            self.section_enabled = checked
            self._refresh_section_controls()
            if self.current_mesh is not None:
                if not self._apply_fast_section_plane():
                    self.apply_render_settings(reset_camera=False)

        def _set_section_axis(self, axis: str) -> None:
            if axis not in SECTION_AXIS_ITEMS:
                return
            self.section_axis = axis
            self._refresh_section_controls()
            if self.section_enabled and self.current_mesh is not None:
                if not self._apply_fast_section_plane():
                    self.apply_render_settings(reset_camera=False)

        def _on_section_slider_changed(self, value: int) -> None:
            self.section_position = int(max(SECTION_POSITION_MIN, min(SECTION_POSITION_MAX, value)))
            self._refresh_section_controls()
            self._schedule_section_render()

        def _on_section_slider_pressed(self) -> None:
            self._pending_section_area_request = None
            self._section_interaction_active = True

        def _on_section_slider_released(self) -> None:
            self._section_interaction_active = False
            timer = getattr(self, "_section_render_timer", None)
            if timer is not None:
                timer.stop()
            self._apply_section_plane_now()

        def _nudge_section_position(self, delta: int) -> None:
            next_value = int(self.section_position) + int(delta)
            self.section_position = int(max(SECTION_POSITION_MIN, min(SECTION_POSITION_MAX, next_value)))
            self._refresh_section_controls()
            self._schedule_section_render()

        def _schedule_section_render(self) -> None:
            if not self.section_enabled or self.current_mesh is None:
                return
            timer = getattr(self, "_section_render_timer", None)
            if timer is None:
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(self._render_section_from_timer)
                self._section_render_timer = timer
            if not timer.isActive():
                timer.start(SECTION_RENDER_DEBOUNCE_MS)

        def _render_section_from_timer(self) -> None:
            self._apply_section_plane_now()

        def _apply_section_plane_now(self) -> None:
            if self.current_mesh is None:
                return
            target = f"{self.section_axis}:{self.section_position}"
            session = begin_ui_performance(UI_ACTION_SECTION_RENDER, target)
            fast_applied = self._apply_fast_section_plane()
            if not fast_applied:
                self.apply_render_settings(reset_camera=False)
            step = UI_STEP_SECTION_CLIPPING_APPLIED if fast_applied else UI_STEP_RENDER_SCENE_REBUILT
            session.record_step(step)
            finish_ui_performance(session)

        def _schedule_section_area_update(self, normal, origin) -> None:
            request = self._section_area_request(normal, origin)
            self._pending_section_area_request = request
            started = self._start_background_task(
                SECTION_AREA_TASK_ID,
                SECTION_AREA_STATUS,
                lambda: self._calculate_section_area(request),
                self._commit_section_area,
                self._handle_section_area_failure,
            )
            if started:
                self.section_area_is_exact = False
                self._section_area_performance = begin_ui_performance(UI_ACTION_SECTION_AREA, str(request[2]))

        def _section_area_request(self, normal, origin) -> tuple:
            return id(self.current_model), tuple(float(value) for value in normal), tuple(float(value) for value in origin)

        def _calculate_section_area(self, request: tuple) -> tuple:
            area, is_exact = self._cross_section_area_with_quality(request[1], request[2])
            return request, area, bool(is_exact)

        def _commit_section_area(self, result) -> None:
            request, area, is_exact = result
            self._finish_section_area_performance()
            if self._section_area_result_current(request):
                self.section_area = area
                self.section_area_is_exact = is_exact
                self._refresh_section_controls()
                return
            self._restart_pending_section_area()

        def _section_area_result_current(self, request: tuple) -> bool:
            pending = getattr(self, "_pending_section_area_request", None)
            return bool(self.section_enabled and request[0] == id(self.current_model) and request == pending)

        def _restart_pending_section_area(self) -> None:
            request = getattr(self, "_pending_section_area_request", None)
            if request is not None and request[0] == id(self.current_model):
                self._schedule_section_area_update(request[1], request[2])

        def _handle_section_area_failure(self, _reason: str) -> None:
            self.section_area_is_exact = False
            self._finish_section_area_performance(RuntimeError(_reason))

        def _finish_section_area_performance(self, error: BaseException | None = None) -> None:
            session = getattr(self, "_section_area_performance", None)
            if session is None:
                return
            if error is None:
                session.record_step(UI_STEP_SECTION_AREA_COMPLETED)
            finish_ui_performance(session, error)
            self._section_area_performance = None

        def open_section_control_dialog(self) -> None:
            """Open the floating fine controls for section cutting."""
            dialog = getattr(self, "section_control_dialog", None)
            if dialog is None:
                dialog = SectionControlDialog(self)
                bind_window_size_state(dialog, WINDOW_GEOMETRY_KEY_SECTION_CONTROL_DIALOG)
                self.section_control_dialog = dialog
                dialog.finished.connect(self._on_section_control_dialog_finished)
            dialog.sync_from_app()
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()

        def _on_section_control_dialog_finished(self, _result: int) -> None:
            self.section_enabled = False
            self._refresh_section_controls()
            if self.current_mesh is not None:
                if not self._apply_fast_section_plane():
                    self.apply_render_settings(reset_camera=False)

        def _section_profile_origin(
            self,
            axis: str,
            normalized_position: float,
            sample_index: int | None = None,
        ) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
            bounds = self._section_profile_bounds(sample_index)
            if bounds is None:
                raise ValueError("No section bounds available")
            centers = (
                (bounds[0] + bounds[1]) * 0.5,
                (bounds[2] + bounds[3]) * 0.5,
                (bounds[4] + bounds[5]) * 0.5,
            )
            axis = axis if axis in SECTION_AXIS_ITEMS else "Z"
            axis_map = {
                "X": ((1.0, 0.0, 0.0), (bounds[0], bounds[1])),
                "Y": ((0.0, 1.0, 0.0), (bounds[2], bounds[3])),
                "Z": ((0.0, 0.0, 1.0), (bounds[4], bounds[5])),
            }
            normal, (lower, upper) = axis_map[axis]
            ratio = max(0.0, min(1.0, float(normalized_position)))
            axis_position = lower + (upper - lower) * ratio
            origin = (
                axis_position if normal[0] else centers[0],
                axis_position if normal[1] else centers[1],
                axis_position if normal[2] else centers[2],
            )
            return normal, origin

        def _section_profile_bounds(self, sample_index: int | None = None):
            mesh = self._section_profile_mesh(sample_index)
            if mesh is None:
                return None
            if sample_index is not None:
                return tuple(float(value) for value in mesh.bounds)
            bounds_provider = getattr(self, "_section_bounds", None)
            return bounds_provider() if callable(bounds_provider) else mesh.bounds

        def _section_profile_mesh_with_quality(self, normal, origin, sample_index: int | None = None):
            if sample_index is None:
                return self._cross_section_mesh_with_quality(normal, origin)
            mesh = self._section_profile_mesh(sample_index)
            if mesh is None or mesh.n_points == 0:
                return None, False
            return self._profile_cross_section_mesh_with_quality(mesh, normal, origin)

        def _profile_cross_section_mesh_with_quality(self, mesh, normal, origin):
            section_lines = self._cross_section_lines(mesh, normal, origin)
            section_mesh = self._section_fill_polygon_mesh(section_lines, normal) if section_lines is not None else None
            if section_mesh is not None and section_mesh.n_cells > 0:
                return section_mesh, True
            return None, False

        def _section_profile_mesh(self, sample_index: int | None = None):
            mesh = getattr(self, "current_mesh", None)
            if sample_index is None:
                return mesh
            region = self._multiple_section_profile_region(sample_index)
            if mesh is None or region is None:
                return None
            return self._extract_section_profile_region_mesh(mesh, region)

        def _extract_section_profile_region_mesh(self, mesh, region: dict):
            try:
                start = int(region.get(MULTIPLE_REGION_START_KEY, 0))
                end = int(region.get(MULTIPLE_REGION_END_KEY, start))
                return mesh.extract_cells(range(start, end)).extract_surface().triangulate().clean()
            except Exception:
                return None

        def open_section_advanced_dialog(self) -> None:
            """Open Section Advanced without starting profile calculation."""
            if not self._section_profile_mesh_available():
                return
            dialog = self._ensure_section_advanced_dialog()
            self._sync_section_advanced_sample_options(dialog)
            dialog.set_status(SECTION_ADVANCED_READY_STATUS, ready=True)
            self._show_section_advanced_dialog(dialog)

        def calculate_section_profile(self) -> None:
            """Start section profile calculation using the selected precision."""
            if not self._section_profile_mesh_available():
                return
            dialog = self._ensure_section_advanced_dialog()
            self._sync_section_advanced_sample_options(dialog)
            self._close_section_profile_worker()
            dialog.set_profile([])
            dialog.set_progress(0)
            dialog.set_status(f"{SECTION_ADVANCED_CALCULATING_STATUS}... 0%", calculating=True)
            self._show_section_advanced_dialog(dialog)
            self._start_section_profile_worker(dialog)

        def _section_profile_mesh_available(self) -> bool:
            if getattr(self, "current_mesh", None) is not None:
                return True
            if self.status is not None:
                self.status.setText("No mesh loaded for section profile.")
            return False

        def _ensure_section_advanced_dialog(self):
            dialog = getattr(self, "section_advanced_dialog", None)
            if dialog is not None:
                return dialog
            dialog = SectionAdvancedDialog(self, self._section_advanced_dialog_parent())
            bind_window_size_state(dialog, WINDOW_GEOMETRY_KEY_SECTION_ADVANCED_DIALOG)
            self.section_advanced_dialog = dialog
            dialog.finished.connect(self._on_section_advanced_dialog_finished)
            return dialog

        def _section_advanced_dialog_parent(self):
            control_dialog = getattr(self, "section_control_dialog", None)
            if control_dialog is not None and control_dialog.isVisible():
                return control_dialog
            return self

        def _show_section_advanced_dialog(self, dialog) -> None:
            parent = self._section_advanced_dialog_parent()
            if dialog.parentWidget() is not parent:
                dialog.setParent(parent, dialog.windowFlags())
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
            self._refresh_section_controls()

        def _start_section_profile_worker(self, dialog) -> None:
            self._section_profile_run_id = int(getattr(self, "_section_profile_run_id", 0)) + 1
            run_id = self._section_profile_run_id
            worker = _SectionProfileWorker(
                self,
                dialog.analysis_axis(),
                dialog.profile_start_percent(),
                dialog.profile_end_percent(),
                dialog.profile_sample_count(),
                run_id,
                dialog.selected_sample_index(),
            )
            thread = QThread(self)
            worker.moveToThread(thread)
            self._connect_section_profile_worker(thread, worker)
            self._section_profile_thread = thread
            self._section_profile_worker = worker
            thread.start()

        def _connect_section_profile_worker(self, thread, worker) -> None:
            worker.profile_ready.connect(self._on_section_profile_ready)
            worker.progress.connect(self._on_section_profile_progress)
            worker.failed.connect(self._on_section_profile_error)
            retain_thread(thread, worker)
            worker.finished.connect(thread.quit)
            worker.finished.connect(self._on_section_profile_finished)
            thread.started.connect(worker.run)
            thread.finished.connect(worker.deleteLater)
            thread.finished.connect(thread.deleteLater)

        def _on_section_profile_ready(self, run_id: int, profile: list[tuple[float, float | None]]) -> None:
            if run_id != getattr(self, "_section_profile_run_id", 0):
                return
            if self.status is not None:
                self.status.setText(SECTION_ADVANCED_DONE_STATUS if profile else "Section profile unavailable.")
            dialog = getattr(self, "section_advanced_dialog", None)
            if dialog is None:
                return
            dialog.set_profile(profile)

        def _on_section_profile_progress(self, run_id: int, done: int, total: int) -> None:
            if run_id != getattr(self, "_section_profile_run_id", 0):
                return
            dialog = getattr(self, "section_advanced_dialog", None)
            if dialog is None:
                return
            dialog.set_profile_progress(done, total)

        def _on_section_profile_error(self, run_id: int, message: str) -> None:
            if run_id != getattr(self, "_section_profile_run_id", 0):
                return
            if self.status is not None:
                self.status.setText(message)
            dialog = getattr(self, "section_advanced_dialog", None)
            if dialog is None:
                return
            dialog.set_status(message)

        def _on_section_profile_finished(self, run_id: int) -> None:
            if run_id != getattr(self, "_section_profile_run_id", 0):
                return
            thread = getattr(self, "_section_profile_thread", None)
            if isinstance(thread, QThread):
                thread.quit()
            self._section_profile_thread = None
            self._section_profile_worker = None

        def _sync_section_advanced_sample_options(self, dialog) -> None:
            dialog.set_sample_options(
                self._section_advanced_sample_options(),
                self._section_advanced_selected_sample_index(dialog),
            )

        def _section_advanced_selected_sample_index(self, dialog) -> int:
            selected = dialog.selected_sample_index()
            if selected is not None:
                return int(selected)
            return int(getattr(self, "multiple_selected_index", 0))

        def _section_advanced_sample_options(self) -> list[tuple[int, str]]:
            if getattr(self, "current_mode", "") != MULTIPLE_MODE:
                return []
            regions = self._multiple_section_profile_regions()
            return [(index, self._multiple_section_sample_label(index, region)) for index, region in enumerate(regions)]

        def _multiple_section_sample_label(self, index: int, region: dict) -> str:
            samples = getattr(self, "multiple_samples", []) or []
            if index < len(samples):
                return str(samples[index].get(MULTIPLE_SAMPLE_NAME_KEY, "") or f"S{index + 1}")
            return str(region.get("name", "") or f"S{index + 1}")

        def _multiple_section_profile_region(self, sample_index: int) -> dict | None:
            regions = self._multiple_section_profile_regions()
            if 0 <= int(sample_index) < len(regions):
                return regions[int(sample_index)]
            return None

        def _multiple_section_profile_regions(self) -> list[dict]:
            overlay = getattr(getattr(self, "current_model", None), "overlay_info", None)
            if not isinstance(overlay, dict) or overlay.get(MULTIPLE_OVERLAY_MODE_KEY) != MULTIPLE_OVERLAY_MODE:
                return []
            return [region for region in overlay.get(MULTIPLE_OVERLAY_REGIONS_KEY, []) if isinstance(region, dict)]

        def _on_section_advanced_dialog_finished(self, _result: int) -> None:
            self._close_section_profile_worker()
            self._refresh_section_controls()

        def _close_section_profile_worker(self) -> None:
            self._section_profile_run_id = int(getattr(self, "_section_profile_run_id", 0)) + 1
            worker = getattr(self, "_section_profile_worker", None)
            if worker is not None:
                worker.request_cancel()
            thread = getattr(self, "_section_profile_thread", None)
            if isinstance(thread, QThread):
                thread.quit()
            self._section_profile_thread = None
            self._section_profile_worker = None

        def open_appearance_dialog(self) -> None:
            if self.appearance_dialog is None:
                self._build_appearance_dialog()
                self.apply_language()
            self.appearance_dialog.show()
            self.appearance_dialog.raise_()
            self.appearance_dialog.activateWindow()
