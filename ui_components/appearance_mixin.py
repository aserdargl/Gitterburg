import re

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QGridLayout, QGroupBox,
    QFontComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QSlider, QVBoxLayout, QWidget,
)

from constants import (
    C_BG_MAIN, C_BG_SOFT, C_BG_PANEL, C_BG_HEADER_DARK, C_BORDER,
    C_BTN_GREEN, C_BTN_BEIGE, C_BTN_RED, C_BTN_BLUE, C_TEXT_BLUE, MODEL_COLOR,
)
from localization import UI_LABELS
from styles import get_global_stylesheet
from .custom_widgets import _ChoiceButtonGroup, _NoScrollSlider, _azimuth_to_slider, _elevation_to_slider
from .navigation import DEFAULT_MAIN_TAB_COLORS


class _SettingsWheelBlocker(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            return True
        return super().eventFilter(obj, event)


class AppearanceMixin:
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
            f"QFrame#PanelFrame {{ "
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 #0E2A3B, stop:0.5 #14394C, stop:1 #0E2A3B); "
            f"border: 2px solid #9B8141; border-radius: 8px; }}"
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
        is_tr = self.current_language == "TR"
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
        self.theme_dialog.finished.connect(lambda _result: self._set_ui_edit_mode(False))
        dialog_layout = QVBoxLayout(self.theme_dialog)
        dialog_layout.setContentsMargins(8, 8, 8, 8)
        dialog_layout.setSpacing(6)

        left_column = QVBoxLayout()
        left_column.setSpacing(6)
        dialog_layout.addLayout(left_column)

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
        panel_width_slider.setRange(280, 720)
        panel_width_slider.setFixedWidth(160)
        panel_width_slider.setValue(int(self.input_panel_width_px))
        panel_width_slider.valueChanged.connect(self._on_input_panel_width_slider_changed)
        self.panel_width_slider = panel_width_slider
        panel_width_spin = QSpinBox()
        panel_width_spin.setRange(280, 720)
        panel_width_spin.setSuffix(" px")
        panel_width_spin.setFixedWidth(80)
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
        self._set_input_panel_width(int(value), update_controls=False)
        if hasattr(self, "panel_width_spin"):
            self.panel_width_spin.blockSignals(True)
            self.panel_width_spin.setValue(int(value))
            self.panel_width_spin.blockSignals(False)

    def _on_input_panel_width_spin_changed(self, value: int) -> None:
        self._set_input_panel_width(int(value), update_controls=False)
        if hasattr(self, "panel_width_slider"):
            self.panel_width_slider.blockSignals(True)
            self.panel_width_slider.setValue(int(value))
            self.panel_width_slider.blockSignals(False)

    def _on_content_splitter_moved(self, pos: int, index: int) -> None:
        left_width = self.content_splitter.sizes()[0]
        if not getattr(self, "_programmatic_panel_resize", False):
            self._auto_region_panel_width = False
        self._set_input_panel_width(int(left_width), update_controls=True)
        if hasattr(self, "_schedule_layout_repaint"):
            self._schedule_layout_repaint()

    def _set_input_panel_width(self, width: int, update_controls: bool = True) -> None:
        width = max(280, min(720, int(width)))
        self.input_panel_width_px = width
        if hasattr(self, "left_panel") and self.left_panel is not None:
            self.left_panel.setMinimumWidth(280)
            self.left_panel.setMaximumWidth(720)
        if hasattr(self, "content_splitter") and self.content_splitter is not None:
            total = max(sum(self.content_splitter.sizes()), 1000)
            self.content_splitter.setSizes([width, max(480, total - width)])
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
        button_style = (
            "QPushButton { background: #3B5323; color: white; font-weight: 700; "
            "border-radius: 5px; border: 1px solid #2A3C18; padding: 0px; font-size: 10px; }"
            if active else
            "QPushButton { background: #F7F4E8; color: #1E2E4A; font-weight: 700; "
            "border-radius: 5px; border: 1px solid #B8C3D1; padding: 0px; font-size: 10px; }"
        )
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
            button.setStyleSheet(button_style)
        for slider_name in ("matte_slider", "matte_quick_slider"):
            slider = getattr(self, slider_name, None)
            if slider is None:
                continue
            slider.blockSignals(True)
            slider.setValue(int(getattr(self, "matte_strength", 35)))
            slider.blockSignals(False)
            slider.setEnabled(active)
            if slider_name == "matte_quick_slider":
                panel = getattr(self, "matte_quick_panel", None)
                slider.setVisible(bool(panel is not None and panel.isVisible()))
        value_label = getattr(self, "matte_quick_value", None)
        if value_label is not None:
            value_label.setText(str(int(getattr(self, "matte_strength", 35))))

    def _apply_widget_font_px(self, widget, font_px: int) -> None:
        style = widget.styleSheet() or ""
        if "font-size:" in style:
            style = re.sub(r"font-size:\s*\d+px;", "", style)
        widget.setStyleSheet(f"{style} font-size: {font_px}px;".strip())

    def _build_appearance_dialog(self) -> None:
        self.appearance_dialog = QDialog(self)
        self.appearance_dialog.setModal(False)
        self.appearance_dialog.setWindowTitle(UI_LABELS["EN"]["display_panel"])
        self.appearance_dialog.resize(430, 300)

        dialog_layout = QVBoxLayout(self.appearance_dialog)
        dialog_layout.setContentsMargins(10, 10, 10, 10)
        dialog_layout.setSpacing(6)

        controls = QGroupBox(UI_LABELS["EN"]["display_panel"])
        dialog_layout.addWidget(controls)
        self.appearance_dialog_group = controls
        appearance_layout = QGridLayout(controls)
        appearance_layout.setContentsMargins(8, 11, 8, 8)
        appearance_layout.setHorizontalSpacing(6)
        appearance_layout.setVerticalSpacing(5)

        self.color_label = QLabel("Color")
        self.color_preview = QPushButton()
        self.color_preview.setFixedSize(34, 20)
        self.color_preview.setStyleSheet(
            f"background: {MODEL_COLOR}; border: 1px solid #9D9171; border-radius: 6px;"
        )
        self.color_preview.clicked.connect(self.select_color)

        self.tone_label = QLabel("Tone")
        self.tone_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.tone_slider.setRange(-300, 300)
        self.tone_slider.setValue(0)
        self.tone_slider.setFixedHeight(16)
        self.tone_slider.valueChanged.connect(self.on_tone_changed)

        self.lighting_label = QLabel("Lighting")
        self.lighting_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.lighting_slider.setRange(0, 200)
        self.lighting_slider.setValue(100)
        self.lighting_slider.setFixedHeight(16)
        self.lighting_slider.valueChanged.connect(self.on_lighting_changed)

        self.matte_label = QLabel("Matte")
        self.matte_button = QPushButton("Off")
        self.matte_button.setCheckable(True)
        self.matte_button.setChecked(bool(getattr(self, "matte_enabled", False)))
        self.matte_button.setFixedSize(45, 20)
        self.matte_button.clicked.connect(self.on_matte_toggled)
        self.matte_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.matte_slider.setRange(0, 100)
        self.matte_slider.setValue(int(getattr(self, "matte_strength", 35)))
        self.matte_slider.setFixedHeight(16)
        self.matte_slider.valueChanged.connect(self.on_matte_strength_changed)
        matte_row = QHBoxLayout()
        matte_row.setContentsMargins(0, 0, 0, 0)
        matte_row.setSpacing(5)
        matte_row.addWidget(self.matte_button)
        matte_row.addWidget(self.matte_slider, 1)
        matte_widget = QWidget()
        matte_widget.setLayout(matte_row)
        self._refresh_matte_controls()

        self.roughness_label = QLabel("Roughness")
        self.roughness_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.roughness_slider.setRange(0, 100)
        self.roughness_slider.setValue(28)
        self.roughness_slider.setFixedHeight(16)
        self.roughness_slider.valueChanged.connect(self._fast_update_color)

        self.metallic_label = QLabel("Metallic")
        self.metallic_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.metallic_slider.setRange(0, 100)
        self.metallic_slider.setValue(18)
        self.metallic_slider.setFixedHeight(16)
        self.metallic_slider.valueChanged.connect(self._fast_update_color)

        self.light_az_label = QLabel("Light Az.")
        self.light_az_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.light_az_slider.setRange(-100, 100)
        self.light_az_slider.setValue(_azimuth_to_slider(45))
        self.light_az_slider.setFixedHeight(16)
        self.light_az_slider.valueChanged.connect(self._update_key_light)

        self.light_el_label = QLabel("Light El.")
        self.light_el_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.light_el_slider.setRange(-100, 100)
        self.light_el_slider.setValue(_elevation_to_slider(35))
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
        appearance_layout.addWidget(self.color_preview,    0, 1)
        appearance_layout.addWidget(self.tone_label,       1, 0)
        appearance_layout.addWidget(self.tone_slider,      1, 1)
        appearance_layout.addWidget(self.lighting_label,   2, 0)
        appearance_layout.addWidget(self.lighting_slider,  2, 1)
        appearance_layout.addWidget(self.matte_label,      3, 0)
        appearance_layout.addWidget(matte_widget,          3, 1)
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
        appearance_layout.addWidget(self.presets_label, 8, 0)
        appearance_layout.addWidget(preset_widget,      8, 1)

        self.section_group = QGroupBox("Section Cut")
        dialog_layout.addWidget(self.section_group)
        section_layout = QVBoxLayout(self.section_group)
        section_layout.setContentsMargins(8, 11, 8, 8)
        section_layout.setSpacing(5)

        self.section_toggle = QCheckBox("Enable Section")
        self.section_toggle.toggled.connect(self._on_section_toggle_changed)
        section_layout.addWidget(self.section_toggle)

        self.section_axis_widget = QWidget()
        section_axis_row = QHBoxLayout(self.section_axis_widget)
        section_axis_row.setContentsMargins(0, 0, 0, 0)
        section_axis_row.setSpacing(1)
        self.section_axis_buttons = {}
        for axis in ["X", "Y", "Z"]:
            btn = QPushButton(axis)
            btn.setCheckable(True)
            btn.setFixedSize(24, 24)
            btn.clicked.connect(lambda _checked=False, a=axis: self._set_section_axis(a))
            self.section_axis_buttons[axis] = btn
            section_axis_row.addWidget(btn)
        section_axis_row.addStretch()
        section_layout.addWidget(self.section_axis_widget)

        self.section_slider_widget = QWidget()
        slider_row = QHBoxLayout(self.section_slider_widget)
        slider_row.setContentsMargins(0, 0, 0, 0)
        slider_row.setSpacing(6)
        self.section_position_label = QLabel("Position")
        self.section_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.section_slider.setRange(-100, 100)
        self.section_slider.setValue(self.section_position)
        self.section_slider.valueChanged.connect(self._on_section_slider_changed)
        self.section_value_label = QLabel("0%")
        self.section_value_label.setFixedWidth(46)
        slider_row.addWidget(self.section_position_label)
        slider_row.addWidget(self.section_slider, 1)
        slider_row.addWidget(self.section_value_label)
        section_layout.addWidget(self.section_slider_widget)
        self._refresh_section_controls()

    def _reposition_section_panel(self) -> None:
        panel = getattr(self, "section_quick_panel", None)
        preview = getattr(self, "preview_container", None)
        if panel is None or preview is None:
            return

        panel.adjustSize()
        panel_width = max(panel.sizeHint().width(), 190)
        panel_height = max(panel.sizeHint().height(), 96)
        panel.resize(panel_width, panel_height)

        top_left = preview.mapTo(self, QPoint(0, 0))
        margin = 12
        x = top_left.x() + max(0, preview.width() - panel_width - margin)
        y = top_left.y() + max(0, preview.height() - panel_height - margin)
        panel.move(x, y)

    def _refresh_section_controls(self) -> None:
        if hasattr(self, "section_button"):
            self.section_button.blockSignals(True)
            self.section_button.setChecked(self.section_enabled)
            self.section_button.setText("Kesit" if getattr(self, "current_language", "EN") == "TR" else "Section")
            self.section_button.blockSignals(False)
        if hasattr(self, "section_toggle"):
            self.section_toggle.blockSignals(True)
            self.section_toggle.setChecked(self.section_enabled)
            self.section_toggle.blockSignals(False)
        if hasattr(self, "section_slider"):
            self.section_slider.setEnabled(self.section_enabled)
            self.section_slider.blockSignals(True)
            self.section_slider.setValue(int(self.section_position))
            self.section_slider.blockSignals(False)
            value = int(self.section_position)
            self.section_value_label.setText("0%" if value == 0 else f"{value:+d}%")
        if hasattr(self, "section_quick_panel"):
            # Panel is a floating overlay; show/hide without touching the layout.
            if self.section_enabled:
                self.section_quick_panel.show()
            else:
                self.section_quick_panel.hide()
        if hasattr(self, "section_quick_slider"):
            self.section_quick_slider.setEnabled(self.section_enabled)
            self.section_quick_slider.blockSignals(True)
            self.section_quick_slider.setValue(int(self.section_position))
            self.section_quick_slider.blockSignals(False)
            value = int(self.section_position)
            if hasattr(self.section_quick_value_label, "set_percent_value"):
                self.section_quick_value_label.set_percent_value(value)
            else:
                self.section_quick_value_label.setText("0%" if value == 0 else f"{value:+d}%")
        if hasattr(self, "section_axis_widget"):
            self.section_axis_widget.setVisible(self.section_enabled)
        if hasattr(self, "section_slider_widget"):
            self.section_slider_widget.setVisible(self.section_enabled)
        if hasattr(self, "section_axis_buttons"):
            for axis, button in self.section_axis_buttons.items():
                checked = axis == self.section_axis
                button.blockSignals(True)
                button.setChecked(checked)
                button.blockSignals(False)
                button.setStyleSheet(
                    "QPushButton { background: #FFFFFF; color: #18212F; font-weight: 700; "
                    "border-radius: 5px; border: 1px solid #CBD5E1; padding: 0px; "
                    "font-size: 10px; text-align: center; }"
                    "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
                    "QPushButton:checked { background: #6C735B; color: #FFFFFF; border: 1px solid #565D48; }"
                    "QPushButton:pressed { background: #EEF2F7; border: 1px solid #64748B; padding: 0px; }"
                )
        if hasattr(self, "section_quick_axis_buttons"):
            for axis, button in self.section_quick_axis_buttons.items():
                checked = axis == self.section_axis
                button.blockSignals(True)
                button.setChecked(checked)
                button.blockSignals(False)
                button.setStyleSheet(
                    "QPushButton { background: #FFFFFF; color: #18212F; font-weight: 700; "
                    "border-radius: 5px; border: 1px solid #CBD5E1; padding: 0px; "
                    "font-size: 10px; text-align: center; }"
                    "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
                    "QPushButton:checked { background: #6C735B; color: #FFFFFF; border: 1px solid #565D48; }"
                    "QPushButton:pressed { background: #EEF2F7; border: 1px solid #64748B; padding: 0px; }"
                )
        for button_name in ("section_quick_minus", "section_quick_plus"):
            if hasattr(self, button_name):
                button = getattr(self, button_name)
                button.setEnabled(self.section_enabled)
                button.setStyleSheet(
                    "QPushButton { background: transparent; color: #18212F; font-weight: 800; "
                    "border-radius: 4px; border: 0px; padding: 0px; font-size: 10px; "
                    "min-width: 15px; max-width: 15px; min-height: 15px; max-height: 15px; }"
                    "QPushButton:hover { background: #F1F5F9; border: 1px solid #CBD5E1; }"
                    "QPushButton:disabled { background: transparent; color: #94A3B8; border: 0px; }"
                    "QPushButton:pressed { background: #E2E8F0; border: 1px solid #94A3B8; padding: 0px; }"
                )

    def _on_section_button_toggled(self, checked: bool) -> None:
        self.section_enabled = checked
        self._refresh_section_controls()
        if self.current_mesh is not None:
            if not self._apply_fast_section_plane():
                self.apply_render_settings(reset_camera=False)

    def _on_section_toggle_changed(self, checked: bool) -> None:
        self.section_enabled = checked
        self._refresh_section_controls()
        if self.current_mesh is not None:
            if not self._apply_fast_section_plane():
                self.apply_render_settings(reset_camera=False)

    def _set_section_axis(self, axis: str) -> None:
        self.section_axis = axis
        self._refresh_section_controls()
        if self.section_enabled and self.current_mesh is not None:
            if not self._apply_fast_section_plane():
                self.apply_render_settings(reset_camera=False)

    def _on_section_slider_changed(self, value: int) -> None:
        self.section_position = value
        self._refresh_section_controls()
        self._schedule_section_render()

    def _on_section_quick_value_submitted(self, value: int) -> None:
        self.section_position = int(max(-100, min(100, value)))
        self._refresh_section_controls()
        if self.section_enabled and self.current_mesh is not None:
            if not self._apply_fast_section_plane():
                self.apply_render_settings(reset_camera=False)

    def _nudge_section_position(self, delta: int) -> None:
        self.section_position = int(max(-100, min(100, int(self.section_position) + int(delta))))
        self._refresh_section_controls()
        self._schedule_section_render()

    def _schedule_section_render(self) -> None:
        if not self.section_enabled or self.current_mesh is None:
            return
        self._apply_fast_section_plane()

    def _render_section_from_timer(self) -> None:
        if self.section_enabled and self.current_mesh is not None:
            if not self._apply_fast_section_plane():
                self.apply_render_settings(reset_camera=False)

    def open_appearance_dialog(self) -> None:
        if self.appearance_dialog is None:
            return
        self.appearance_dialog.show()
        self.appearance_dialog.raise_()
        self.appearance_dialog.activateWindow()
