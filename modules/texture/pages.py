from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QStackedLayout, QVBoxLayout, QWidget

from constants import ACTION_BUTTON_HEIGHT, C_BTN_BEIGE, C_BTN_BLUE, C_BTN_RED, COLLAPSIBLE_GROUP_INDICATOR_STYLE, STICKY_ACTION_BUTTON_WIDTH
from resources import image_asset_path
from services.texture.selection_constants import (
    DEFAULT_SURFACE_ANGLE_DEGREES,
    SELECTION_MODE_OBJECT,
    SELECTION_MODE_PAINT,
    SELECTION_MODE_SURFACE,
    SURFACE_ANGLE_MAX_DEGREES,
    SURFACE_ANGLE_MIN_DEGREES,
)
from services.texture.equation_displacement_constants import (
    TEXTURE_EQUATION_DEFAULT,
    TEXTURE_EQUATION_DEFAULT_AMPLITUDE_MM,
    TEXTURE_EQUATION_DEFAULT_WAVELENGTH_MM,
    TEXTURE_EQUATION_DIRECTIONS,
    TEXTURE_EQUATION_MAX_VALUE,
    TEXTURE_EQUATION_MIN_VALUE,
    TEXTURE_EQUATION_STEP,
)
from services.texture.surface_style_catalog import (
    PATTERN_MODE,
    TEXTURE_OPERATION_EQUATION,
    TEXTURE_OPERATION_LABELS,
    TEXTURE_OPERATION_RELIEF,
    TEXTURE_OPERATION_ROUGHNESS,
    TEXTURE_OPERATIONS,
    TEXTURE_PATTERN_PREFIX,
    TEXTURE_RELIEF_OPTIONS,
    TEXTURE_RELIEF_TYPES,
    TEXTURE_ROUGHNESS_OPTIONS,
    TEXTURE_ROUGHNESS_TYPES,
)
from ui_components.button_styles import (
    ButtonFamily,
    beige_command_button_style,
    set_button_family,
    texture_history_button_style,
    texture_selection_button_style,
    surface_selection_style,
    material_color_button_style,
)
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.compact_decimal_stepper import CompactDecimalStepper
from ui_components.collapsible_group_box import StaticSectionGroupBox
from ui_components.texture_effect_gallery import TextureEffectGallery
from ui_components.texture_operation_tree_widget import TextureOperationTreeWidget
from ui_components.language_update_helpers import apply_texture_workflow_titles
from ui_components.texture_studio_constants import (
    TEXTURE_COMMAND_BUTTON_HEIGHT,
    TEXTURE_COMPACT_ROW_SPACING,
    TEXTURE_IMPORT_BUTTON_WIDTH,
    TEXTURE_HEADER_RIGHT_INSET,
    TEXTURE_HISTORY_BUTTON_HEIGHT,
    TEXTURE_HISTORY_BUTTON_WIDTH,
    TEXTURE_LOAD_IMAGE_BUTTON_WIDTH,
    TEXTURE_LIVE_INPUT_KEY,
    TEXTURE_LIVE_TOGGLE_TEXT,
    TEXTURE_LIVE_TOGGLE_TOOLTIP,
    TEXTURE_MAPPING_SLIDER_SCALE,
    TEXTURE_STL_EXPORT_BUTTON_TEXT,
    TEXTURE_STL_EXPORT_BUTTON_TOOLTIP,
    TEXTURE_SELECTION_BUTTON_HEIGHT,
    TEXTURE_BUTTON_FONT_PX,
    TEXTURE_SELECTION_LABEL_WIDTH,
    TEXTURE_SELECTION_VALUE_WIDTH,
    TEXTURE_SLIDER_HEIGHT,
    TEXTURE_SLIDER_WIDTH,
    TEXTURE_STEPPER_DECIMALS,
    TEXTURE_STEPPER_HEIGHT,
    TEXTURE_STEPPER_WIDTH,
    TEXTURE_MAP_SMOOTHING_MAX,
    TEXTURE_MASK_SMOOTHING_MAX,
    TEXTURE_MASK_SMOOTHING_MIN,
    TEXTURE_OFFSET_MAX,
    TEXTURE_OFFSET_MIN,
    TEXTURE_ROTATION_MAX,
    TEXTURE_ROTATION_MIN,
    TEXTURE_SCALE_DEFAULT,
    TEXTURE_SCALE_MAX,
    TEXTURE_SCALE_MIN,
    TEXTURE_TRANSITION_SMOOTHING_DEFAULT,
    ADVANCED_BRICK_HEIGHT_DEFAULT,
    ADVANCED_BRICK_JOINT_DEFAULT,
    ADVANCED_BRICK_RELIEF_DEPTH_DEFAULT,
    ADVANCED_BRICK_RELIEF_DEPTH_STEP,
    ADVANCED_BRICK_SIZE_MAX,
    ADVANCED_BRICK_SIZE_MIN,
    ADVANCED_BRICK_WIDTH_DEFAULT,
    ADVANCED_BRICK_COLOR_BUTTON_HEIGHT,
    ADVANCED_BRICK_COLOR_BUTTON_WIDTH,
    ADVANCED_BRICK_ROTATE_BUTTON_HEIGHT,
    ADVANCED_BRICK_ROTATE_LEFT_DIRECTION,
    ADVANCED_BRICK_ROTATE_MINUS_BUTTON_TEXT,
    ADVANCED_BRICK_ROTATE_PLUS_BUTTON_TEXT,
    ADVANCED_BRICK_ROTATE_RIGHT_DIRECTION,
    ADVANCED_BRICK_ROTATE_BUTTON_WIDTH,
    TEXTURE_SUBDIVIDE_BUTTON_WIDTH,
    TEXTURE_REMESH_BUTTON_WIDTH,
)


class TextureStudioPageMixin:
    def _on_surface_angle_changed(self, value_label: QLabel, value: int) -> None:
        """Show and propagate the active sharp-edge threshold."""
        value_label.setText(f"{value}°")
        if hasattr(self.app, "on_surface_angle_changed"):
            self.app.on_surface_angle_changed(value)

    """Builds the Texture Studio page."""

    def _create_texture_studio_page(self):
        from ui_components.gui_slices import drain_slices

        return drain_slices(self._create_texture_studio_page_steps())

    def _create_texture_studio_page_steps(self):
        mode = "Texture Studio"
        yield
        scroll, container, layout = self._make_scroll_page()
        yield

        import_btn = self._make_texture_import_button()
        yield
        live_toggle = self._make_texture_live_toggle()
        yield

        title, subtitle = self._add_mode_page_header(
            layout,
            mode,
            self._subtitle_for_mode(mode),
            post_title_widgets=(live_toggle,),
            trailing_title_widgets=(self._texture_header_import_container(import_btn),),
        )
        yield
        if subtitle is not None:
            subtitle.setMinimumWidth(0)
        yield

        selection_group, _ = self._make_texture_selection_section()
        yield
        selection_layout = selection_group.layout()
        yield

        def _set_detail_visibility(selection_mode: str) -> None:
            detail_index = {
                SELECTION_MODE_PAINT: 0,
                SELECTION_MODE_SURFACE: 1,
                SELECTION_MODE_OBJECT: 2,
            }.get(selection_mode)
            if detail_index is not None:
                detail_stack.setCurrentIndex(detail_index)

        selection_controls = self._add_texture_selection_controls(
            selection_layout,
            on_mode_changed=_set_detail_visibility,
        )
        yield
        brush_btn = selection_controls["brush"]
        yield
        surface_btn = selection_controls["surface"]
        yield
        object_btn = selection_controls["object"]
        yield
        clear_btn = selection_controls["clear"]
        yield

        # Brush Radius Slider Row
        brush_container_widget = QWidget()
        yield
        brush_slider_layout = QVBoxLayout(brush_container_widget)
        yield
        brush_slider_layout.setContentsMargins(0, 4, 0, 0)
        yield
        brush_slider_layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        yield

        brush_header = QHBoxLayout()
        yield
        brush_lbl = QLabel("Brush Radius")
        yield
        brush_lbl.setMinimumWidth(TEXTURE_SELECTION_LABEL_WIDTH)
        yield
        brush_val_lbl = QLabel("10 px")
        yield
        brush_val_lbl.setFixedWidth(TEXTURE_SELECTION_VALUE_WIDTH)
        yield
        brush_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        yield
        brush_val_lbl.setStyleSheet("font-weight: 700; color: #3A3424;")
        yield
        brush_header.addWidget(brush_lbl)
        yield
        brush_header.addWidget(brush_val_lbl)
        yield
        brush_slider_layout.addLayout(brush_header)
        yield

        brush_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        yield
        brush_slider.setFixedHeight(TEXTURE_SLIDER_HEIGHT)
        yield
        brush_slider.setRange(1, 50)
        yield
        brush_slider.setValue(10)
        yield

        def _on_brush_radius_changed(val):
            brush_val_lbl.setText(f"{val} px")
            if hasattr(self.app, "on_brush_radius_changed"):
                self.app.on_brush_radius_changed(val)

        brush_slider.valueChanged.connect(_on_brush_radius_changed)
        yield
        brush_header.insertWidget(1, brush_slider, 1)
        yield

        surface_container_widget = QWidget()
        yield
        surface_layout = QVBoxLayout(surface_container_widget)
        yield
        surface_layout.setContentsMargins(0, 4, 0, 0)
        yield
        surface_layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        yield
        surface_header = QHBoxLayout()
        yield
        surface_label = QLabel("Edge Angle")
        yield
        surface_label.setMinimumWidth(TEXTURE_SELECTION_LABEL_WIDTH)
        yield
        surface_value_label = QLabel(f"{DEFAULT_SURFACE_ANGLE_DEGREES}°")
        yield
        surface_value_label.setFixedWidth(TEXTURE_SELECTION_VALUE_WIDTH)
        yield
        surface_value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        yield
        surface_header.addWidget(surface_label)
        yield
        surface_header.addWidget(surface_value_label)
        yield
        surface_layout.addLayout(surface_header)
        yield
        surface_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        yield
        surface_slider.setFixedHeight(TEXTURE_SLIDER_HEIGHT)
        yield
        surface_slider.setRange(SURFACE_ANGLE_MIN_DEGREES, SURFACE_ANGLE_MAX_DEGREES)
        yield
        surface_slider.setValue(DEFAULT_SURFACE_ANGLE_DEGREES)
        yield
        surface_slider.valueChanged.connect(lambda value: self._on_surface_angle_changed(surface_value_label, value))
        yield
        surface_header.insertWidget(1, surface_slider, 1)
        yield
        detail_stack = QStackedLayout()
        yield
        detail_stack.addWidget(brush_container_widget)
        yield
        detail_stack.addWidget(surface_container_widget)
        yield
        detail_stack.addWidget(QWidget())
        yield
        selection_layout.addLayout(detail_stack)
        yield

        layout.addWidget(selection_group)
        yield

        resolution_group, subd_btn, mesh_size = self._make_texture_resolution_group(mode, "Surface Quality")
        yield
        layout.addWidget(resolution_group)
        yield

        operation_group, operation_buttons = self._make_texture_operation_group()
        yield
        self.app.inputs.update({f"{mode}_operation_{name}": button for name, button in operation_buttons.items()})
        yield
        layout.addWidget(operation_group)
        yield

        operation_tree_group = self._make_group("Element Tree")
        yield
        operation_tree = TextureOperationTreeWidget(
            self.app.edit_texture_operation_node,
            self.app.delete_texture_operation_nodes,
            self.app.undo_texture_operation_node,
        )
        yield
        operation_tree_group.layout().addWidget(operation_tree)
        yield

        # 4. Displacement Parameters Group
        disp_group = self._make_group("Surface Effect")
        yield
        disp_layout = disp_group.layout()
        yield

        effect_gallery = TextureEffectGallery(TEXTURE_RELIEF_OPTIONS, TEXTURE_RELIEF_TYPES)
        yield
        disp_layout.addWidget(effect_gallery)
        yield
        effect_name = QLabel(effect_gallery.currentText())
        yield
        effect_name.setProperty("role", "subtle")
        yield
        disp_layout.addWidget(effect_name)
        yield
        self.app.texture_effect_name = effect_name
        yield

        load_image_btn = QPushButton("Load Image")
        yield
        load_image_btn.setFixedSize(TEXTURE_LOAD_IMAGE_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
        yield
        set_button_family(load_image_btn, ButtonFamily.NEUTRAL_ACTION)
        yield
        load_image_btn.setStyleSheet(beige_command_button_style())
        yield
        load_image_btn.setVisible(False)
        yield
        load_image_btn.clicked.connect(lambda: self.app.load_image_file() if hasattr(self.app, "load_image_file") else None)
        yield
        disp_layout.addWidget(load_image_btn)
        yield

        def _on_pattern_changed(index):
            effect_name.setText(effect_gallery.itemText(index))
            load_image_btn.setVisible(effect_gallery.itemText(index) == "Custom Image...")
            from services.texture.geometric_height import GEOMETRIC_TYPES
            gap_control.setEnabled(effect_gallery.selected_type() in GEOMETRIC_TYPES)

        effect_gallery.currentIndexChanged.connect(_on_pattern_changed)
        yield

        from services.texture.surface_style_catalog import TEXTURE_PROJECTION_LABELS
        yield

        projection_combo = self._make_combo(list(TEXTURE_PROJECTION_LABELS))
        yield
        self._add_advanced_brick_row(disp_layout, "Projection", projection_combo)
        yield

        scale_control = CompactDecimalStepper(0.1, 100.0, 3.0, 0.1, TEXTURE_STEPPER_DECIMALS)
        yield
        depth_control = self._equation_stepper(TEXTURE_EQUATION_DEFAULT_AMPLITUDE_MM)
        yield
        direction_combo = self._make_combo(list(TEXTURE_EQUATION_DIRECTIONS))
        yield
        scale_control.setSuffix(" mm")
        yield
        scale_control.setFixedSize(TEXTURE_STEPPER_WIDTH, TEXTURE_STEPPER_HEIGHT)
        yield
        self._add_advanced_brick_row(disp_layout, "Feature Size", scale_control)
        yield
        gap_control = self._mapping_stepper(0.0, 100.0, 1.0, 0.1, " mm")
        yield
        gap_control.setToolTip("Gap between Circle, Square, Hexagon and Triangle footprints")
        yield
        gap_control.setEnabled(False)
        yield
        self._add_advanced_brick_row(disp_layout, "Shape Gap", gap_control)
        yield
        self.app.inputs[f"{mode}_gap_mm"] = gap_control
        yield
        gap_control.valueChanged.connect(self.app.schedule_texture_preview)
        yield
        self._add_advanced_brick_row(disp_layout, "Depth", depth_control)
        yield
        self._add_advanced_brick_row(disp_layout, "Direction", direction_combo)
        yield
        history_controls, undo_btn, redo_btn = self._make_texture_history_controls()
        yield
        operation_tree_group.layout().insertWidget(0, history_controls, alignment=Qt.AlignmentFlag.AlignLeft)
        yield

        layout.addWidget(disp_group)
        yield

        mapping_group = self._make_group("Mapping & Blend")
        yield
        mapping_controls = self._add_texture_mapping_controls(mapping_group.layout())
        yield
        layout.addWidget(mapping_group)
        yield

        equation_group = self._make_texture_equation_group()
        yield
        layout.addWidget(equation_group)
        yield
        from ui_components.texture_coating_controls import build_coating_group
        yield
        self.app.texture_coating_group = build_coating_group(self)
        yield
        layout.addWidget(self.app.texture_coating_group)
        yield
        layout.addWidget(operation_tree_group)
        yield
        self.app.inputs[f"{mode}_mode_brush"] = brush_btn
        yield
        self.app.inputs[f"{mode}_mode_surface"] = surface_btn
        yield
        self.app.inputs[f"{mode}_mode_object"] = object_btn
        yield
        self.app.inputs[f"{mode}_clear_btn"] = clear_btn
        yield
        self.app.inputs[f"{mode}_brush_radius"] = brush_slider
        yield
        self.app.inputs[f"{mode}_surface_angle"] = surface_slider
        yield
        self.app.inputs[f"{mode}_import_btn"] = import_btn
        yield
        self.app.inputs[f"{mode}_subdivide_btn"] = subd_btn
        yield
        self.app.inputs[f"{mode}_mesh_size"] = mesh_size
        yield
        self.app.inputs[f"{mode}_effect"] = effect_gallery
        yield
        self.app.inputs[f"{mode}_load_image"] = load_image_btn
        yield
        self.app.inputs[f"{mode}_projection"] = projection_combo
        yield
        self.app.inputs[f"{mode}_feature_size"] = scale_control
        yield
        self.app.inputs[f"{mode}_depth"] = depth_control
        yield
        self.app.inputs[f"{mode}_direction"] = direction_combo
        yield
        self.app.inputs[TEXTURE_LIVE_INPUT_KEY] = live_toggle
        yield
        self.app.inputs.update({f"{mode}_{name}": control for name, control in mapping_controls.items()})
        yield
        projection_combo.currentIndexChanged.connect(self._sync_texture_projection_effects)
        yield
        live_toggle.toggled.connect(self.app.set_texture_live_preview_enabled)
        yield
        self._connect_texture_preview_controls(effect_gallery, projection_combo, scale_control, depth_control, direction_combo, mapping_controls)
        yield

        self.app.input_meta[f"{mode}_mode_brush"] = {"label": None, "unit": None, "base_text": "Brush", "row": None}
        yield
        self.app.input_meta[f"{mode}_mode_surface"] = {"label": None, "unit": None, "base_text": "Surface", "row": None}
        yield
        self.app.input_meta[f"{mode}_mode_object"] = {"label": None, "unit": None, "base_text": "Object", "row": None}
        yield
        self.app.input_meta[f"{mode}_clear_btn"] = {"label": None, "unit": None, "base_text": "Clear", "row": None}
        yield
        self.app.input_meta[f"{mode}_brush_radius"] = {"label": brush_lbl, "unit": None, "base_text": "Brush Radius", "row": None}
        yield
        self.app.input_meta[f"{mode}_surface_angle"] = {"label": surface_label, "unit": None, "base_text": "Edge Angle", "row": None}
        yield
        self.app.input_meta[f"{mode}_import_btn"] = {"label": None, "unit": None, "base_text": "Import", "row": None}
        yield
        self.app.input_meta[f"{mode}_undo_btn"] = {"label": None, "unit": None, "base_text": "Undo", "row": None}
        yield
        self.app.input_meta[f"{mode}_redo_btn"] = {"label": None, "unit": None, "base_text": "Redo", "row": None}
        yield
        self.app.input_meta[f"{mode}_subdivide_btn"] = {"label": None, "unit": None, "base_text": "Subdivide", "row": None}
        yield
        self.app.input_meta[f"{mode}_adaptive_apply"] = {"label": None, "unit": None, "base_text": "Adaptive Apply", "row": None}
        yield
        self.app.input_meta[f"{mode}_effect"] = {"label": None, "unit": None, "base_text": "Effect", "row": None}
        yield
        self.app.input_meta[f"{mode}_load_image"] = {"label": None, "unit": None, "base_text": "Load Image", "row": None}
        yield
        self.app.input_meta[f"{mode}_projection"] = {"label": None, "unit": None, "base_text": "Projection", "row": None}
        yield
        self.app.input_meta[f"{mode}_feature_size"] = {"label": None, "unit": None, "base_text": "Feature Size", "row": None}
        yield
        self.app.input_meta[f"{mode}_depth"] = {"label": None, "unit": None, "base_text": "Depth", "row": None}
        yield
        self.app.input_meta[TEXTURE_LIVE_INPUT_KEY] = {"label": None, "unit": None, "base_text": TEXTURE_LIVE_TOGGLE_TEXT, "row": None}
        yield
        self._register_texture_mapping_meta(mode)
        yield

        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "inspector_sections": {"coating": self.app.texture_coating_group},
            "section_titles": {
                "selection": selection_group,
                "resolution": resolution_group,
                "operation": operation_group,
                "displacement": disp_group,
                "mapping": mapping_group,
                "equation": equation_group,
                "operation_tree": operation_tree_group,
            },
            "groups": [
                resolution_group,
                operation_group,
                disp_group,
                mapping_group,
                equation_group,
                operation_tree_group,
            ],
        }
        yield
        self.app.inputs[f"{mode}_undo_btn"] = undo_btn
        yield
        apply_texture_workflow_titles(self.app, self.app.page_meta[mode])
        yield
        self.app.inputs[f"{mode}_redo_btn"] = redo_btn
        yield
        self.app.inputs[f"{mode}_operation_tree"] = operation_tree
        yield
        self.app._update_texture_history_controls()
        yield
        groups = (resolution_group, disp_group, mapping_group, equation_group)
        yield
        self.app.texture_operation_buttons = operation_buttons
        yield
        self.app.texture_operation_groups = groups
        yield
        self._connect_texture_operation_buttons(operation_buttons, groups)
        yield
        self._activate_texture_operation(getattr(self.app, "texture_operation", TEXTURE_OPERATION_RELIEF), operation_buttons, groups)
        yield

        layout.addStretch()
        yield
        return scroll

    @staticmethod
    def _make_texture_live_toggle() -> QCheckBox:
        """Create the top-level automatic Texture preview toggle."""
        toggle = QCheckBox(TEXTURE_LIVE_TOGGLE_TEXT)
        toggle.setChecked(True)
        toggle.setToolTip(TEXTURE_LIVE_TOGGLE_TOOLTIP)
        return toggle

    def _make_texture_history_controls(self) -> tuple[QWidget, QPushButton, QPushButton]:
        """Create compact icon-only controls for the operation history."""
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        undo_button = self._make_texture_history_button("texture_undo.svg", "Undo")
        redo_button = self._make_texture_history_button("texture_redo.svg", "Redo")
        undo_button.clicked.connect(self.app.undo_texture_geometry)
        redo_button.clicked.connect(self.app.redo_texture_geometry)
        layout.addWidget(undo_button)
        layout.addWidget(redo_button)
        return container, undo_button, redo_button

    @staticmethod
    def _make_texture_history_button(icon_name: str, tooltip: str) -> QPushButton:
        """Create one accessible Texture history icon button."""
        button = QPushButton()
        button.setIcon(QIcon(str(image_asset_path(icon_name))))
        button.setIconSize(QSize(16, 16))
        button.setFixedSize(TEXTURE_HISTORY_BUTTON_WIDTH, TEXTURE_HISTORY_BUTTON_HEIGHT)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setStyleSheet(texture_history_button_style())
        return button

    def _add_texture_mapping_controls(self, layout: QVBoxLayout) -> dict[str, CompactDecimalStepper]:
        """Add compact mapping controls to the shared effect group."""
        controls = self._texture_mapping_controls()
        labels = self._texture_mapping_labels()
        for name, control in controls.items():
            self._add_texture_mapping_row(layout, labels[name], name, control)
        return controls

    def _add_texture_mapping_row(self, layout, label: str, name: str, control) -> None:
        """Add one mapping stepper with a synchronized slider."""
        row = QHBoxLayout()
        row.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        slider = self._make_texture_mapping_slider(name, control)
        row.addWidget(QLabel(label))
        row.addStretch()
        row.addWidget(slider, 1)
        row.addWidget(control)
        layout.addLayout(row)

    @staticmethod
    def _make_texture_mapping_slider(name: str, control: CompactDecimalStepper) -> _NoScrollSlider:
        """Create a slider that uses the mapping stepper as its value source."""
        slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        slider.setObjectName(f"texture_{name}_slider")
        slider.setFixedHeight(TEXTURE_SLIDER_HEIGHT)
        slider.setMinimumWidth(60)
        slider.setMaximumWidth(TEXTURE_SLIDER_WIDTH)
        slider.setRange(round(control.minimum() * TEXTURE_MAPPING_SLIDER_SCALE), round(control.maximum() * TEXTURE_MAPPING_SLIDER_SCALE))
        slider.setValue(round(control.value() * TEXTURE_MAPPING_SLIDER_SCALE))
        slider.valueChanged.connect(lambda value: control.setValue(value / TEXTURE_MAPPING_SLIDER_SCALE))
        control.valueChanged.connect(lambda value: slider.setValue(round(value * TEXTURE_MAPPING_SLIDER_SCALE)))
        return slider

    def _texture_mapping_controls(self) -> dict[str, CompactDecimalStepper]:
        """Create the central UV, seam, image, and boundary controls."""
        return {
            "scale_u": self._mapping_stepper(TEXTURE_SCALE_MIN, TEXTURE_SCALE_MAX, TEXTURE_SCALE_DEFAULT, 0.05, " x"),
            "scale_v": self._mapping_stepper(TEXTURE_SCALE_MIN, TEXTURE_SCALE_MAX, TEXTURE_SCALE_DEFAULT, 0.05, " x"),
            "offset_u": self._mapping_stepper(TEXTURE_OFFSET_MIN, TEXTURE_OFFSET_MAX, 0.0, 0.05),
            "offset_v": self._mapping_stepper(TEXTURE_OFFSET_MIN, TEXTURE_OFFSET_MAX, 0.0, 0.05),
            "rotation": self._mapping_stepper(TEXTURE_ROTATION_MIN, TEXTURE_ROTATION_MAX, 0.0, 1.0, " deg"),
            "texture_smoothing": self._mapping_stepper(0.0, TEXTURE_MAP_SMOOTHING_MAX, 0.0, 0.1, " px"),
            "transition_smoothing": self._mapping_stepper(0.0, 1.0, TEXTURE_TRANSITION_SMOOTHING_DEFAULT, 0.05),
            "mask_smoothing": self._mapping_stepper(TEXTURE_MASK_SMOOTHING_MIN, TEXTURE_MASK_SMOOTHING_MAX, 1.0, 1.0, " rings"),
        }

    def _mapping_stepper(self, minimum, maximum, value, step, suffix="") -> CompactDecimalStepper:
        """Create one fixed-size mapping value control."""
        control = CompactDecimalStepper(minimum, maximum, value, step, TEXTURE_STEPPER_DECIMALS)
        control.setSuffix(suffix)
        control.setFixedSize(TEXTURE_STEPPER_WIDTH, TEXTURE_STEPPER_HEIGHT)
        return control

    @staticmethod
    def _texture_mapping_labels() -> dict[str, str]:
        """Return concise labels for central mapping controls."""
        return {"scale_u": "Scale U", "scale_v": "Scale V", "offset_u": "Offset U", "offset_v": "Offset V", "rotation": "Rotation", "texture_smoothing": "Map Blur", "transition_smoothing": "Seam Blend", "mask_smoothing": "Mask Fade"}

    def _register_texture_mapping_meta(self, mode: str) -> None:
        """Register mapping labels for project-state discovery."""
        for name, label in self._texture_mapping_labels().items():
            self.app.input_meta[f"{mode}_{name}"] = {"label": None, "unit": None, "base_text": label, "row": None}

    def _connect_texture_preview_controls(self, effect, projection, scale, depth, direction, mapping) -> None:
        """Preview effect choices first and Live-gate continuous parameter edits."""
        effect.currentIndexChanged.connect(self.app.preview_texture_operation)
        projection.currentIndexChanged.connect(self.app.schedule_texture_preview)
        direction.currentIndexChanged.connect(self.app.schedule_texture_preview)
        for control in (scale, depth, *mapping.values()):
            control.setKeyboardTracking(True)
            control.valueChanged.connect(self.app.schedule_texture_preview)

    def _create_pattern_page(self):
        """Build the independent solid Pattern workspace."""
        scroll, _container, layout = self._make_scroll_page()
        import_btn = self._make_texture_import_button()
        title, subtitle = self._add_mode_page_header(
            layout,
            PATTERN_MODE,
            self._subtitle_for_mode(PATTERN_MODE),
            trailing_title_widgets=(self._texture_header_import_container(import_btn),),
        )
        groups = self._make_pattern_page_groups()
        from ui_components.texture_coating_controls import build_coating_group
        self.app.pattern_brick_group = groups[1]
        self.app.pattern_alignment_group = groups[2]
        self.app.pattern_coating_group = build_coating_group(self, PATTERN_MODE)
        buttons = self._make_pattern_action_buttons()
        for group in (self.app.pattern_coating_group, *groups[1:]):
            group.setStyleSheet(COLLAPSIBLE_GROUP_INDICATOR_STYLE)
            group.setContentsMargins(0, 0, 0, 0)
        for group in (groups[0], self.app.pattern_coating_group, *groups[1:]):
            layout.addWidget(group)
        history = StaticSectionGroupBox("Operation History")
        history.setStyleSheet(COLLAPSIBLE_GROUP_INDICATOR_STYLE)
        history.setContentsMargins(0, 0, 0, 0)
        history_row = QHBoxLayout()
        for name in ("edit", "undo", "redo"):
            history_row.addWidget(buttons[name])
        history.layout().addLayout(history_row)
        operation_tree = TextureOperationTreeWidget(
            self.app.edit_texture_operation_node,
            self.app.delete_texture_operation_nodes,
            self.app.undo_texture_operation_node,
            show_actions=False,
            numbered_steps=True,
        )
        history.layout().addWidget(operation_tree)
        self.app.inputs[f"{PATTERN_MODE}_operation_tree"] = operation_tree
        layout.addWidget(history)
        self._register_pattern_page(title, subtitle, groups, buttons)
        self.app.page_meta[PATTERN_MODE]["inspector_sections"] = {"coating": self.app.pattern_coating_group}
        self.app.page_meta[PATTERN_MODE]["section_titles"]["operation_tree"] = history
        self.app.page_meta[PATTERN_MODE]["groups"].append(history)
        apply_texture_workflow_titles(self.app, self.app.page_meta[PATTERN_MODE])
        layout.addStretch()
        return scroll

    def _make_pattern_page_groups(self) -> tuple[QWidget, QWidget, QWidget]:
        """Create selection, alignment, and geometry groups for Pattern."""
        selection, _title = self._make_texture_selection_section()
        self._add_texture_selection_controls(selection.layout())
        alignment, pattern = self._make_pattern_groups()
        return selection, pattern, alignment

    def _make_pattern_action_buttons(self) -> dict[str, QPushButton]:
        """Create and connect the independent Pattern command buttons."""
        specs = {"edit": ("Edit", C_BTN_BEIGE), "undo": ("Undo", C_BTN_BEIGE), "redo": ("Redo", C_BTN_BEIGE)}
        buttons = {name: self._make_action_button(label, color) for name, (label, color) in specs.items()}
        for button in buttons.values():
            button.setFixedSize(STICKY_ACTION_BUTTON_WIDTH, ACTION_BUTTON_HEIGHT)
        buttons["edit"].clicked.connect(self.app.edit_applied_advanced_brick_pattern)
        buttons["undo"].clicked.connect(self.app.undo_texture_geometry)
        buttons["redo"].clicked.connect(self.app.redo_texture_geometry)
        buttons["edit"].setEnabled(False)
        return buttons

    def _register_pattern_page(self, title, subtitle, groups, buttons) -> None:
        """Register Pattern metadata and actions under its own mode key."""
        selection, pattern, alignment = groups
        sections = {"selection": selection, "alignment": alignment, "pattern": pattern}
        self.app.page_meta[PATTERN_MODE] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": sections,
            "groups": [pattern, alignment],
        }
        for name, button in buttons.items():
            self.app.inputs[f"{PATTERN_MODE}_{name}_btn"] = button
        self.app._update_texture_history_controls()

    def _make_texture_operation_group(self):
        """Create the purpose-first Texture operation buttons."""
        group = self._make_group("Operation")
        grid = QGridLayout()
        grid.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        grid.setAlignment(Qt.AlignmentFlag.AlignLeft)
        buttons = {}
        for index, (operation, label) in enumerate(zip(TEXTURE_OPERATIONS, TEXTURE_OPERATION_LABELS)):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setFixedSize(104, TEXTURE_SELECTION_BUTTON_HEIGHT)
            set_button_family(button, ButtonFamily.TEXTURE_SELECTION)
            buttons[operation] = button
            grid.addWidget(button, index // 3, index % 3)
        group.layout().addLayout(grid)
        return group, buttons

    def _make_texture_equation_group(self):
        """Create safe equation-based normal-displacement controls."""
        group = self._make_group("Mathematical Displacement")
        equation = QLineEdit(TEXTURE_EQUATION_DEFAULT)
        amplitude = self._equation_stepper(TEXTURE_EQUATION_DEFAULT_AMPLITUDE_MM)
        wavelength = self._equation_stepper(TEXTURE_EQUATION_DEFAULT_WAVELENGTH_MM)
        direction = self._make_combo(list(TEXTURE_EQUATION_DIRECTIONS))
        group.layout().addWidget(QLabel("h(U,V)"))
        group.layout().addWidget(equation)
        self._add_advanced_brick_row(group.layout(), "Amplitude", amplitude)
        self._add_advanced_brick_row(group.layout(), "Wavelength L", wavelength)
        self._add_advanced_brick_row(group.layout(), "Direction", direction)
        self._register_texture_equation_inputs(equation, amplitude, wavelength, direction)
        return group

    def _equation_stepper(self, value: float) -> CompactDecimalStepper:
        """Create one millimeter-based equation input."""
        control = CompactDecimalStepper(TEXTURE_EQUATION_MIN_VALUE, TEXTURE_EQUATION_MAX_VALUE, value, TEXTURE_EQUATION_STEP, TEXTURE_STEPPER_DECIMALS)
        control.setSuffix(" mm")
        control.setFixedSize(TEXTURE_STEPPER_WIDTH, TEXTURE_STEPPER_HEIGHT)
        return control

    def _register_texture_equation_inputs(self, equation, amplitude, wavelength, direction) -> None:
        """Register equation controls in the shared Texture input map."""
        self.app.inputs.update({"Texture Studio_equation": equation, "Texture Studio_equation_amplitude": amplitude, "Texture Studio_equation_wavelength": wavelength, "Texture Studio_equation_direction": direction})

    def _make_pattern_groups(self):
        """Create the solid brick controls for the independent Pattern page."""
        alignment, angle, minus, plus = self._make_advanced_pattern_alignment_group()
        pattern = StaticSectionGroupBox("Architectural Pattern")
        controls = self._make_pattern_parameter_controls(pattern.layout())
        self._register_pattern_inputs(angle, minus, plus, controls)
        return alignment, pattern

    def _make_pattern_parameter_controls(self, layout) -> dict:
        """Create measurable brick geometry controls."""
        specs = (("brick_width", "Element Width", ADVANCED_BRICK_WIDTH_DEFAULT), ("brick_height", "Element Height", ADVANCED_BRICK_HEIGHT_DEFAULT), ("joint_width", "Joint Width", ADVANCED_BRICK_JOINT_DEFAULT), ("relief_depth", "Relief Depth", ADVANCED_BRICK_RELIEF_DEPTH_DEFAULT))
        controls = {name: self._advanced_pattern_stepper(value) for name, _label, value in specs}
        joint_enabled = QCheckBox("Enable gaps")
        joint_enabled.setChecked(True)
        joint_enabled.setToolTip("Turn off to cover the surface without joints between elements.")
        joint_enabled.toggled.connect(controls["joint_width"].setEnabled)
        joint_enabled.toggled.connect(self.app._clear_brick_pattern_preview)
        self._add_advanced_brick_row(layout, "Gaps", joint_enabled)
        controls["joint_enabled"] = joint_enabled
        for name, label, _value in specs:
            self._add_advanced_brick_row(layout, label, controls[name])
        controls["color_btn"] = self._advanced_brick_color_button()
        self._add_advanced_brick_row(layout, "Pattern Color", controls["color_btn"])
        return controls

    def _register_pattern_inputs(self, angle, minus, plus, controls) -> None:
        """Register Pattern controls under the independent page prefix."""
        values = {"grid_angle": angle, "rotate_minus_90_btn": minus, "rotate_plus_90_btn": plus, **controls}
        self.app.inputs.update({f"{TEXTURE_PATTERN_PREFIX}_{name}": control for name, control in values.items()})

    def _connect_texture_operation_buttons(self, buttons, groups) -> None:
        """Connect purpose buttons to the centralized visibility policy."""
        for operation, button in buttons.items():
            button.clicked.connect(lambda _checked, value=operation: self._activate_texture_operation(value, buttons, groups))

    def _activate_texture_operation(self, operation, buttons, groups) -> None:
        """Show only controls belonging to the selected Texture purpose."""
        self.app._restore_texture_preview_mesh()
        self.app._clear_brick_pattern_preview()
        self.app.texture_operation = operation
        resolution, displacement, mapping, equation = groups
        resolution.setVisible(True)
        displacement.setVisible(operation in {TEXTURE_OPERATION_RELIEF, TEXTURE_OPERATION_ROUGHNESS})
        mapping.setVisible(operation in {TEXTURE_OPERATION_RELIEF, TEXTURE_OPERATION_ROUGHNESS})
        equation.setVisible(operation == TEXTURE_OPERATION_EQUATION)
        coating_group = getattr(self.app, "texture_coating_group", None)
        if coating_group is not None:
            coating_group.setVisible(operation == "coating")
        resolution.setEnabled(operation != "coating")
        self._sync_texture_operation_buttons(buttons, operation)
        self._sync_texture_effect_items(operation)
        self.app.schedule_texture_preview()

    def _sync_texture_operation_buttons(self, buttons, active) -> None:
        """Render the operation controls as one exclusive button family."""
        font_px = max(TEXTURE_BUTTON_FONT_PX, self._input_button_font_px())
        for operation, button in buttons.items():
            button.setChecked(operation == active)
            button.setStyleSheet(texture_selection_button_style(operation == active, font_px))

    def _sync_texture_effect_items(self, operation) -> None:
        """Load only effects belonging to Relief or Roughness."""
        if operation not in {TEXTURE_OPERATION_RELIEF, TEXTURE_OPERATION_ROUGHNESS}:
            return
        gallery = self.app.inputs["Texture Studio_effect"]
        labels = TEXTURE_RELIEF_OPTIONS if operation == TEXTURE_OPERATION_RELIEF else TEXTURE_ROUGHNESS_OPTIONS
        types = TEXTURE_RELIEF_TYPES if operation == TEXTURE_OPERATION_RELIEF else TEXTURE_ROUGHNESS_TYPES
        gallery.blockSignals(True)
        gallery.set_effects(labels, types)
        gallery.blockSignals(False)
        self._sync_texture_projection_effects()
        self.app.texture_effect_name.setText(gallery.currentText())
        self._sync_texture_image_button(gallery)
        from services.texture.geometric_height import GEOMETRIC_TYPES
        self.app.inputs["Texture Studio_gap_mm"].setEnabled(gallery.selected_type() in GEOMETRIC_TYPES)

    def _sync_texture_projection_effects(self, *_args) -> None:
        """Keep every texture selectable for all projection modes."""
        projection = self.app.inputs["Texture Studio_projection"]
        volume_index = projection.findText("Volume 3D")
        if volume_index >= 0:
            projection.model().item(volume_index).setEnabled(True)
        gallery = self.app.inputs["Texture Studio_effect"]
        gallery.set_enabled_types(None)
        self.app.texture_effect_name.setText(gallery.currentText())

    def _sync_texture_image_button(self, combo) -> None:
        """Show image loading only for the custom height-map effect."""
        button = self.app.inputs.get("Texture Studio_load_image")
        if button is not None:
            button.setVisible(combo.currentText() == "Custom Image...")

    def _advanced_brick_color_button(self) -> QPushButton:
        """Create the compact applied-brick color selector."""
        from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_COLOR_DEFAULT

        color = getattr(self.app, "advanced_brick_color", ADVANCED_BRICK_COLOR_DEFAULT)
        button = QPushButton("Color")
        button.setFixedSize(ADVANCED_BRICK_COLOR_BUTTON_WIDTH, ADVANCED_BRICK_COLOR_BUTTON_HEIGHT)
        button.setStyleSheet(material_color_button_style(color))
        button.clicked.connect(self.app.choose_advanced_brick_color)
        return button

    def _make_advanced_pattern_alignment_group(self):
        """Create optional rotation controls for patch-local brick grids."""
        group = StaticSectionGroupBox("Local Pattern Direction")
        layout = group.layout()
        angle_controls, angle, rotate_minus_button, rotate_plus_button = self._make_advanced_pattern_angle_controls()
        self._add_advanced_brick_row(layout, "Local angle", angle_controls)
        note = QLabel("Each surface uses its own boundary corner and local axes.")
        note.setWordWrap(True)
        note.setProperty("role", "subtle")
        layout.addWidget(note)
        return group, angle, rotate_minus_button, rotate_plus_button

    def _make_advanced_pattern_angle_controls(self) -> tuple[QWidget, CompactDecimalStepper, QPushButton, QPushButton]:
        """Create the angle stepper and its signed quarter-turn shortcuts."""
        from services.texture.advanced_brick_pattern_definition import ADVANCED_BRICK_ANGLE_MAX, ADVANCED_BRICK_ANGLE_MIN

        angle = self._advanced_brick_stepper(ADVANCED_BRICK_ANGLE_MIN, ADVANCED_BRICK_ANGLE_MAX, 0.0, 1.0)
        angle.setSuffix(" deg")
        angle.valueChanged.connect(self.app.set_advanced_brick_angle)
        rotate_minus_button = self._make_advanced_pattern_rotate_button(
            ADVANCED_BRICK_ROTATE_MINUS_BUTTON_TEXT, ADVANCED_BRICK_ROTATE_LEFT_DIRECTION, "Rotate pattern -90°"
        )
        rotate_plus_button = self._make_advanced_pattern_rotate_button(
            ADVANCED_BRICK_ROTATE_PLUS_BUTTON_TEXT, ADVANCED_BRICK_ROTATE_RIGHT_DIRECTION, "Rotate pattern +90°"
        )
        angle_controls = QWidget()
        angle_layout = QHBoxLayout(angle_controls)
        angle_layout.setContentsMargins(0, 0, 0, 0)
        angle_layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        angle_layout.addWidget(angle)
        angle_layout.addWidget(rotate_minus_button)
        angle_layout.addWidget(rotate_plus_button)
        return angle_controls, angle, rotate_minus_button, rotate_plus_button

    def _make_advanced_pattern_rotate_button(self, icon: str, direction: int, tooltip: str) -> QPushButton:
        """Create one compact signed rotation control."""
        button = self._make_action_button(icon, C_BTN_BEIGE)
        button.setFixedSize(ADVANCED_BRICK_ROTATE_BUTTON_WIDTH, ADVANCED_BRICK_ROTATE_BUTTON_HEIGHT)
        button.setToolTip(tooltip)
        button.clicked.connect(lambda _checked=False: self.app.rotate_advanced_brick_angle_quarter_turn(direction))
        return button

    def _advanced_pattern_stepper(self, value: float) -> CompactDecimalStepper:
        """Create one millimeter-based solid Pattern input."""
        control = self._advanced_brick_stepper(ADVANCED_BRICK_SIZE_MIN, ADVANCED_BRICK_SIZE_MAX, value, ADVANCED_BRICK_RELIEF_DEPTH_STEP)
        control.setSuffix(" mm")
        return control

    def _make_texture_resolution_group(
        self,
        mode: str,
        title: str,
    ) -> tuple[QWidget, QPushButton, CompactDecimalStepper]:
        """Create the shared local-mesh preparation controls for Texture pages."""
        group = self._make_group(title)
        layout = group.layout()
        self._add_texture_resolution_description(layout)
        subd_btn = self._make_texture_subdivide_button()
        layout.addWidget(subd_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        mesh_size = self._add_texture_remesh_row(layout, mode)
        self._add_texture_apply_pipeline_controls(layout, mode)
        return group, subd_btn, mesh_size

    def _add_texture_apply_pipeline_controls(self, layout: QVBoxLayout, mode: str) -> None:
        """Add the full-quality adaptive Apply option."""
        adaptive = QCheckBox("Adaptive Apply")
        adaptive.setChecked(True)
        adaptive.setToolTip("Refine the connected mesh before full-quality displacement")
        layout.addWidget(adaptive)
        self.app.inputs[f"{mode}_adaptive_apply"] = adaptive

    @staticmethod
    def _add_texture_resolution_description(layout: QVBoxLayout) -> None:
        """Describe the local mesh preparation step."""
        description = QLabel("Prepare selected polygons before applying surface detail.")
        description.setWordWrap(True)
        description.setProperty("role", "subtle")
        layout.addWidget(description)

    def _make_texture_subdivide_button(self) -> QPushButton:
        """Create the shared selected-face subdivision action."""
        button = QPushButton("Subdivide")
        button.setFixedSize(TEXTURE_SUBDIVIDE_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
        button.setStyleSheet(self._header_button_style(C_BTN_BLUE, font_size=TEXTURE_BUTTON_FONT_PX, font_weight=700))
        button.clicked.connect(lambda: self.app.apply_subdivision() if hasattr(self.app, "apply_subdivision") else None)
        return button

    def _add_texture_remesh_row(self, layout: QVBoxLayout, mode: str) -> CompactDecimalStepper:
        """Add the shared selected-face remeshing controls."""
        mesh_size = self._make_texture_mesh_size_input()
        button = self._make_texture_resolution_button("Generate Mesh", self.app.apply_selected_surface_remesh, mode)
        self.app.inputs[f"{mode}_generate_mesh_btn"] = button
        self._add_texture_resolution_row(layout, mesh_size, button)
        return mesh_size

    @staticmethod
    def _add_texture_resolution_row(layout: QVBoxLayout, control: QWidget, button: QPushButton) -> None:
        """Add one compact mesh-preparation action row."""
        row = QHBoxLayout()
        row.addWidget(control)
        row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)

    def _make_texture_mesh_size_input(self, value: float = 1.0) -> CompactDecimalStepper:
        """Create the fixed-size local mesh-size input."""
        control = CompactDecimalStepper(0.05, 100.0, value, 0.05, TEXTURE_STEPPER_DECIMALS)
        control.setSuffix(" mm")
        control.setFixedSize(TEXTURE_STEPPER_WIDTH, TEXTURE_STEPPER_HEIGHT)
        return control

    def _make_texture_resolution_button(self, label: str, action, mode: str) -> QPushButton:
        """Create a mesh-preparation action bound to its owning Texture page."""
        button = QPushButton(label)
        button.setFixedSize(TEXTURE_REMESH_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
        button.clicked.connect(lambda: action(mode))
        return button

    def _advanced_brick_stepper(self, minimum: float, maximum: float, value: float, step: float) -> CompactDecimalStepper:
        """Create a fixed-size decimal input for an advanced brick parameter."""
        input_field = CompactDecimalStepper(minimum, maximum, value, step, TEXTURE_STEPPER_DECIMALS)
        input_field.setFixedSize(TEXTURE_STEPPER_WIDTH, TEXTURE_STEPPER_HEIGHT)
        return input_field

    @staticmethod
    def _add_advanced_brick_row(layout: QVBoxLayout, label: str, control: QWidget) -> None:
        """Add one compact labeled advanced brick input row."""
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        row.addStretch()
        row.addWidget(control)
        layout.addLayout(row)

    def _make_texture_import_button(self) -> QPushButton:
        """Create the shared STL import action for each Texture sub-page."""
        button = QPushButton("Import")
        button.setFixedSize(TEXTURE_IMPORT_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
        button.setProperty("_gitterburg_keep_button_size", True)
        set_button_family(button, ButtonFamily.DANGER_ACTION)
        button.setStyleSheet(self._header_button_style(C_BTN_RED, font_size=TEXTURE_BUTTON_FONT_PX, font_weight=700))
        button.clicked.connect(lambda _checked=False: self.app.import_texture_stl())
        return button

    @staticmethod
    def _make_texture_selection_section() -> tuple[StaticSectionGroupBox, StaticSectionGroupBox]:
        """Use the shared section heading without collapse behavior."""
        section = StaticSectionGroupBox("Surface Selection")
        section.setObjectName("textureSurfaceSelectionSection")
        return section, section

    def _texture_header_import_container(self, button: QPushButton) -> QWidget:
        """Inset the Texture import action from the panel scrollbar."""
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, TEXTURE_HEADER_RIGHT_INSET, 0)
        layout.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        objects = QPushButton("Nesneler" if self.app.current_language == "TR" else "Objects")
        objects.setObjectName("workspaceObjectsButton")
        objects.setFixedSize(TEXTURE_IMPORT_BUTTON_WIDTH, TEXTURE_COMMAND_BUTTON_HEIGHT)
        objects.setToolTip("Kayitli nesneyi Texture'da ac" if self.app.current_language == "TR" else "Open a saved object in Texture")
        objects.clicked.connect(self.app.choose_workspace_object)
        layout.addWidget(objects)
        layout.addWidget(button)
        return container

    def _make_texture_stl_export_button(self) -> QPushButton:
        """Create the shared STL export action for every Texture sub-page."""
        button = self._make_action_button(TEXTURE_STL_EXPORT_BUTTON_TEXT, C_BTN_BEIGE)
        button.setToolTip(TEXTURE_STL_EXPORT_BUTTON_TOOLTIP)
        button.clicked.connect(self.app.save_current_surface_mesh)
        return button

    def _add_texture_selection_controls(self, layout, on_mode_changed=None) -> dict[str, QPushButton]:
        """Add the shared face-selection controls to a Texture workspace page."""
        controls = self._texture_selection_buttons()
        self._add_selection_button_row(layout, controls, ("brush", "surface", "object", "clear"))
        self._style_texture_selection(controls, "brush")
        self._connect_texture_selection(controls, on_mode_changed)
        self._register_texture_selection_controls(
            lambda mode: self._set_texture_selection(controls, mode, on_mode_changed)
        )
        return controls

    def _add_selection_button_row(self, layout, controls: dict[str, QPushButton], names: tuple[str, ...]) -> None:
        """Keep all four selection actions inside one compact control."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(TEXTURE_COMPACT_ROW_SPACING)
        switch = QFrame()
        switch.setObjectName("surfaceScopeSwitch")
        switch.setStyleSheet(surface_selection_style(TEXTURE_BUTTON_FONT_PX))
        segments = QHBoxLayout(switch)
        segments.setContentsMargins(3, 3, 3, 3)
        segments.setSpacing(2)
        for name in names:
            segments.addWidget(controls[name], 1)
        row.addWidget(switch, 1)
        layout.addLayout(row)

    def _texture_selection_buttons(self) -> dict[str, QPushButton]:
        """Create consistently styled selection buttons."""
        labels = {"brush": "Brush", "surface": "Surface", "object": "Object", "clear": "Clear"}
        buttons = {name: QPushButton(label) for name, label in labels.items()}
        for button in buttons.values():
            button.setCheckable(True)
            button.setFixedHeight(TEXTURE_SELECTION_BUTTON_HEIGHT)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_family(button, ButtonFamily.TEXTURE_SELECTION)
        buttons["clear"].setObjectName("surfaceSelectionClear")
        buttons["brush"].setChecked(True)
        buttons["surface"].setToolTip("Select the surface bounded by sharp edges")
        return buttons

    def _connect_texture_selection(self, buttons: dict[str, QPushButton], on_mode_changed=None) -> None:
        """Wire the selected finish-tab scope to the shared controller."""
        from services.texture.selection_constants import SELECTION_MODE_CLEAR

        modes = {
            "brush": SELECTION_MODE_PAINT,
            "surface": SELECTION_MODE_SURFACE,
            "object": SELECTION_MODE_OBJECT,
            "clear": SELECTION_MODE_CLEAR,
        }
        for name, selection_mode in modes.items():
            buttons[name].clicked.connect(
                lambda _checked, mode=selection_mode: self._set_texture_selection(buttons, mode, on_mode_changed)
            )
        buttons["clear"].clicked.connect(self._clear_texture_selection)

    def _set_texture_selection(self, buttons: dict[str, QPushButton], selection_mode: str, on_mode_changed=None) -> None:
        """Activate a face scope and forward it to the shared selection controller."""
        from services.texture.selection_constants import SELECTION_MODE_CLEAR

        active = {
            SELECTION_MODE_PAINT: "brush",
            SELECTION_MODE_SURFACE: "surface",
            SELECTION_MODE_OBJECT: "object",
            SELECTION_MODE_CLEAR: "clear",
        }[selection_mode]
        self._style_texture_selection(buttons, active)
        if on_mode_changed is not None:
            on_mode_changed(selection_mode)
        if hasattr(self.app, "set_selection_mode"):
            self.app.set_selection_mode(selection_mode)

    def _clear_texture_selection(self, _checked: bool = False) -> None:
        """Clear selected faces and keep selection input inactive."""
        from services.texture.selection_constants import SELECTION_MODE_CLEAR

        for synchronizer in getattr(self, "_texture_selection_synchronizers", []):
            synchronizer(SELECTION_MODE_CLEAR)
        if hasattr(self.app, "clear_faces"):
            self.app.clear_faces()

    def _register_texture_selection_controls(self, synchronizer) -> None:
        """Register one Texture page to mirror the shared selection mode."""
        synchronizers = getattr(self, "_texture_selection_synchronizers", [])
        synchronizers.append(synchronizer)
        self._texture_selection_synchronizers = synchronizers

    def synchronize_texture_selection_controls(self) -> None:
        """Refresh every Texture sub-tab from the controller's active mode."""
        controller = getattr(self.app, "selection_controller", None)
        if controller is None:
            return
        for synchronizer in getattr(self, "_texture_selection_synchronizers", []):
            synchronizer(controller.selection_mode)

    def _style_texture_selection(self, buttons: dict[str, QPushButton], active: str) -> None:
        """Keep finish-tab selection buttons visually exclusive."""
        font_px = max(TEXTURE_BUTTON_FONT_PX, self._input_button_font_px())
        for name, button in buttons.items():
            button.setChecked(name == active)
            button.setStyleSheet(surface_selection_style(font_px))
