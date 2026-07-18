from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from constants import ACTION_BUTTON_HEIGHT, C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED, STICKY_ACTION_BUTTON_WIDTH
from localization import PAGE_TITLES, UI_LABELS
from services.texture.selection_constants import SELECTION_MODE_PAINT, SELECTION_MODE_SINGLE, SELECTION_MODE_SURFACE
from services.texture.surface_style_catalog import SURFACE_FINISH_MODE, SURFACE_STYLE_LABELS
from .button_styles import (
    ButtonFamily,
    beige_command_button_style,
    neutral_compact_button_style,
    set_button_family,
    texture_selection_button_style,
)
from .custom_widgets import _NoScrollSlider
from .datawert_stepper import DataWertDecimalStepper
from .texture_studio_constants import (
    TEXTURE_COMMAND_BUTTON_HEIGHT,
    TEXTURE_COMPACT_ROW_SPACING,
    TEXTURE_IMPORT_BUTTON_WIDTH,
    TEXTURE_LOAD_IMAGE_BUTTON_WIDTH,
    TEXTURE_QUICK_ACTION_BUTTON_HEIGHT,
    TEXTURE_QUICK_ACTION_BUTTON_WIDTH,
    TEXTURE_SELECTION_BUTTON_HEIGHT,
    TEXTURE_SELECTION_BUTTON_WIDTH,
    TEXTURE_SLIDER_HEIGHT,
    TEXTURE_SLIDER_WIDTH,
    TEXTURE_STEPPER_DECIMALS,
    TEXTURE_STEPPER_HEIGHT,
    TEXTURE_STEPPER_WIDTH,
    TEXTURE_SUBDIVIDE_BUTTON_WIDTH,
    SURFACE_FINISH_PATTERN_SIZE_DEFAULT,
    SURFACE_FINISH_PATTERN_SIZE_MAX,
    SURFACE_FINISH_PATTERN_SIZE_MIN,
    SURFACE_FINISH_PATTERN_SIZE_STEP,
    SURFACE_FINISH_RELIEF_DEPTH_DEFAULT,
    SURFACE_FINISH_RELIEF_DEPTH_MAX,
    SURFACE_FINISH_RELIEF_DEPTH_MIN,
    SURFACE_FINISH_RELIEF_DEPTH_STEP,
)


class TextureStudioPageMixin:
    """Builds the Texture Studio page."""

    def _create_texture_studio_page(self):
        mode = "Texture Studio"
        scroll, container, layout = self._make_scroll_page()

        import_btn = self._make_texture_import_button()

        title, subtitle = self._add_mode_page_header(
            layout,
            mode,
            self._subtitle_for_mode(mode),
            trailing_title_widgets=(import_btn,),
        )
        if subtitle is not None:
            subtitle.setMinimumWidth(0)

        # 2. Surface Selection Area Group
        selection_group = self._make_group("1. Surface Selection Area")
        selection_layout = selection_group.layout()

        # Choice buttons for face selection scope.
        select_mode_layout = QHBoxLayout()
        select_mode_layout.setContentsMargins(0, 0, 0, 0)
        select_mode_layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)

        single_btn = QPushButton("Single")
        single_btn.setCheckable(True)
        single_btn.setChecked(True)
        brush_btn = QPushButton("Brush")
        brush_btn.setCheckable(True)
        surface_btn = QPushButton("Surface")
        surface_btn.setCheckable(True)
        solid_btn = QPushButton("Solid")

        for btn in (single_btn, brush_btn, surface_btn, solid_btn):
            btn.setFixedSize(TEXTURE_SELECTION_BUTTON_WIDTH, TEXTURE_SELECTION_BUTTON_HEIGHT)
            btn.setProperty("_gitterburg_keep_fixed_height", True)
            set_button_family(btn, ButtonFamily.TEXTURE_SELECTION)

        def _apply_selection_btn_styles():
            font_px = self._input_button_font_px()
            single_btn.setStyleSheet(texture_selection_button_style(single_btn.isChecked(), font_px))
            brush_btn.setStyleSheet(texture_selection_button_style(brush_btn.isChecked(), font_px))
            surface_btn.setStyleSheet(texture_selection_button_style(surface_btn.isChecked(), font_px))
            solid_btn.setStyleSheet(texture_selection_button_style(False, font_px))

        def _set_selection_mode(selection_mode: str):
            single_btn.setChecked(selection_mode == SELECTION_MODE_SINGLE)
            brush_btn.setChecked(selection_mode == SELECTION_MODE_PAINT)
            surface_btn.setChecked(selection_mode == SELECTION_MODE_SURFACE)
            _apply_selection_btn_styles()
            brush_container_widget.setVisible(selection_mode == SELECTION_MODE_PAINT)
            if hasattr(self.app, "set_selection_mode"):
                self.app.set_selection_mode(selection_mode)

        single_btn.clicked.connect(lambda: _set_selection_mode(SELECTION_MODE_SINGLE))
        brush_btn.clicked.connect(lambda: _set_selection_mode(SELECTION_MODE_PAINT))
        surface_btn.clicked.connect(lambda: _set_selection_mode(SELECTION_MODE_SURFACE))
        solid_btn.clicked.connect(lambda: self.app.select_all_faces() if hasattr(self.app, "select_all_faces") else None)
        _apply_selection_btn_styles()

        select_mode_layout.addWidget(single_btn)
        select_mode_layout.addWidget(brush_btn)
        select_mode_layout.addWidget(surface_btn)
        select_mode_layout.addWidget(solid_btn)
        select_mode_layout.addStretch()
        selection_layout.addLayout(select_mode_layout)

        # Brush Radius Slider Row
        brush_container_widget = QWidget()
        brush_slider_layout = QVBoxLayout(brush_container_widget)
        brush_slider_layout.setContentsMargins(0, 4, 0, 0)
        brush_slider_layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)

        brush_header = QHBoxLayout()
        brush_lbl = QLabel("Brush Radius")
        brush_val_lbl = QLabel("10 px")
        brush_val_lbl.setStyleSheet("font-weight: 700; color: #3A3424;")
        brush_header.addWidget(brush_lbl)
        brush_header.addWidget(brush_val_lbl)
        brush_slider_layout.addLayout(brush_header)

        brush_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        brush_slider.setFixedSize(TEXTURE_SLIDER_WIDTH, TEXTURE_SLIDER_HEIGHT)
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

        # Clear selection action.
        quick_layout = QHBoxLayout()
        quick_layout.setContentsMargins(0, 4, 0, 0)
        quick_layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        clear_btn = QPushButton("Clear")
        for btn in (clear_btn,):
            btn.setFixedSize(TEXTURE_QUICK_ACTION_BUTTON_WIDTH, TEXTURE_QUICK_ACTION_BUTTON_HEIGHT)
            set_button_family(btn, ButtonFamily.NEUTRAL_ACTION)
            btn.setStyleSheet(neutral_compact_button_style())
        clear_btn.setFixedSize(TEXTURE_SELECTION_BUTTON_WIDTH, TEXTURE_SELECTION_BUTTON_HEIGHT)
        clear_btn.setProperty("_gitterburg_keep_button_size", True)
        clear_btn.clicked.connect(lambda: self.app.clear_faces() if hasattr(self.app, "clear_faces") else None)
        quick_layout.addWidget(clear_btn)
        quick_layout.addStretch()
        selection_layout.addLayout(quick_layout)

        layout.addWidget(selection_group)

        # 3. Geometric Detail Resolution Group
        resolution_group = self._make_group("2. Geometric Resolution")
        res_layout = resolution_group.layout()
        res_desc = QLabel("Subdivide selected polygons for finer displacement detail.")
        res_desc.setWordWrap(True)
        res_desc.setMinimumWidth(0)
        res_desc.setProperty("role", "subtle")
        res_layout.addWidget(res_desc)

        subd_btn = QPushButton("Subdivide")
        subd_btn.setFixedSize(TEXTURE_SUBDIVIDE_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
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

        load_image_btn = QPushButton("Load Image")
        load_image_btn.setFixedSize(TEXTURE_LOAD_IMAGE_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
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
        projection_combo.currentIndexChanged.connect(
            lambda _index: self.app.on_texture_projection_changed()
        )
        disp_layout.addWidget(projection_combo)

        scale_row = QHBoxLayout()
        scale_lbl = QLabel("Tiling Scale")
        scale_val_lbl = QLabel("3.0")
        scale_val_lbl.setStyleSheet("font-weight: 700; color: #3A3424;")
        scale_row.addWidget(scale_lbl)
        scale_row.addWidget(scale_val_lbl)
        disp_layout.addLayout(scale_row)

        scale_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        scale_slider.setFixedSize(TEXTURE_SLIDER_WIDTH, TEXTURE_SLIDER_HEIGHT)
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
        strength_slider.setFixedSize(TEXTURE_SLIDER_WIDTH, TEXTURE_SLIDER_HEIGHT)
        strength_slider.setRange(-100, 100)
        strength_slider.setValue(20)
        def _on_strength_changed(val):
            strength_val_lbl.setText(f"{val / 100.0:.2f}")
            if hasattr(self.app, "on_strength_slider_changed"):
                self.app.on_strength_slider_changed(val)
        strength_slider.valueChanged.connect(_on_strength_changed)
        disp_layout.addWidget(strength_slider)

        live_toggle = QCheckBox("Live Preview")
        live_toggle.toggled.connect(self.app.set_texture_live_preview)
        disp_layout.addWidget(live_toggle)

        layout.addWidget(disp_group)

        self.app.inputs[f"{mode}_mode_single"] = single_btn
        self.app.inputs[f"{mode}_mode_brush"] = brush_btn
        self.app.inputs[f"{mode}_mode_surface"] = surface_btn
        self.app.inputs[f"{mode}_mode_solid"] = solid_btn
        self.app.inputs[f"{mode}_brush_radius"] = brush_slider
        self.app.inputs[f"{mode}_import_btn"] = import_btn
        self.app.inputs[f"{mode}_clear_btn"] = clear_btn
        self.app.inputs[f"{mode}_subdivide_btn"] = subd_btn
        self.app.inputs[f"{mode}_pattern"] = pattern_combo
        self.app.inputs[f"{mode}_load_image"] = load_image_btn
        self.app.inputs[f"{mode}_projection"] = projection_combo
        self.app.inputs[f"{mode}_tiling_scale"] = scale_slider
        self.app.inputs[f"{mode}_displacement_depth"] = strength_slider
        self.app.inputs[f"{mode}_live_preview"] = live_toggle

        self.app.input_meta[f"{mode}_mode_single"] = {"label": None, "unit": None, "base_text": "Single", "row": None}
        self.app.input_meta[f"{mode}_mode_brush"] = {"label": None, "unit": None, "base_text": "Brush", "row": None}
        self.app.input_meta[f"{mode}_mode_surface"] = {"label": None, "unit": None, "base_text": "Surface", "row": None}
        self.app.input_meta[f"{mode}_mode_solid"] = {"label": None, "unit": None, "base_text": "Solid", "row": None}
        self.app.input_meta[f"{mode}_brush_radius"] = {"label": brush_lbl, "unit": None, "base_text": "Brush Radius", "row": None}
        self.app.input_meta[f"{mode}_import_btn"] = {"label": None, "unit": None, "base_text": "Import", "row": None}
        self.app.input_meta[f"{mode}_undo_btn"] = {"label": None, "unit": None, "base_text": "Undo", "row": None}
        self.app.input_meta[f"{mode}_redo_btn"] = {"label": None, "unit": None, "base_text": "Redo", "row": None}
        self.app.input_meta[f"{mode}_subdivide_btn"] = {"label": None, "unit": None, "base_text": "Subdivide", "row": None}
        self.app.input_meta[f"{mode}_pattern"] = {"label": None, "unit": None, "base_text": "Displacement Pattern", "row": None}
        self.app.input_meta[f"{mode}_load_image"] = {"label": None, "unit": None, "base_text": "Load Image", "row": None}
        self.app.input_meta[f"{mode}_projection"] = {"label": None, "unit": None, "base_text": "Projection", "row": None}
        self.app.input_meta[f"{mode}_tiling_scale"] = {"label": scale_lbl, "unit": None, "base_text": "Tiling Scale", "row": None}
        self.app.input_meta[f"{mode}_displacement_depth"] = {"label": strength_lbl, "unit": None, "base_text": "Displacement Depth", "row": None}

        actions_group = self._make_group(PAGE_TITLES["EN"]["actions"])
        actions_grid = QGridLayout()
        actions_grid.setHorizontalSpacing(6)
        actions_grid.setVerticalSpacing(6)
        actions_group.layout().addLayout(actions_grid)

        apply_btn = self._make_action_button("Apply", C_BTN_GREEN)
        save_btn = self._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
        clear_sel_btn = self._make_action_button("Clear", C_BTN_RED)
        undo_btn = self._make_action_button("Undo", C_BTN_BEIGE)
        redo_btn = self._make_action_button("Redo", C_BTN_BEIGE)

        for btn in (apply_btn, save_btn, clear_sel_btn, undo_btn, redo_btn):
            btn.setFixedSize(STICKY_ACTION_BUTTON_WIDTH, ACTION_BUTTON_HEIGHT)

        apply_btn.clicked.connect(lambda: self.app.apply_displacement() if hasattr(self.app, "apply_displacement") else None)
        save_btn.clicked.connect(self.app.save_current_stl)
        clear_sel_btn.clicked.connect(lambda: self.app.clear_faces() if hasattr(self.app, "clear_faces") else None)
        undo_btn.clicked.connect(lambda: self.app.undo_texture_geometry() if hasattr(self.app, "undo_texture_geometry") else None)
        redo_btn.clicked.connect(lambda: self.app.redo_texture_geometry() if hasattr(self.app, "redo_texture_geometry") else None)

        actions_grid.addWidget(apply_btn, 0, 0)
        actions_grid.addWidget(save_btn, 0, 1)
        actions_grid.addWidget(clear_sel_btn, 0, 2)
        actions_grid.addWidget(undo_btn, 1, 0)
        actions_grid.addWidget(redo_btn, 1, 1)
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
        self.app.inputs[f"{mode}_undo_btn"] = undo_btn
        self.app.inputs[f"{mode}_redo_btn"] = redo_btn
        self.app._update_texture_history_controls()

        layout.addStretch()
        return scroll

    def _create_surface_finish_page(self):
        """Build the preset surface-relief page."""
        scroll, _container, layout = self._make_scroll_page()
        import_btn = self._make_texture_import_button()
        title, subtitle = self._add_mode_page_header(
            layout,
            SURFACE_FINISH_MODE,
            self._subtitle_for_mode(SURFACE_FINISH_MODE),
            trailing_title_widgets=(import_btn,),
        )
        selection_group = self._make_group("Selection")
        self._add_surface_finish_selection_controls(selection_group.layout())
        layout.addWidget(selection_group)
        style_group = self._make_group("Surface Relief")
        style_layout = style_group.layout()
        style_layout.addWidget(QLabel("Finish"))
        style_combo = self._make_combo(list(SURFACE_STYLE_LABELS))
        style_layout.addWidget(style_combo)
        size_label = QLabel("Pattern Size")
        style_layout.addWidget(size_label)
        size_input = self._surface_finish_stepper(
            SURFACE_FINISH_PATTERN_SIZE_MIN,
            SURFACE_FINISH_PATTERN_SIZE_MAX,
            SURFACE_FINISH_PATTERN_SIZE_DEFAULT,
            SURFACE_FINISH_PATTERN_SIZE_STEP,
        )
        style_layout.addWidget(size_input)
        depth_label = QLabel("Relief Depth")
        style_layout.addWidget(depth_label)
        depth_input = self._surface_finish_stepper(
            SURFACE_FINISH_RELIEF_DEPTH_MIN,
            SURFACE_FINISH_RELIEF_DEPTH_MAX,
            SURFACE_FINISH_RELIEF_DEPTH_DEFAULT,
            SURFACE_FINISH_RELIEF_DEPTH_STEP,
        )
        style_layout.addWidget(depth_input)
        note = QLabel("Select target faces here, then apply the selected relief.")
        note.setWordWrap(True)
        note.setProperty("role", "subtle")
        style_layout.addWidget(note)
        layout.addWidget(style_group)
        actions_group = self._make_group(PAGE_TITLES["EN"]["actions"])
        apply_btn = self._make_action_button("Apply Finish", C_BTN_GREEN)
        apply_btn.setFixedSize(STICKY_ACTION_BUTTON_WIDTH, ACTION_BUTTON_HEIGHT)
        apply_btn.clicked.connect(lambda: self.app.apply_displacement() if hasattr(self.app, "apply_displacement") else None)
        actions_group.layout().addWidget(apply_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(actions_group)
        self.app.inputs[f"{SURFACE_FINISH_MODE}_style"] = style_combo
        self.app.inputs[f"{SURFACE_FINISH_MODE}_pattern_size"] = size_input
        self.app.inputs[f"{SURFACE_FINISH_MODE}_relief_depth"] = depth_input
        self.app.page_meta[SURFACE_FINISH_MODE] = {"title": title, "subtitle": subtitle, "section_titles": {"selection": selection_group, "displacement": style_group, "actions": actions_group}, "groups": [selection_group, style_group, actions_group]}
        layout.addStretch()
        return scroll

    def _surface_finish_stepper(self, minimum: float, maximum: float, value: float, step: float) -> DataWertDecimalStepper:
        """Create a fixed-size decimal input for a surface-relief parameter."""
        input_field = DataWertDecimalStepper(minimum, maximum, value, step, TEXTURE_STEPPER_DECIMALS)
        input_field.setFixedSize(TEXTURE_STEPPER_WIDTH, TEXTURE_STEPPER_HEIGHT)
        return input_field

    def _make_texture_import_button(self) -> QPushButton:
        """Create the shared STL import action for each Texture sub-page."""
        button = QPushButton("Import")
        button.setFixedSize(TEXTURE_IMPORT_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
        button.setProperty("_gitterburg_keep_button_size", True)
        set_button_family(button, ButtonFamily.DANGER_ACTION)
        button.setStyleSheet(self._header_button_style(C_BTN_RED, font_size=9, font_weight=700))
        button.clicked.connect(self.app.import_texture_stl)
        return button

    def _add_surface_finish_selection_controls(self, layout):
        """Add face-selection controls to the Surface Finish sub-tab."""
        controls = self._surface_finish_selection_buttons()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        for button in controls.values():
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        self._connect_surface_finish_selection(controls)

    def _surface_finish_selection_buttons(self) -> dict[str, QPushButton]:
        """Create consistently styled selection buttons."""
        buttons = {name: QPushButton(label) for name, label in {"single": "Face", "brush": "Brush", "surface": "Surface", "solid": "Object"}.items()}
        for button in buttons.values():
            button.setCheckable(True)
            button.setFixedSize(TEXTURE_SELECTION_BUTTON_WIDTH, TEXTURE_SELECTION_BUTTON_HEIGHT)
            set_button_family(button, ButtonFamily.TEXTURE_SELECTION)
        buttons["single"].setChecked(True)
        return buttons

    def _connect_surface_finish_selection(self, buttons: dict[str, QPushButton]) -> None:
        """Wire the selected finish-tab scope to the shared controller."""
        modes = {"single": SELECTION_MODE_SINGLE, "brush": SELECTION_MODE_PAINT, "surface": SELECTION_MODE_SURFACE}
        for name, selection_mode in modes.items():
            buttons[name].clicked.connect(lambda _checked, mode=selection_mode: self._set_surface_finish_selection(buttons, mode))
        buttons["solid"].clicked.connect(lambda: self._select_surface_finish_object(buttons))

    def _set_surface_finish_selection(self, buttons: dict[str, QPushButton], selection_mode: str) -> None:
        """Activate a face scope and forward it to the shared selection controller."""
        active = {SELECTION_MODE_SINGLE: "single", SELECTION_MODE_PAINT: "brush", SELECTION_MODE_SURFACE: "surface"}[selection_mode]
        self._style_surface_finish_selection(buttons, active)
        if hasattr(self.app, "set_selection_mode"):
            self.app.set_selection_mode(selection_mode)

    def _select_surface_finish_object(self, buttons: dict[str, QPushButton]) -> None:
        """Select every face in the active object."""
        self._style_surface_finish_selection(buttons, "solid")
        if hasattr(self.app, "select_all_faces"):
            self.app.select_all_faces()

    def _style_surface_finish_selection(self, buttons: dict[str, QPushButton], active: str) -> None:
        """Keep finish-tab selection buttons visually exclusive."""
        font_px = self._input_button_font_px()
        for name, button in buttons.items():
            button.setChecked(name == active)
            button.setStyleSheet(texture_selection_button_style(name == active, font_px))
