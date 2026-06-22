
from PySide6.QtCore import QEvent, QObject, Qt, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QGridLayout, QGroupBox,
    QFontComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QSlider, QVBoxLayout,
)
from services.window_size_state import bind_window_size_state

from constants import (
    INPUT_PANEL_CONTROL_MAX_WIDTH,
    INPUT_PANEL_CONTROL_MIN_WIDTH,
    INPUT_PANEL_RIGHT_MIN_WIDTH,
    INPUT_PANEL_WIDTH_SLIDER_WIDTH,
    INPUT_PANEL_WIDTH_SPIN_WIDTH,
    SECTION_AXIS_ITEMS, WINDOW_GEOMETRY_KEY_THEME_DIALOG,
    RUST_ACCELERATION_SETTINGS_LABEL,
    RUST_ACCELERATION_SETTINGS_TOOLTIP,
    C_BG_MAIN, C_BG_SOFT, C_BG_PANEL, C_BG_HEADER_DARK, C_BORDER,
    C_BTN_GREEN, C_BTN_BEIGE, C_BTN_RED, C_BTN_BLUE, C_TEXT_BLUE, MODEL_COLOR,
)
from localization import UI_LABELS
from services.acceleration_settings import set_rust_acceleration_enabled
from styles import get_global_stylesheet
from .button_styles import ButtonFamily, compact_toggle_button_style, set_button_family
from .custom_widgets import _ChoiceButtonGroup
from .navigation import DEFAULT_MAIN_TAB_COLORS


class _SectionProfileWorker(QObject):
    """Background worker that calculates section profile area values."""

    profile_ready = Signal(int, list)
    progress = Signal(int, int, int)
    failed = Signal(int, str)
    finished = Signal(int)

    def __init__(self, app, axis: str, steps: int, run_id: int) -> None:
        super().__init__()
        self.app = app
        self.axis = axis if axis in SECTION_AXIS_ITEMS else "Z"
        self.steps = max(2, int(steps))
        self.run_id = run_id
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
            ratio = index / (self.steps - 1)
            normal, origin = self.app._section_profile_origin(self.axis, ratio)
            cap_mesh, area_is_exact = self.app._section_cap_mesh_with_quality(normal, origin)
            area = self._area_value(cap_mesh, area_is_exact)
            profile.append((ratio * 100.0, area))
            self.progress.emit(self.run_id, index + 1, self.steps)
        self.profile_ready.emit(self.run_id, profile)
        self.finished.emit(self.run_id)

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def _area_value(self, cap_mesh, area_is_exact: bool) -> float | None:
        if not area_is_exact or cap_mesh is None:
            return None
        return self.app._section_cap_area(cap_mesh)


class _SettingsWheelBlocker(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            return True
        return super().eventFilter(obj, event)

class AppearanceThemeMixin:
        def _default_theme_colors(self) -> dict[str, str]:
            return {
                "bg_main": C_BG_MAIN,
                "bg_soft": C_BG_SOFT,
                "bg_panel": C_BG_PANEL,
                "header_dark": C_BG_HEADER_DARK,
                "border": C_BORDER,
                "btn_green": C_BTN_GREEN,
                "btn_beige": C_BTN_BEIGE,
                "btn_red": C_BTN_RED,
                "btn_blue": C_BTN_BLUE,
                "text_blue": C_TEXT_BLUE,
                "model_color": MODEL_COLOR,
                "main_bar_bg": "#E7E3D4",
                "sub_bar_bg": "#EEF2E7",
            }

        def _default_tab_palettes(self) -> dict[str, dict[str, str]]:
            return {key: value.copy() for key, value in DEFAULT_MAIN_TAB_COLORS.items()}

        def _apply_theme(self) -> None:
            self.setStyleSheet(get_global_stylesheet(self.theme_colors))
            if hasattr(self, "_apply_tooltip_style"):
                self._apply_tooltip_style()
            if hasattr(self, "_apply_global_form_control_style"):
                self._apply_global_form_control_style()
            self.current_color = self.theme_colors.get("model_color", self.current_color)
            self._refresh_theme_color_buttons()
            if hasattr(self, "color_preview"):
                self.color_preview.setStyleSheet(
                    f"background: {self.current_color}; border: 1px solid {self.theme_colors.get('border', '#9D9171')}; border-radius: 6px;"
                )
            self.header_frame.setStyleSheet(
                "QFrame#PanelFrame { "
                "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
                "stop:0 #0E2A3B, stop:0.5 #14394C, stop:1 #0E2A3B); "
                "border: 2px solid #9B8141; border-radius: 8px; }"
            )
            if hasattr(self, "main_tab_buttons"):
                self.navigation_builder.refresh_theme()
            if hasattr(self, "display_group") and hasattr(self, "_apply_display_group_style"):
                self._apply_display_group_style()
            self.content_splitter.setStyleSheet(
                "QSplitter::handle { background: #d7ca9b; border-radius: 3px; }"
            )
            self.preview_hint.setStyleSheet(
                "background: rgba(245,245,245,0.92); border: 1px dashed #B0BAC8; "
                "padding: 9px; border-radius: 8px; color: #4A5670;"
            )
            self.apply_language()

        def _set_theme_color(self, key: str) -> None:
            previous = self.theme_colors.get(key, "#FFFFFF")
            dialog = QColorDialog(QColor(previous), self)
            dialog.setWindowTitle(key.replace("_", " ").title())
            dialog.currentColorChanged.connect(lambda color, k=key: self._preview_theme_color(k, color))
            if dialog.exec() == QDialog.DialogCode.Accepted:
                chosen = dialog.selectedColor()
                if not chosen.isValid():
                    self._preview_theme_color(key, QColor(previous))
                    return
                self.theme_colors[key] = chosen.name()
            else:
                self.theme_colors[key] = previous
            if key == "model_color":
                self.current_color = self.theme_colors[key]
            self._apply_theme()

        def _preview_theme_color(self, key: str, color: QColor) -> None:
            if not color.isValid():
                return
            self.theme_colors[key] = color.name()
            if key == "model_color":
                self.current_color = color.name()
            self._apply_theme()
            if key == "model_color" and getattr(self, "current_mesh", None) is not None:
                self.apply_render_settings(reset_camera=False)

        def _reset_theme_color(self, key: str) -> None:
            self.theme_colors[key] = self.default_theme_colors[key]
            if key == "model_color":
                self.current_color = self.theme_colors[key]
            self._apply_theme()
            if key == "model_color" and getattr(self, "current_mesh", None) is not None:
                self.apply_render_settings(reset_camera=False)

        def _refresh_theme_color_buttons(self) -> None:
            for key, button in self.theme_color_buttons.items():
                button.setStyleSheet(
                    f"background: {self.theme_colors.get(key, '#FFFFFF')}; "
                    f"border: 1px solid {self.theme_colors.get('border', '#B8C9D6')}; border-radius: 6px;"
                )
            reset_text = UI_LABELS[self.current_language].get("reset_color", "Reset")
            for key, button in self.theme_reset_buttons.items():
                button.setText(reset_text)
                is_default = self.theme_colors.get(key) == self.default_theme_colors.get(key)
                button.setEnabled(not is_default)

        def _add_theme_color_row(self, layout: QGridLayout, row: int, key: str, label_text: str) -> None:
            label = QLabel(label_text)
            label.setMinimumWidth(125)
            button = QPushButton()
            button.setFixedSize(40, 25)
            button.setStyleSheet(
                f"background: {self.theme_colors[key]}; border: 1px solid {self.theme_colors.get('border', '#B8C9D6')}; border-radius: 6px;"
            )
            button.clicked.connect(lambda: self._set_theme_color(key))
            reset_btn = QPushButton(UI_LABELS[self.current_language].get("reset_color", "Reset"))
            reset_btn.setFixedSize(55, 25)
            reset_btn.setStyleSheet("QPushButton { border-radius: 4px; padding: 0px; }")
            reset_btn.clicked.connect(lambda: self._reset_theme_color(key))
            self.theme_color_buttons[key] = button
            self.theme_reset_buttons[key] = reset_btn
            layout.addWidget(label, row, 0)
            layout.addWidget(button, row, 1)
            layout.addWidget(reset_btn, row, 2)

        def _build_theme_dialog(self) -> None:
            self.theme_dialog = QDialog(self)
            self.theme_dialog.setModal(False)
            self.theme_dialog.setWindowTitle("Theme Settings")
            self.theme_dialog.resize(450, 620)
            self.theme_dialog.setMinimumSize(420, 540)
            self.theme_dialog.setMaximumWidth(520)
            bind_window_size_state(self.theme_dialog, WINDOW_GEOMETRY_KEY_THEME_DIALOG)
            self.theme_dialog.finished.connect(lambda _result: self._set_ui_edit_mode(False))
            dialog_layout = QVBoxLayout(self.theme_dialog)
            dialog_layout.setContentsMargins(8, 8, 8, 8)
            dialog_layout.setSpacing(6)

            left_column = QVBoxLayout()
            left_column.setSpacing(6)
            dialog_layout.addLayout(left_column)

            update_group = QGroupBox("Updates")
            left_column.addWidget(update_group)
            update_layout = QGridLayout(update_group)
            update_layout.setContentsMargins(6, 10, 6, 6)
            update_layout.setHorizontalSpacing(5)
            update_layout.setVerticalSpacing(4)
            update_label = QLabel("Software Update")
            self.settings_update_button = QPushButton("Check Updates")
            set_button_family(self.settings_update_button, ButtonFamily.SETTINGS_UPDATE)
            self.settings_update_button.setFixedSize(140, 35)
            if hasattr(self, "_settings_update_button_style"):
                self.settings_update_button.setStyleSheet(self._settings_update_button_style(False))
            else:
                self.settings_update_button.setStyleSheet(
                    f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; border-radius: 7px; padding: 0px; }}"
                )
            self.settings_update_button.clicked.connect(self.check_for_updates_manual)
            update_layout.addWidget(update_label, 0, 0)
            update_layout.addWidget(self.settings_update_button, 0, 1)
            if hasattr(self, "_apply_update_alert_styles"):
                self._apply_update_alert_styles()

            group = QGroupBox("Theme Colors")
            left_column.addWidget(group)
            grid = QGridLayout(group)
            grid.setContentsMargins(6, 10, 6, 6)
            grid.setHorizontalSpacing(3)
            grid.setVerticalSpacing(3)

            labels = [
                ("bg_main", "Main Background"),
                ("bg_soft", "Soft Background"),
                ("bg_panel", "Panel Background"),
                ("border", "Panel Border"),
                ("header_dark", "Header Dark"),
                ("main_bar_bg", "Main Tab Bar"),
                ("sub_bar_bg", "Sub Tab Bar"),
                ("btn_green", "Green Button"),
                ("btn_beige", "Beige Button"),
                ("btn_red", "Red Button"),
                ("btn_blue", "Blue Button"),
                ("text_blue", "Primary Text Accent"),
                ("model_color", "Model Color"),
            ]
            for idx, (key, label_text) in enumerate(labels):
                self._add_theme_color_row(grid, idx, key, label_text)
            self._refresh_theme_color_buttons()

            ui_group = QGroupBox("Interface")
            left_column.addWidget(ui_group)
            ui_layout = QGridLayout(ui_group)
            ui_layout.setContentsMargins(6, 10, 6, 6)
            ui_layout.setHorizontalSpacing(5)
            ui_layout.setVerticalSpacing(4)

            main_tab_font_label = QLabel("Main Tab Font")
            main_tab_font_spin = QSpinBox()
            main_tab_font_spin.setRange(12, 18)
            main_tab_font_spin.setFixedWidth(70)
            main_tab_font_spin.setValue(max(12, int(self.main_tab_font_size)))
            main_tab_font_spin.valueChanged.connect(self._on_main_tab_font_size_changed)
            self.main_tab_font_spin = main_tab_font_spin
            ui_layout.addWidget(main_tab_font_label, 0, 0)
            ui_layout.addWidget(main_tab_font_spin, 0, 1)

            sub_tab_font_label = QLabel("Sub Tab Font")
            sub_tab_font_spin = QSpinBox()
            sub_tab_font_spin.setRange(12, 18)
            sub_tab_font_spin.setFixedWidth(70)
            sub_tab_font_spin.setValue(max(12, int(self.sub_tab_font_size)))
            sub_tab_font_spin.valueChanged.connect(self._on_sub_tab_font_size_changed)
            self.sub_tab_font_spin = sub_tab_font_spin
            ui_layout.addWidget(sub_tab_font_label, 1, 0)
            ui_layout.addWidget(sub_tab_font_spin, 1, 1)

            action_font_label = QLabel("Actions Button Font")
            action_font_spin = QSpinBox()
            action_font_spin.setRange(12, 18)
            action_font_spin.setFixedWidth(70)
            action_font_spin.setValue(max(12, int(self.action_button_font_size)))
            action_font_spin.valueChanged.connect(self._on_action_button_font_size_changed)
            self.action_font_spin = action_font_spin
            ui_layout.addWidget(action_font_label, 2, 0)
            ui_layout.addWidget(action_font_spin, 2, 1)

            input_font_label = QLabel("Input Button Font")
            input_font_spin = QSpinBox()
            input_font_spin.setRange(12, 18)
            input_font_spin.setFixedWidth(70)
            input_font_spin.setValue(max(12, int(self.input_button_font_size)))
            input_font_spin.valueChanged.connect(self._on_input_button_font_size_changed)
            self.input_font_spin = input_font_spin
            ui_layout.addWidget(input_font_label, 3, 0)
            ui_layout.addWidget(input_font_spin, 3, 1)

            input_text_font_label = QLabel("Input Text Font")
            input_text_font_spin = QSpinBox()
            input_text_font_spin.setRange(12, 18)
            input_text_font_spin.setFixedWidth(70)
            input_text_font_spin.setValue(max(12, int(self.input_text_font_size)))
            input_text_font_spin.valueChanged.connect(self._on_input_text_font_size_changed)
            self.input_text_font_spin = input_text_font_spin
            ui_layout.addWidget(input_text_font_label, 4, 0)
            ui_layout.addWidget(input_text_font_spin, 4, 1)

            merge_font_label = QLabel("Merge Button Font")
            merge_font_spin = QSpinBox()
            merge_font_spin.setRange(12, 16)
            merge_font_spin.setFixedWidth(70)
            merge_font_spin.setValue(max(12, int(self.merge_button_font_size)))
            merge_font_spin.valueChanged.connect(self._on_merge_button_font_size_changed)
            self.merge_font_spin = merge_font_spin
            ui_layout.addWidget(merge_font_label, 5, 0)
            ui_layout.addWidget(merge_font_spin, 5, 1)

            panel_width_label = QLabel("Input Panel Width")
            panel_width_slider = QSlider(Qt.Orientation.Horizontal)
            panel_width_slider.setRange(INPUT_PANEL_CONTROL_MIN_WIDTH, INPUT_PANEL_CONTROL_MAX_WIDTH)
            panel_width_slider.setFixedWidth(INPUT_PANEL_WIDTH_SLIDER_WIDTH)
            panel_width_slider.setValue(int(self.input_panel_width_px))
            panel_width_slider.valueChanged.connect(self._on_input_panel_width_slider_changed)
            self.panel_width_slider = panel_width_slider
            panel_width_spin = QSpinBox()
            panel_width_spin.setRange(INPUT_PANEL_CONTROL_MIN_WIDTH, INPUT_PANEL_CONTROL_MAX_WIDTH)
            panel_width_spin.setSuffix(" px")
            panel_width_spin.setFixedWidth(INPUT_PANEL_WIDTH_SPIN_WIDTH)
            panel_width_spin.setValue(int(self.input_panel_width_px))
            panel_width_spin.valueChanged.connect(self._on_input_panel_width_spin_changed)
            self.panel_width_spin = panel_width_spin
            ui_layout.addWidget(panel_width_label, 6, 0)
            ui_layout.addWidget(panel_width_slider, 6, 1)
            ui_layout.addWidget(panel_width_spin, 6, 2)

            text_select_cb = QCheckBox("Allow mouse text selection")
            text_select_cb.setChecked(self.text_selection_enabled)
            text_select_cb.toggled.connect(self._on_text_selection_toggled)
            self.text_select_checkbox = text_select_cb
            ui_layout.addWidget(QLabel("Text Selection"), 7, 0)
            ui_layout.addWidget(text_select_cb, 7, 1, 1, 2)

            rust_acceleration_cb = QCheckBox(RUST_ACCELERATION_SETTINGS_LABEL)
            rust_acceleration_cb.setChecked(bool(self.rust_acceleration_enabled))
            rust_acceleration_cb.setToolTip(RUST_ACCELERATION_SETTINGS_TOOLTIP)
            rust_acceleration_cb.toggled.connect(self._on_rust_acceleration_toggled)
            self.rust_acceleration_checkbox = rust_acceleration_cb
            ui_layout.addWidget(QLabel("Native Backend"), 8, 0)
            ui_layout.addWidget(rust_acceleration_cb, 8, 1, 1, 2)
            left_column.addStretch(1)

            edit_group = QGroupBox("UI Edit Mode", self.theme_dialog)
            edit_group.hide()
            edit_layout = QGridLayout(edit_group)
            edit_layout.setContentsMargins(8, 12, 8, 8)
            edit_layout.setHorizontalSpacing(8)
            edit_layout.setVerticalSpacing(6)

            edit_toggle = QCheckBox("Enable UI editing")
            edit_toggle.setChecked(self.ui_edit_mode_enabled)
            edit_toggle.toggled.connect(self._set_ui_edit_mode)
            self.ui_edit_toggle = edit_toggle
            edit_layout.addWidget(QLabel("Edit Mode"), 0, 0)
            edit_layout.addWidget(edit_toggle, 0, 1, 1, 2)

            self.ui_edit_selected_label = QLabel("Selected: none")
            self.ui_edit_selected_label.setWordWrap(True)
            edit_layout.addWidget(self.ui_edit_selected_label, 1, 0, 1, 3)

            self.ui_edit_geometry_controls = {}
            for row, (key, label_text, maximum) in enumerate(
                [
                    ("x", "X", 4000),
                    ("y", "Y", 4000),
                    ("width", "Width", 2400),
                    ("height", "Height", 1600),
                ],
                start=2,
            ):
                spin = QSpinBox()
                spin.setRange(0, maximum)
                spin.setSuffix(" px")
                spin.valueChanged.connect(self._apply_ui_edit_geometry)
                self.ui_edit_geometry_controls[key] = spin
                edit_layout.addWidget(QLabel(label_text), row, 0)
                edit_layout.addWidget(spin, row, 1)

            style_combo = QComboBox()
            style_combo.addItems(self._ui_edit_button_presets().keys())
            style_combo.setMinimumWidth(240)
            style_combo.currentTextChanged.connect(self._apply_ui_edit_style_preset)
            self.ui_edit_style_combo = style_combo
            edit_layout.addWidget(QLabel("Button Type"), 6, 0)
            edit_layout.addWidget(style_combo, 6, 1, 1, 2)

            dropdown_style_combo = QComboBox()
            dropdown_style_combo.addItems(self._ui_edit_dropdown_presets().keys())
            dropdown_style_combo.setMinimumWidth(240)
            dropdown_style_combo.currentTextChanged.connect(self._apply_ui_edit_dropdown_preset)
            self.ui_edit_dropdown_style_combo = dropdown_style_combo
            edit_layout.addWidget(QLabel("Dropdown Type"), 7, 0)
            edit_layout.addWidget(dropdown_style_combo, 7, 1, 1, 2)

            font_family_combo = QFontComboBox()
            font_family_combo.setMinimumWidth(240)
            font_family_combo.currentFontChanged.connect(lambda _font: self._apply_ui_edit_font())
            self.ui_edit_font_family_combo = font_family_combo
            edit_layout.addWidget(QLabel("Font"), 8, 0)
            edit_layout.addWidget(font_family_combo, 8, 1, 1, 2)

            font_row = QHBoxLayout()
            font_row.setSpacing(5)
            font_size_spin = QSpinBox()
            font_size_spin.setRange(10, 48)
            font_size_spin.setSuffix(" pt")
            font_size_spin.valueChanged.connect(lambda _value: self._apply_ui_edit_font())
            bold_checkbox = QCheckBox("Bold")
            italic_checkbox = QCheckBox("Italic")
            bold_checkbox.toggled.connect(lambda _checked: self._apply_ui_edit_font())
            italic_checkbox.toggled.connect(lambda _checked: self._apply_ui_edit_font())
            self.ui_edit_font_size_spin = font_size_spin
            self.ui_edit_bold_checkbox = bold_checkbox
            self.ui_edit_italic_checkbox = italic_checkbox
            font_row.addWidget(font_size_spin)
            font_row.addWidget(bold_checkbox)
            font_row.addWidget(italic_checkbox)
            edit_layout.addWidget(QLabel("Text Style"), 9, 0)
            edit_layout.addLayout(font_row, 9, 1, 1, 2)

            text_edit = QLineEdit()
            text_edit.setPlaceholderText("Selected widget text")
            text_edit.textEdited.connect(self._apply_ui_edit_text)
            self.ui_edit_text_edit = text_edit
            edit_layout.addWidget(QLabel("Text"), 10, 0)
            edit_layout.addWidget(text_edit, 10, 1, 1, 2)

            padding_row = QHBoxLayout()
            padding_row.setSpacing(5)
            padding_x_spin = QSpinBox()
            padding_x_spin.setRange(0, 40)
            padding_x_spin.setSuffix(" x")
            padding_x_spin.valueChanged.connect(lambda _value: self._apply_ui_edit_layout_style())
            padding_y_spin = QSpinBox()
            padding_y_spin.setRange(0, 30)
            padding_y_spin.setSuffix(" y")
            padding_y_spin.valueChanged.connect(lambda _value: self._apply_ui_edit_layout_style())
            self.ui_edit_padding_x_spin = padding_x_spin
            self.ui_edit_padding_y_spin = padding_y_spin
            padding_row.addWidget(padding_x_spin)
            padding_row.addWidget(padding_y_spin)
            edit_layout.addWidget(QLabel("Inner Space"), 11, 0)
            edit_layout.addLayout(padding_row, 11, 1, 1, 2)

            alignment_combo = QComboBox()
            alignment_combo.addItems(["Keep", "Left", "Center", "Right"])
            alignment_combo.setMinimumWidth(240)
            alignment_combo.currentTextChanged.connect(lambda _text: self._apply_ui_edit_layout_style())
            self.ui_edit_alignment_combo = alignment_combo
            edit_layout.addWidget(QLabel("Text Align"), 12, 0)
            edit_layout.addWidget(alignment_combo, 12, 1, 1, 2)

            radius_spin = QSpinBox()
            radius_spin.setRange(0, 40)
            radius_spin.setSuffix(" px")
            radius_spin.valueChanged.connect(lambda _value: self._apply_ui_edit_layout_style())
            self.ui_edit_radius_spin = radius_spin
            edit_layout.addWidget(QLabel("Corner Radius"), 13, 0)
            edit_layout.addWidget(radius_spin, 13, 1, 1, 2)

            snap_row = QHBoxLayout()
            snap_row.setSpacing(5)
            snap_toggle = QCheckBox("Snap")
            snap_toggle.setChecked(self.ui_edit_snap_enabled)
            snap_toggle.toggled.connect(self._set_ui_edit_snap_enabled)
            snap_size_spin = QSpinBox()
            snap_size_spin.setRange(1, 80)
            snap_size_spin.setSuffix(" px")
            snap_size_spin.setValue(int(self.ui_edit_snap_size))
            snap_size_spin.valueChanged.connect(self._set_ui_edit_snap_size)
            self.ui_edit_snap_toggle = snap_toggle
            self.ui_edit_snap_size_spin = snap_size_spin
            snap_row.addWidget(snap_toggle)
            snap_row.addWidget(snap_size_spin)
            edit_layout.addWidget(QLabel("Snap Grid"), 14, 0)
            edit_layout.addLayout(snap_row, 14, 1, 1, 2)

            guide_row = QHBoxLayout()
            guide_row.setSpacing(5)
            guides_toggle = QCheckBox("Guides")
            guides_toggle.setChecked(self.ui_edit_guides_enabled)
            guides_toggle.toggled.connect(self._set_ui_edit_guides_enabled)
            guide_tolerance_spin = QSpinBox()
            guide_tolerance_spin.setRange(1, 24)
            guide_tolerance_spin.setSuffix(" px")
            guide_tolerance_spin.setValue(int(self.ui_edit_guide_tolerance))
            guide_tolerance_spin.valueChanged.connect(self._set_ui_edit_guide_tolerance)
            self.ui_edit_guides_toggle = guides_toggle
            self.ui_edit_guide_tolerance_spin = guide_tolerance_spin
            guide_row.addWidget(guides_toggle)
            guide_row.addWidget(guide_tolerance_spin)
            edit_layout.addWidget(QLabel("Smart Guides"), 15, 0)
            edit_layout.addLayout(guide_row, 15, 1, 1, 2)

            color_row = QHBoxLayout()
            color_row.setSpacing(5)
            background_btn = QPushButton("Background")
            text_btn = QPushButton("Text")
            border_btn = QPushButton("Border")
            background_btn.clicked.connect(lambda: self._apply_ui_edit_color("background"))
            text_btn.clicked.connect(lambda: self._apply_ui_edit_color("text"))
            border_btn.clicked.connect(lambda: self._apply_ui_edit_color("border"))
            color_row.addWidget(background_btn)
            color_row.addWidget(text_btn)
            color_row.addWidget(border_btn)
            edit_layout.addWidget(QLabel("Colors"), 16, 0)
            edit_layout.addLayout(color_row, 16, 1, 1, 2)

            export_btn = QPushButton("Export All UI Changes")
            export_btn.clicked.connect(self.export_ui_edit_changes)
            self.ui_edit_export_btn = export_btn
            edit_layout.addWidget(export_btn, 17, 1, 1, 2)

            self.ui_edit_changes_label = QLabel("Changed widgets: 0")
            self.ui_edit_status_label = QLabel("Edit mode is OFF")
            self.ui_edit_status_label.setWordWrap(True)
            edit_layout.addWidget(self.ui_edit_changes_label, 18, 0, 1, 3)
            edit_layout.addWidget(self.ui_edit_status_label, 19, 0, 1, 3)
            self._install_settings_wheel_blocker()

        def _install_settings_wheel_blocker(self) -> None:
            self._settings_wheel_blocker = _SettingsWheelBlocker(self.theme_dialog)
            for widget_type in (QSpinBox, QSlider, QComboBox, QFontComboBox):
                for widget in self.theme_dialog.findChildren(widget_type):
                    widget.installEventFilter(self._settings_wheel_blocker)

        def _on_text_selection_toggled(self, enabled: bool) -> None:
            self.text_selection_enabled = enabled
            self._apply_text_selection(enabled)

        def _on_rust_acceleration_toggled(self, enabled: bool) -> None:
            self.rust_acceleration_enabled = bool(enabled)
            set_rust_acceleration_enabled(self.rust_acceleration_enabled)
            if hasattr(self, "_schedule_left_panel_state_save"):
                self._schedule_left_panel_state_save()

        def _apply_text_selection(self, enabled: bool) -> None:
            flag = (
                Qt.TextInteractionFlag.TextSelectableByMouse |
                Qt.TextInteractionFlag.TextSelectableByKeyboard
            ) if enabled else Qt.TextInteractionFlag.NoTextInteraction
            for widget in self.findChildren(QLabel):
                widget.setTextInteractionFlags(flag)

        def open_theme_dialog(self) -> None:
            if self.theme_dialog is None:
                return
            if hasattr(self, "_apply_global_form_control_style"):
                self._apply_global_form_control_style()
            if hasattr(self, "_acknowledge_settings_update_alert"):
                self._acknowledge_settings_update_alert()
            if hasattr(self, "_apply_update_alert_styles"):
                self._apply_update_alert_styles()
            self.theme_dialog.show()
            self.theme_dialog.raise_()
            self.theme_dialog.activateWindow()

        def _on_merge_button_font_size_changed(self, value: int) -> None:
            self.merge_button_font_size = max(12, int(value))
            self._refresh_merge_button_styles()

        def _on_main_tab_font_size_changed(self, value: int) -> None:
            self.main_tab_font_size = max(12, int(value))
            self.navigation_builder._apply_tab_styles()

        def _on_sub_tab_font_size_changed(self, value: int) -> None:
            self.sub_tab_font_size = max(12, int(value))
            self.navigation_builder._apply_tab_styles()

        def _on_action_button_font_size_changed(self, value: int) -> None:
            self.action_button_font_size = max(12, int(value))
            self._refresh_action_button_styles()

        def _on_input_button_font_size_changed(self, value: int) -> None:
            self.input_button_font_size = max(12, int(value))
            app = QApplication.instance()
            if app is not None:
                app.setProperty("input_button_font_size", self.input_button_font_size)
            self._refresh_input_button_styles()
            if hasattr(self, "_apply_global_form_control_style"):
                self._apply_global_form_control_style()

        def _on_input_text_font_size_changed(self, value: int) -> None:
            self.input_text_font_size = max(12, int(value))
            self._refresh_input_text_styles()
            if hasattr(self, "_apply_global_form_control_style"):
                self._apply_global_form_control_style()

        def _on_input_panel_width_slider_changed(self, value: int) -> None:
            self._set_input_panel_width(int(value), update_controls=False, remember_manual=True)
            if hasattr(self, "panel_width_spin"):
                self.panel_width_spin.blockSignals(True)
                self.panel_width_spin.setValue(int(value))
                self.panel_width_spin.blockSignals(False)

        def _on_input_panel_width_spin_changed(self, value: int) -> None:
            self._set_input_panel_width(int(value), update_controls=False, remember_manual=True)
            if hasattr(self, "panel_width_slider"):
                self.panel_width_slider.blockSignals(True)
                self.panel_width_slider.setValue(int(value))
                self.panel_width_slider.blockSignals(False)

        def _on_content_splitter_moved(self, pos: int, index: int) -> None:
            left_width = self.content_splitter.sizes()[0]
            self._set_input_panel_width(int(left_width), update_controls=True, remember_manual=True)
            if hasattr(self, "_schedule_layout_repaint"):
                self._schedule_layout_repaint()

        def _set_input_panel_width(
            self,
            width: int,
            update_controls: bool = True,
            remember_manual: bool = False,
        ) -> None:
            width = self._clamp_input_panel_width(width)
            self._remember_manual_input_panel_width(width, remember_manual)
            self.input_panel_width_px = width
            self._apply_panel_width_controls(width, update_controls)

        def _clamp_input_panel_width(self, width: int) -> int:
            return max(
                INPUT_PANEL_CONTROL_MIN_WIDTH,
                min(INPUT_PANEL_CONTROL_MAX_WIDTH, int(width)),
            )

        def _remember_manual_input_panel_width(self, width: int, remember_manual: bool) -> None:
            if not remember_manual:
                return
            if getattr(self, "_programmatic_panel_resize", False):
                return
            if not hasattr(self, "_manual_input_panel_width_by_mode"):
                return
            if self.current_mode is not None:
                self._manual_input_panel_width_by_mode[self.current_mode] = width
            if hasattr(self, "_schedule_left_panel_state_save"):
                self._schedule_left_panel_state_save()

        def _apply_panel_width_controls(self, width: int, update_controls: bool) -> None:
            if hasattr(self, "left_panel") and self.left_panel is not None:
                self.left_panel.setMinimumWidth(INPUT_PANEL_CONTROL_MIN_WIDTH)
                self.left_panel.setMaximumWidth(INPUT_PANEL_CONTROL_MAX_WIDTH)
            if hasattr(self, "content_splitter") and self.content_splitter is not None:
                total = max(sum(self.content_splitter.sizes()), 1000)
                self.content_splitter.setSizes([width, max(INPUT_PANEL_RIGHT_MIN_WIDTH, total - width)])
            if update_controls:
                if hasattr(self, "panel_width_slider"):
                    self.panel_width_slider.blockSignals(True)
                    self.panel_width_slider.setValue(width)
                    self.panel_width_slider.blockSignals(False)
                if hasattr(self, "panel_width_spin"):
                    self.panel_width_spin.blockSignals(True)
                    self.panel_width_spin.setValue(width)
                    self.panel_width_spin.blockSignals(False)

        def _refresh_merge_button_styles(self) -> None:
            merge_groups = [("Hybrid", getattr(self, "hybrid_merge_widgets", []))]
            merge_groups.extend(
                (mode, getattr(self, self._sequential_mode_state(mode)["merge_widgets_attr"], []))
                for mode in self.sub_tabs_by_main.get("fusion", [])
                if self._is_fusion_mode(mode)
            )
            for mode, merge_widgets in merge_groups:
                for merge_widget in merge_widgets:
                    method = merge_widget.get("method")
                    if method is not None:
                        active_display = method.currentText()
                        for display_name, button in merge_widget.get("method_buttons", {}).items():
                            button.setStyleSheet(
                                self.page_builder._merge_method_button_style(display_name == active_display)
                            )
                        if self._is_fusion_mode(mode):
                            active_group = self.page_builder._fusion_group_for_display_name(active_display)
                            for group_name, button in merge_widget.get("group_buttons", {}).items():
                                button.setStyleSheet(
                                    self.page_builder._merge_group_button_style(group_name == active_group)
                                )

        def _refresh_action_button_styles(self) -> None:
            if hasattr(self, "sticky_generate_btn"):
                self.sticky_generate_btn.setStyleSheet(self.page_builder._action_button_style(C_BTN_GREEN))
                self.sticky_preview_btn.setStyleSheet(self.page_builder._action_button_style(C_BTN_BLUE))
                self.sticky_save_btn.setStyleSheet(self.page_builder._action_button_style(C_BTN_BEIGE))
                self.sticky_stop_btn.setStyleSheet(self.page_builder._action_button_style(C_BTN_RED))

        def _refresh_input_button_styles(self) -> None:
            self.page_builder.refresh_lattice_family_ui()
            for mode, buttons in getattr(self, "coordinate_selector_buttons", {}).items():
                active_system = self.coordinate_systems.get(mode, "cartesian")
                if mode == "Gradient":
                    active_system = getattr(self, "_gradient_coord_system", "cartesian")
                for key, button in buttons.items():
                    button.setStyleSheet(self.page_builder._gradient_coord_button_style(key == active_system))
            if hasattr(self, "_gradient_btn_density") and hasattr(self, "_set_gradient_mode"):
                self.page_builder._set_gradient_coordinate_system(getattr(self, "_gradient_coord_system", "cartesian"))
                self._set_gradient_mode(getattr(self, "_gradient_mode", "density"))
            for choice_group in self.findChildren(_ChoiceButtonGroup):
                if hasattr(choice_group, "_apply_styles"):
                    choice_group._apply_styles()

        def _refresh_input_text_styles(self) -> None:
            font_px = int(self.input_text_font_size)
            if hasattr(self, "sticky_actions_title"):
                self._apply_widget_font_px(self.sticky_actions_title, font_px)
            if hasattr(self, "sticky_mesh_label"):
                self._apply_widget_font_px(self.sticky_mesh_label, font_px)
            if hasattr(self, "stacked_widget"):
                for widget in self.stacked_widget.findChildren(QLabel):
                    self._apply_widget_font_px(widget, font_px)
                for widget in self.stacked_widget.findChildren(QCheckBox):
                    self._apply_widget_font_px(widget, font_px)

        def _refresh_matte_controls(self) -> None:
            active = bool(getattr(self, "matte_enabled", False))
            for button_name, active_text, inactive_text in (
                ("matte_button", "On", "Off"),
                ("matte_quick_button", "Matte", "Matte"),
            ):
                button = getattr(self, button_name, None)
                if button is None:
                    continue
                button.blockSignals(True)
                button.setChecked(active)
                button.setText(active_text if active else inactive_text)
                button.blockSignals(False)
                if button_name == "matte_quick_button" and hasattr(self, "_sub_tabs_display_button_style"):
                    button.setStyleSheet(self._sub_tabs_display_button_style(active))
                else:
                    button.setStyleSheet(compact_toggle_button_style(active))
            for slider_name in ("matte_slider",):
                slider = getattr(self, slider_name, None)
                if slider is None:
                    continue
                slider.blockSignals(True)
                slider.setValue(int(getattr(self, "matte_strength", 35)))
                slider.blockSignals(False)
                slider.setEnabled(active)
            dialog = getattr(self, "matte_control_dialog", None)
            if dialog is not None:
                dialog.sync_from_app()
