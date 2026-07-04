from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from constants import ACTION_BUTTON_HEIGHT, C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from localization import PAGE_TITLES, UI_LABELS
from services.texture.selection_constants import SELECTION_MODE_PAINT, SELECTION_MODE_SINGLE
from .button_styles import (
    ButtonFamily,
    beige_command_button_style,
    neutral_compact_button_style,
    set_button_family,
    texture_selection_button_style,
)
from .custom_widgets import _NoScrollSlider


class TextureStudioPageMixin:
    """Builds the Texture Studio page."""

    def _create_texture_studio_page(self):
        mode = "Texture Studio"
        scroll, container, layout = self._make_scroll_page()

        # 1. Title & Subtitle
        title = QLabel(self.app.mode_titles[mode])
        title.setProperty("role", "heading")
        subtitle = QLabel(self._subtitle_for_mode(mode))
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.addWidget(title)
        title_row.addStretch()
        layout.addLayout(title_row)
        layout.addWidget(subtitle)

        # 2. Surface Selection Area Group
        selection_group = self._make_group("1. Surface Selection Area")
        selection_layout = selection_group.layout()

        # Choice buttons for single selection vs paint brush
        select_mode_layout = QHBoxLayout()
        select_mode_layout.setContentsMargins(0, 0, 0, 0)
        select_mode_layout.setSpacing(6)

        single_btn = QPushButton("Single Selection")
        single_btn.setCheckable(True)
        single_btn.setChecked(True)
        paint_btn = QPushButton("Paint Brush")
        paint_btn.setCheckable(True)

        for btn in (single_btn, paint_btn):
            btn.setFixedHeight(24)
            btn.setMaximumWidth(110)
            btn.setProperty("_gitterburg_keep_fixed_height", True)
            set_button_family(btn, ButtonFamily.TEXTURE_SELECTION)

        def _apply_selection_btn_styles():
            font_px = self._input_button_font_px()
            single_btn.setStyleSheet(texture_selection_button_style(single_btn.isChecked(), font_px))
            paint_btn.setStyleSheet(texture_selection_button_style(paint_btn.isChecked(), font_px))

        def _set_selection_mode(paint: bool):
            single_btn.setChecked(not paint)
            paint_btn.setChecked(paint)
            _apply_selection_btn_styles()
            brush_container_widget.setVisible(paint)
            if hasattr(self.app, "set_selection_mode"):
                self.app.set_selection_mode(SELECTION_MODE_PAINT if paint else SELECTION_MODE_SINGLE)

        single_btn.clicked.connect(lambda: _set_selection_mode(False))
        paint_btn.clicked.connect(lambda: _set_selection_mode(True))
        _apply_selection_btn_styles()

        select_mode_layout.addWidget(single_btn)
        select_mode_layout.addWidget(paint_btn)
        select_mode_layout.addStretch()
        selection_layout.addLayout(select_mode_layout)

        # Brush Radius Slider Row
        brush_container_widget = QWidget()
        brush_slider_layout = QVBoxLayout(brush_container_widget)
        brush_slider_layout.setContentsMargins(0, 4, 0, 0)
        brush_slider_layout.setSpacing(2)

        brush_header = QHBoxLayout()
        brush_lbl = QLabel("Brush Radius")
        brush_val_lbl = QLabel("10 px")
        brush_val_lbl.setStyleSheet("font-weight: 700; color: #3A3424;")
        brush_header.addWidget(brush_lbl)
        brush_header.addWidget(brush_val_lbl)
        brush_slider_layout.addLayout(brush_header)

        brush_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        brush_slider.setRange(1, 50)
        brush_slider.setValue(10)

        def _on_brush_radius_changed(val):
            brush_val_lbl.setText(f"{val} px")
            if hasattr(self.app, "on_brush_radius_changed"):
                self.app.on_brush_radius_changed(val)

        brush_slider.valueChanged.connect(_on_brush_radius_changed)
        brush_slider_layout.addWidget(brush_slider)
        selection_layout.addWidget(brush_container_widget)
        brush_container_widget.setVisible(False)

        # Quick selection buttons
        quick_layout = QHBoxLayout()
        quick_layout.setContentsMargins(0, 4, 0, 0)
        quick_layout.setSpacing(6)
        select_all_btn = QPushButton("Select All")
        clear_btn = QPushButton("Clear Selection")
        for btn in (select_all_btn, clear_btn):
            btn.setFixedHeight(22)
            btn.setMaximumWidth(110)
            set_button_family(btn, ButtonFamily.NEUTRAL_ACTION)
            btn.setStyleSheet(neutral_compact_button_style())
        select_all_btn.clicked.connect(lambda: self.app.select_all_faces() if hasattr(self.app, "select_all_faces") else None)
        clear_btn.clicked.connect(lambda: self.app.clear_faces() if hasattr(self.app, "clear_faces") else None)
        quick_layout.addWidget(select_all_btn)
        quick_layout.addWidget(clear_btn)
        quick_layout.addStretch()
        selection_layout.addLayout(quick_layout)

        layout.addWidget(selection_group)

        # 3. Geometric Detail Resolution Group
        resolution_group = self._make_group("2. Geometric Resolution")
        res_layout = resolution_group.layout()
        res_desc = QLabel("Subdivision divides selected polygons into 4 smaller cells to achieve ultra-fine displacement details.")
        res_desc.setWordWrap(True)
        res_desc.setProperty("role", "subtle")
        res_layout.addWidget(res_desc)

        subd_btn = QPushButton("Subdivide Selected (Subd)")
        subd_btn.setFixedHeight(24)
        subd_btn.setMaximumWidth(180)
        subd_btn.setStyleSheet(self._header_button_style(C_BTN_BLUE, font_size=11, font_weight=700))
        subd_btn.clicked.connect(lambda: self.app.apply_subdivision() if hasattr(self.app, "apply_subdivision") else None)
        res_layout.addWidget(subd_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(resolution_group)

        # 4. Displacement Parameters Group
        disp_group = self._make_group("3. Displacement Parameters")
        disp_layout = disp_group.layout()

        disp_layout.addWidget(QLabel("Displacement Pattern"))
        patterns = ["Perlin Noise", "Striped Wave", "Brick Pattern", "Custom Image..."]
        pattern_combo = self._make_combo(patterns)
        disp_layout.addWidget(pattern_combo)

        load_image_btn = QPushButton("Load Custom Image...")
        load_image_btn.setFixedHeight(24)
        set_button_family(load_image_btn, ButtonFamily.NEUTRAL_ACTION)
        load_image_btn.setStyleSheet(beige_command_button_style())
        load_image_btn.setVisible(False)
        load_image_btn.clicked.connect(lambda: self.app.load_image_file() if hasattr(self.app, "load_image_file") else None)
        disp_layout.addWidget(load_image_btn)

        def _on_pattern_changed(index):
            load_image_btn.setVisible(index == 3)
            if hasattr(self.app, "on_texture_changed"):
                self.app.on_texture_changed(index)

        pattern_combo.currentIndexChanged.connect(_on_pattern_changed)

        disp_layout.addWidget(QLabel("Projection"))
        projections = ["Triplanar (Recommended)", "3D Volume Coordinate", "Z-Axis Projection", "Y-Axis Projection", "X-Axis Projection"]
        projection_combo = self._make_combo(projections)
        disp_layout.addWidget(projection_combo)

        scale_row = QHBoxLayout()
        scale_lbl = QLabel("Tiling Scale")
        scale_val_lbl = QLabel("3.0")
        scale_val_lbl.setStyleSheet("font-weight: 700; color: #3A3424;")
        scale_row.addWidget(scale_lbl)
        scale_row.addWidget(scale_val_lbl)
        disp_layout.addLayout(scale_row)

        scale_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        scale_slider.setRange(5, 200)
        scale_slider.setValue(30)
        def _on_scale_changed(val):
            scale_val_lbl.setText(f"{val / 10.0:.1f}")
            if hasattr(self.app, "on_scale_slider_changed"):
                self.app.on_scale_slider_changed(val)
        scale_slider.valueChanged.connect(_on_scale_changed)
        disp_layout.addWidget(scale_slider)

        strength_row = QHBoxLayout()
        strength_lbl = QLabel("Displacement Depth")
        strength_val_lbl = QLabel("0.20")
        strength_val_lbl.setStyleSheet("font-weight: 700; color: #3A3424;")
        strength_row.addWidget(strength_lbl)
        strength_row.addWidget(strength_val_lbl)
        disp_layout.addLayout(strength_row)

        strength_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        strength_slider.setRange(-100, 100)
        strength_slider.setValue(20)
        def _on_strength_changed(val):
            strength_val_lbl.setText(f"{val / 100.0:.2f}")
            if hasattr(self.app, "on_strength_slider_changed"):
                self.app.on_strength_slider_changed(val)
        strength_slider.valueChanged.connect(_on_strength_changed)
        disp_layout.addWidget(strength_slider)

        layout.addWidget(disp_group)

        self.app.inputs[f"{mode}_mode_single"] = single_btn
        self.app.inputs[f"{mode}_mode_paint"] = paint_btn
        self.app.inputs[f"{mode}_brush_radius"] = brush_slider
        self.app.inputs[f"{mode}_select_all_btn"] = select_all_btn
        self.app.inputs[f"{mode}_clear_btn"] = clear_btn
        self.app.inputs[f"{mode}_subdivide_btn"] = subd_btn
        self.app.inputs[f"{mode}_pattern"] = pattern_combo
        self.app.inputs[f"{mode}_load_image"] = load_image_btn
        self.app.inputs[f"{mode}_projection"] = projection_combo
        self.app.inputs[f"{mode}_tiling_scale"] = scale_slider
        self.app.inputs[f"{mode}_displacement_depth"] = strength_slider

        self.app.input_meta[f"{mode}_mode_single"] = {"label": None, "unit": None, "base_text": "Single Selection", "row": None}
        self.app.input_meta[f"{mode}_mode_paint"] = {"label": None, "unit": None, "base_text": "Paint Brush", "row": None}
        self.app.input_meta[f"{mode}_brush_radius"] = {"label": brush_lbl, "unit": None, "base_text": "Brush Radius", "row": None}
        self.app.input_meta[f"{mode}_subdivide_btn"] = {"label": None, "unit": None, "base_text": "Subdivide Selected (Subd)", "row": None}
        self.app.input_meta[f"{mode}_pattern"] = {"label": None, "unit": None, "base_text": "Displacement Pattern", "row": None}
        self.app.input_meta[f"{mode}_load_image"] = {"label": None, "unit": None, "base_text": "Load Custom Image...", "row": None}
        self.app.input_meta[f"{mode}_projection"] = {"label": None, "unit": None, "base_text": "Projection", "row": None}
        self.app.input_meta[f"{mode}_tiling_scale"] = {"label": scale_lbl, "unit": None, "base_text": "Tiling Scale", "row": None}
        self.app.input_meta[f"{mode}_displacement_depth"] = {"label": strength_lbl, "unit": None, "base_text": "Displacement Depth", "row": None}

        actions_group = self._make_group(PAGE_TITLES["EN"]["actions"])
        actions_grid = QGridLayout()
        actions_grid.setHorizontalSpacing(6)
        actions_grid.setVerticalSpacing(6)
        actions_group.layout().addLayout(actions_grid)

        apply_btn = self._make_action_button("Apply Displacement", C_BTN_GREEN)
        preview_btn = self._make_action_button("Refine", C_BTN_BLUE)
        save_btn = self._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
        clear_sel_btn = self._make_action_button("Clear Selection", C_BTN_RED)

        for btn in (apply_btn, preview_btn, save_btn, clear_sel_btn):
            btn.setFixedSize(74, ACTION_BUTTON_HEIGHT - 4)

        apply_btn.clicked.connect(lambda: self.app.apply_displacement() if hasattr(self.app, "apply_displacement") else None)
        preview_btn.clicked.connect(lambda: self.app.apply_subdivision() if hasattr(self.app, "apply_subdivision") else None)
        save_btn.clicked.connect(self.app.save_current_stl)
        clear_sel_btn.clicked.connect(lambda: self.app.clear_faces() if hasattr(self.app, "clear_faces") else None)

        actions_grid.addWidget(apply_btn, 0, 0)
        actions_grid.addWidget(preview_btn, 0, 1)
        actions_grid.addWidget(save_btn, 0, 2)
        actions_grid.addWidget(clear_sel_btn, 0, 3)
        layout.addWidget(actions_group)

        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": {
                "selection": selection_group,
                "resolution": resolution_group,
                "displacement": disp_group,
                "actions": actions_group,
            },
            "groups": [selection_group, resolution_group, disp_group, actions_group],
        }

        layout.addStretch()
        return scroll
