from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QLabel,
    QComboBox, QHBoxLayout, QPushButton, QVBoxLayout, QWidget,
)

from constants import C_BTN_GREEN, CUSTOM_STRUT_EDIT_BUTTON_TEXT, CUSTOM_STRUT_ITEM
from localization import PAGE_TITLES, UI_LABELS
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.cad_structure_modes import (
    CAD_STRUCTURE_COMBO_WIDTH,
    CAD_STRUCTURE_DEFAULT_CELL,
    CAD_STRUCTURE_DEFAULT_DENSITY,
    CAD_STRUCTURE_DEFAULT_MESH,
    CAD_STRUCTURE_MODE_DEFINITIONS,
    cad_structure_mode_definition,
)
from services.cad_sketch_mode import CAD_SKETCH_MODE
from services.model_service_constants import CORE_LAYERS_MODE
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from services.multiple_design_constants import MULTIPLE_MODE
from services.texture.surface_style_catalog import SURFACE_FINISH_MODE
from services.negative_geometry_constants import NEGATIVE_BUTTON_LABEL
from services.structure_item_catalog import structure_items_for_family
from .advanced_pages import AdvancedPageMixin
from .bound_slider_row import create_bound_slider_row
from .custom_pages import CustomPageMixin
from .plate_pages import create_plate_page as _create_plate_page_helper, plate_equation_text as _plate_equation_text_helper
from .porous_pages import PorousPageMixin
from .region_studio_mixin import RegionStudioMixin
from .texture_studio_mixin import TextureStudioPageMixin
from .fdm_printing_page import FdmPrintingPageMixin
from .mesh_workspace_page import MeshWorkspacePageMixin
from .multiple_page import MultiplePageMixin
from .button_styles import (
    action_button_style,
    header_button_style,
)
from .button_factory import make_equation_toggle_button
from .cad_sketch_page import CadSketchPageMixin
from .equation_editor_factory import create_custom_equation_editor
from .custom_strut_editor_dialog import show_custom_strut_editor

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value


from .mode_page_core_mixin import FORM_LABEL_MIN_WIDTH, FORM_ROW_SPACING, ModePageCoreMixin
from .mode_page_sequential_mixin import ModePageSequentialMixin
from .mode_page_equation_mixin import ModePageEquationMixin

from .mode_page_variant_mixin import ModePageVariantMixin

from .mode_page_fields_mixin import ModePageFieldsMixin

NEGATIVE_TOGGLE_FONT_PX = 12
NEGATIVE_TOGGLE_HEIGHT = 20
NEGATIVE_TOGGLE_COLUMN_MIN_WIDTH = FORM_LABEL_MIN_WIDTH
NEGATIVE_TOGGLE_STYLE = "QCheckBox { color: #18212F; font-size: 12px; font-weight: 400; spacing: 6px; }"
COORDINATE_SELECTOR_WIDTH = 116
COORDINATE_SELECTOR_HEIGHT = 22
COORDINATE_SELECTOR_FONT_PX = 10
COORDINATE_SELECTOR_SPACING = 2
COORDINATE_SELECTOR_ROW_SPACING = FORM_ROW_SPACING
DEFAULT_UI_LANGUAGE = "EN"
COORDINATE_SYSTEM_LABELS = {
    "EN": {
        "cartesian": "Cartesian",
        "cylindrical": "Cylindrical",
        "spherical": "Spherical",
    },
    "TR": {
        "cartesian": "Kartezyen",
        "cylindrical": "Silindirik",
        "spherical": "Kuresel",
    },
}
BOUNDARY_SHAPE_LABELS = {
    "EN": {
        "Cuboid": "Cuboid",
        "Cylindrical": "Cylindrical",
        "Spherical": "Spherical",
    },
    "TR": {
        "Cuboid": "Kuboid",
        "Cylindrical": "Silindirik",
        "Spherical": "Kuresel",
    },
}
COORDINATE_NOTE_TEMPLATES = {
    "EN": "Info: Coordinate system ({coord}) and boundary shape ({bound}) were selected independently.",
    "TR": "Bilgi: Koordinat sistemi ({coord}) ile sinir sekli ({bound}) bagimsiz secildi.",
}


class ModePageBuilder(
    AdvancedPageMixin,
    ModePageVariantMixin,
    ModePageFieldsMixin,
    ModePageCoreMixin,
    ModePageSequentialMixin,
    ModePageEquationMixin,
    RegionStudioMixin,
    TextureStudioPageMixin,
    FdmPrintingPageMixin,
    MeshWorkspacePageMixin,
    MultiplePageMixin,
    CadSketchPageMixin,
    PorousPageMixin,
    CustomPageMixin,
):
    def __init__(self, app):
        self.app = app


    def create_mode_page(self, mode):
        if mode == "Texture Studio":
            return self._create_texture_studio_page()
        if mode == SURFACE_FINISH_MODE:
            return self._create_surface_finish_page()
        if mode == "FDM":
            return self._create_fdm_printing_page()
        if mode == "Surface Mesh":
            return self._create_mesh_workspace_page()
        if mode == MULTIPLE_MODE:
            return self._create_multiple_page()
        if mode == CAD_SKETCH_MODE:
            return self._create_cad_sketch_page()
        if mode == "Region Studio":
            return self._create_region_studio_page()
        if mode == "Contacts":
            return self._create_region_contacts_page()
        if mode in CAD_STRUCTURE_MODE_DEFINITIONS:
            return self._create_cad_structure_page(mode)
        if mode == "Equation":
            return self._create_advanced_equation_page()
        if mode in {"Weierstrass Parametric", "Weierstrass Implicit"}:
            return self._create_weierstrass_page(mode)
        if mode == CORE_LAYERS_MODE:
            return self._create_sequential_merge_page(mode)
        if self._is_fusion_mode(mode):
            return self._create_sequential_merge_page(mode)
        if mode in {"Waffle Slabs", "Folded Plate Structures", "Shell Structures"}:
            return self._create_plate_page(mode)
        if mode in ADVANCED_POROUS_MODES:
            return self._create_advanced_porous_page(mode)
        if mode in {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"}:
            return self._create_porous_page(mode)
        if mode in getattr(self.app, "placeholder_modes", set()):
            return self._create_placeholder_page(mode)
        if mode == "Custom Field":
            return self._create_custom_field_page()
        if mode == "Hybrid":
            return self._create_hybrid_page()
        scroll, _, layout = self._make_scroll_page()
        title, subtitle = self._add_mode_page_header(
            layout,
            mode,
            self._subtitle_for_mode(mode),
            coordinate_selector=True,
        )

        type_items = self._items_for_mode(mode)
        selector_row = QWidget()
        selector_layout = QVBoxLayout(selector_row)
        selector_layout.setContentsMargins(0, 0, 0, 0)
        selector_layout.setSpacing(4)
        self.add_input(selector_layout, f"{mode}_type", "Lattice", is_dropdown=True, combo_items=type_items, wide=196)
        self._add_custom_strut_editor_button(selector_layout, mode)
        if mode == "Graded":
            type_meta = self.app.input_meta.get(f"{mode}_type", {})
            if type_meta.get("label") is not None:
                type_meta["label"].hide()
            if type_meta.get("unit") is not None:
                type_meta["unit"].hide()
        layout.addWidget(selector_row)

        parameters = self._make_group(PAGE_TITLES["EN"]["parameters"])
        parameters_layout = parameters.layout()
        self._add_mode_specific_fields(mode, parameters_layout)

        inline_unit_cell_keys = {
            "Normal": "Normal_cell",
            "Gradient": "g_cell",
            "Shift": "Shift_cell",
            "Auxetic": "Auxetic_cell",
        }
        inline_unit_cell_key = inline_unit_cell_keys.get(mode)
        if inline_unit_cell_key and inline_unit_cell_key in self.app.input_meta:
            selector_layout.addWidget(self.app.input_meta[inline_unit_cell_key]["row"])

        inline_density_keys = {
            "Normal": "Normal_dens",
            "Shift": "Shift_dens",
            "Auxetic": "Auxetic_dens",
        }
        inline_density_key = inline_density_keys.get(mode)
        if inline_density_key and inline_density_key in self.app.input_meta:
            selector_layout.addWidget(self.app.input_meta[inline_density_key]["row"])

        sample = self._make_group(PAGE_TITLES["EN"]["dimensions"])
        sample_layout = sample.layout()
        self.add_input(sample_layout, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        self.add_input(sample_layout, f"{mode}_radius", "Radius", 1, "mm")
        self.add_input(sample_layout, f"{mode}_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
        self.add_input(sample_layout, f"{mode}_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
        self.add_input(sample_layout, f"{mode}_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
        self.add_input(sample_layout, f"{mode}_mesh", "Mesh Spacing", 0.05, "mm")
        sample_layout.addWidget(self._create_sandwich_row(mode, default_thickness=1.0))
        boundary_widget = self.app.inputs[f"{mode}_bound"]
        boundary_widget.currentTextChanged.connect(lambda _, m=mode: self.app.update_radius_state(m))
        if mode in getattr(self.app, "coordinate_selector_combos", {}):
            coord_note = QLabel("")
            coord_note.setWordWrap(True)
            coord_note.setVisible(False)
            coord_note.setStyleSheet(
                "QLabel { font-size: 10px; color: #6B4A00; background: #FFF8DC; "
                "border: 1px solid #D4AF37; border-radius: 4px; padding: 3px 7px; }"
            )
            if not hasattr(self.app, "_coord_notes"):
                self.app._coord_notes = {}
            self.app._coord_notes[mode] = coord_note
            if mode == "Gradient":
                self.app._gradient_coord_note = coord_note
            layout.addWidget(coord_note)
            boundary_widget.currentTextChanged.connect(lambda _, m=mode: self._update_coord_note(m))

        custom_key = f"{mode}_custom_enabled"
        custom_toggle = self._attach_mode_equation_toggle(mode)
        if custom_toggle is None:
            custom_toggle = make_equation_toggle_button(UI_LABELS["EN"].get("equation_toggle", "Equation"), False)
        if mode == "Auxetic":
            custom_toggle.setVisible(False)
        self.app.inputs[custom_key] = custom_toggle
        custom_group = self._make_group(PAGE_TITLES["EN"]["custom"])
        custom_group.setVisible(False)
        custom_layout = custom_group.layout()
        custom_editor = create_custom_equation_editor(UI_LABELS["EN"]["custom_placeholder"])
        custom_editor.setEnabled(False)
        custom_editor.setVisible(False)

        def on_toggle(checked):
            custom_toggle.setStyleSheet(self._equation_toggle_button_style(bool(checked)))
            custom_editor.setEnabled(checked)
            custom_editor.setVisible(checked)
            custom_group.setVisible(checked)
            if checked:
                custom_editor.setStyleSheet("background-color: white;")
            else:
                custom_editor.setStyleSheet("")

        custom_toggle.toggled.connect(on_toggle)

        self.app.inputs[f"{mode}_custom_eq"] = custom_editor
        custom_layout.addWidget(custom_editor)

        unit_cell_keys = {
            "Normal": [],
            "Gradient": [],
            "Anisotropic": ["aniso_cx", "aniso_cy", "aniso_cz"],
            "Shift": [],
            "Auxetic": [],
            "Hierarchic": ["hi_c1", "hi_c2"],
        }.get(mode, [])
        unit_cell_group = self._build_unit_cell_group(mode, unit_cell_keys)
        if unit_cell_group is not None:
            layout.addWidget(unit_cell_group)
        if parameters_layout.count() > 0:
            layout.addWidget(parameters)
        if mode == "Gradient" and hasattr(self.app, "_gradient_parameter_host"):
            layout.addWidget(self.app._gradient_parameter_host)
        layout.addWidget(sample)
        if mode in getattr(self.app, "coordinate_selector_combos", {}):
            layout.addWidget(coord_note)
        layout.addWidget(custom_group)
        twist_group = self._add_twist_fields(mode)
        twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
        generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
        if twist_toggle is not None:
            twist_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
        if generated_toggle is not None:
            generated_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
        layout.addWidget(twist_group)

        live_group = None
        live_toggle = None
        if mode == "Hierarchic":
            live_keys = [
                "hi_dens",
                "hi_c1",
                "hi_c2",
                "hi_blend",
                f"{mode}_radius",
                f"{mode}_mesh",
                f"{mode}_lx",
                f"{mode}_ly",
                f"{mode}_lz",
            ]
            live_widgets = [
                self.app.inputs[f"{mode}_type"],
                self.app.inputs["hi_family2"],
                self.app.inputs["hi_type2"],
                self.app.inputs[f"{mode}_bound"],
                self.app.inputs[f"{mode}_custom_enabled"],
                self.app.inputs[f"{mode}_custom_eq"],
            ]
            live_group, live_toggle, _live_controls_layout = self._add_live_slider_panel(layout, mode, live_keys, live_widgets)
            layout.addWidget(live_group)

        equation_group, equation_box = self._create_equation_group()
        if mode == "Auxetic":
            equation_group.setTitle("Geometry Definition")
        layout.addWidget(equation_group)
        self._bind_mode_equation(mode, equation_box)
        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "custom_toggle": custom_toggle,
            "custom_editor": custom_editor,
            "section_titles": {
                "custom": custom_group,
                "unit_cell": unit_cell_group,
                "parameters": parameters,
                "sample": sample,
                "twist": twist_group,
                "live": live_group,
                "equation": equation_group,
            },
            "groups": [
                g for g in (
                    [unit_cell_group, sample, parameters, custom_group, twist_group, live_group, equation_group]
                    if mode == "Gradient"
                    else [unit_cell_group, parameters, sample, custom_group, twist_group, live_group, equation_group]
                ) if g is not None
            ],
            "equation_group": equation_group,
            "equation_box": equation_box,
            "live_toggle": live_toggle,
        }
        self.app.update_radius_state(mode)
        layout.addStretch()
        return scroll

    def _add_custom_strut_editor_button(self, layout, mode: str) -> None:
        if self._family_for_mode(mode) != "lattice":
            return
        combo = self.app.inputs[f"{mode}_type"]
        button = QPushButton(CUSTOM_STRUT_EDIT_BUTTON_TEXT)
        button.clicked.connect(lambda: show_custom_strut_editor(self.app))
        button.setVisible(combo.currentText() == CUSTOM_STRUT_ITEM)
        combo.currentTextChanged.connect(
            lambda text: button.setVisible(text == CUSTOM_STRUT_ITEM)
        )
        layout.addWidget(button)

    def _plate_equation_text(self, mode: str) -> str:
        return _plate_equation_text_helper(self, mode)

    def _create_plate_page(self, mode):
        return _create_plate_page_helper(self, mode)

    def _add_bound_slider(self, layout, key, label_text, minimum, maximum, scale, mode, integer=False):
        source = self.app.inputs[key]
        layout.addWidget(self._create_bound_slider_row(source, label_text, minimum, maximum, scale, mode, integer).widget)

    def _add_external_bound_slider(self, layout, source, label_text, minimum, maximum, scale, mode, integer=False):
        layout.addWidget(self._create_bound_slider_row(source, label_text, minimum, maximum, scale, mode, integer).widget)

    def _create_bound_slider_row(self, source, label_text, minimum, maximum, scale, mode, integer=False):
        return create_bound_slider_row(
            source,
            label_text,
            minimum,
            maximum,
            scale,
            integer,
            self._input_text_font_px(),
            self._format_slider_value,
            lambda: self.app.schedule_live_preview(mode),
        )

    def _fusion_items_for_family(self, family: str):
        if family == "porous":
            return structure_items_for_family("porous")
        if family == "auxetic":
            return structure_items_for_family("auxetic")
        if family == "lattice":
            return structure_items_for_family("lattice")
        return structure_items_for_family("tpms")

    def _create_cad_structure_page(self, mode: str):
        scroll, _, layout = self._make_scroll_page()
        self._add_cad_structure_header(layout, mode)
        self._add_cad_structure_parameters(layout, mode)
        self._register_cad_structure_live_widgets(mode)
        layout.addStretch()
        return scroll

    def _add_cad_structure_header(self, layout, mode: str) -> None:
        definition = cad_structure_mode_definition(mode)
        import_btn = self._region_studio_button("Import", C_BTN_GREEN, 80)
        import_btn.clicked.connect(lambda _checked=False, m=mode: self._cad_structure_import(m))
        self._add_mode_page_header(
            layout,
            mode,
            f"Apply {definition.title} settings to imported CAD regions.",
            post_title_widgets=(import_btn,),
        )

    def _cad_structure_import(self, mode: str) -> None:
        self._ensure_cad_region_studio_state()
        self._region_studio_import()
        if hasattr(self.app, "_prepare_cad_region_generation"):
            self.app._prepare_cad_region_generation(mode)

    def _ensure_cad_region_studio_state(self) -> None:
        if "Region Studio" not in getattr(self.app, "_created_mode_pages", set()):
            self.app._ensure_mode_page("Region Studio")

    def _add_cad_structure_parameters(self, layout, mode: str) -> None:
        definition = cad_structure_mode_definition(mode)
        group = self._make_group("Structure")
        group_layout = group.layout()
        items = self._fusion_items_for_family(definition.family)
        self.add_input(group_layout, f"{mode}_type", definition.structure_label, is_dropdown=True, combo_items=items, wide=CAD_STRUCTURE_COMBO_WIDTH)
        self._add_density_mode_input(group_layout, mode, f"{mode}_dens", "Relative Density", CAD_STRUCTURE_DEFAULT_DENSITY)
        self.add_input(group_layout, f"{mode}_cell", definition.cell_label, CAD_STRUCTURE_DEFAULT_CELL, "mm")
        self.add_input(group_layout, f"{mode}_mesh", "Mesh Spacing", CAD_STRUCTURE_DEFAULT_MESH, "mm")
        layout.addWidget(group)

    def _register_cad_structure_live_widgets(self, mode: str) -> None:
        keys = ("type", "dens", "cell", "mesh")
        for suffix in keys:
            widget = self.app.inputs.get(f"{mode}_{suffix}")
            if widget is not None:
                self.app.register_live_preview_widget(widget, mode)


    def _append_twist_note(self, text: str, mode: str) -> str:
        twist_note = self._twist_note_text(mode)
        if not twist_note:
            return text
        if not text.strip():
            return twist_note
        return f"{text}\n\n{twist_note}"


    def _action_button_style(self, color: str) -> str:
        font_px = self._action_button_font_px()
        return action_button_style(color, font_px)

    def _header_button_style(self, color: str, font_size: int = 14, font_weight: int = 400) -> str:
        return header_button_style(color, font_size, font_weight)

    def _add_coordinate_selector(self, layout, mode):
        if not hasattr(self.app, "coordinate_selector_combos"):
            self.app.coordinate_selector_combos = {}
        if not hasattr(self.app, "coordinate_systems"):
            self.app.coordinate_systems = {}

        default_system = "cartesian"
        if mode == "Gradient":
            self.app._gradient_coord_system = getattr(self.app, "_gradient_coord_system", default_system)
            active_system = self.app._gradient_coord_system
        else:
            active_system = self.app.coordinate_systems.get(mode, default_system)
            self.app.coordinate_systems[mode] = active_system

        selector_row = QWidget()
        selector_row_layout = QHBoxLayout(selector_row)
        selector_row_layout.setContentsMargins(0, 0, 0, 0)
        selector_row_layout.setSpacing(COORDINATE_SELECTOR_ROW_SPACING)
        selector_row_layout.addWidget(self._create_negative_toggle(mode))
        selector = QWidget()
        selector_layout = QHBoxLayout(selector)
        selector_layout.setContentsMargins(0, 0, 0, 0)
        selector_layout.setSpacing(COORDINATE_SELECTOR_SPACING)
        combo = self._create_coordinate_selector_combo(mode, active_system)
        self.app.coordinate_selector_combos[mode] = combo
        if mode == "Gradient":
            self.app._gradient_coord_combo = combo
        selector_layout.addWidget(combo)
        selector_row_layout.addWidget(selector)
        selector_row_layout.addStretch()
        layout.addWidget(selector_row)

    def _create_coordinate_selector_combo(self, mode: str, active_system: str) -> QComboBox:
        """Create the shared coordinate-system dropdown for mode headers."""
        combo = QComboBox()
        self._populate_coordinate_selector_combo(combo, active_system)
        combo.setFixedSize(COORDINATE_SELECTOR_WIDTH, COORDINATE_SELECTOR_HEIGHT)
        combo.setStyleSheet(self._coordinate_combo_style())
        combo.currentIndexChanged.connect(lambda _index, m=mode, c=combo: self._on_coordinate_selector_changed(m, c))
        return combo

    def _populate_coordinate_selector_combo(self, combo: QComboBox, active_system: str) -> None:
        """Load localized coordinate-system choices without abbreviations."""
        combo.blockSignals(True)
        combo.clear()
        for key in COORDINATE_SYSTEM_LABELS[DEFAULT_UI_LANGUAGE]:
            combo.addItem(self._coordinate_system_label(key), key)
        combo.setCurrentIndex(max(0, combo.findData(active_system, Qt.UserRole)))
        combo.blockSignals(False)

    def _create_negative_toggle(self, mode: str) -> QCheckBox:
        """Create the compact Negative checkbox for coordinate-enabled pages."""
        toggle = QCheckBox(NEGATIVE_BUTTON_LABEL)
        self._configure_negative_toggle(toggle)
        if not hasattr(self.app, "negative_generation_buttons"):
            self.app.negative_generation_buttons = {}
        self.app.negative_generation_buttons[mode] = toggle
        return toggle

    @staticmethod
    def _configure_negative_toggle(toggle: QCheckBox) -> None:
        """Apply the shared compact font for the Negative title-row checkbox."""
        font = toggle.font()
        font.setPixelSize(NEGATIVE_TOGGLE_FONT_PX)
        font.setWeight(QFont.Weight.Normal)
        toggle.setFont(font)
        toggle.setMinimumWidth(NEGATIVE_TOGGLE_COLUMN_MIN_WIDTH)
        toggle.setFixedHeight(NEGATIVE_TOGGLE_HEIGHT)
        toggle.setStyleSheet(NEGATIVE_TOGGLE_STYLE)

    def _on_coordinate_selector_changed(self, mode: str, combo: QComboBox) -> None:
        """Apply the coordinate-system value selected in the dropdown."""
        self._on_coordinate_selector_clicked(mode, str(combo.currentData(Qt.UserRole)))

    def _on_coordinate_selector_clicked(self, mode, system):
        if mode == "Gradient":
            self._set_gradient_coordinate_system(system)
        else:
            if not hasattr(self.app, "coordinate_systems"):
                self.app.coordinate_systems = {}
            self.app.coordinate_systems[mode] = system
            if hasattr(self.app, "_update_twist_ui_for_mode"):
                self._update_twist_ui_for_mode(mode)
        self._update_coord_note(mode)

    def _update_coord_note(self, mode):
        coord_notes = getattr(self.app, "_coord_notes", {})
        note = coord_notes.get(mode)
        if note is None:
            return
        coord_system = self._coordinate_system_for_mode(mode)
        boundary_widget = self.app.inputs.get(f"{mode}_bound")
        boundary = boundary_widget.currentText() if boundary_widget else "Cuboid"
        natural = {"cartesian": "Cuboid", "cylindrical": "Cylindrical", "spherical": "Spherical"}
        if natural.get(coord_system) != boundary:
            note.setText(self._coordinate_note_text(coord_system, boundary))
            note.setVisible(True)
        else:
            note.setVisible(False)

    def _update_gradient_coord_note(self):
        self._update_coord_note("Gradient")

    def _coordinate_combo_style(self) -> str:
        """Return the compact shared style for coordinate dropdowns."""
        return self._combo_style().replace(
            f"font-size: {self._input_text_font_px()}px;",
            f"font-size: {COORDINATE_SELECTOR_FONT_PX}px;",
        )

    def _language_key(self) -> str:
        """Return the active UI language key with a stable English fallback."""
        language = getattr(self.app, "current_language", DEFAULT_UI_LANGUAGE)
        return language if language in COORDINATE_SYSTEM_LABELS else DEFAULT_UI_LANGUAGE

    def _coordinate_system_label(self, key: str) -> str:
        """Return the visible coordinate-system label for the active language."""
        labels = COORDINATE_SYSTEM_LABELS[self._language_key()]
        return labels.get(key, key)

    def _boundary_shape_label(self, key: str) -> str:
        """Return the visible boundary-shape label for the active language."""
        labels = BOUNDARY_SHAPE_LABELS[self._language_key()]
        return labels.get(key, key)

    def _coordinate_note_text(self, coord_system: str, boundary: str) -> str:
        """Return the coordinate/boundary mismatch note for the active language."""
        template = COORDINATE_NOTE_TEMPLATES[self._language_key()]
        return template.format(
            coord=self._coordinate_system_label(coord_system),
            bound=self._boundary_shape_label(boundary),
        )

    def _refresh_coordinate_selector_texts(self) -> None:
        """Refresh all coordinate selector labels from the active language."""
        for mode, combo in getattr(self.app, "coordinate_selector_combos", {}).items():
            active = self._coordinate_system_for_mode(mode)
            self._populate_coordinate_selector_combo(combo, active)

    def _set_gradient_coordinate_system(self, system):
        self.app._gradient_coord_system = system
        combo = getattr(self.app, "_gradient_coord_combo", None)
        if combo is not None:
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(system, Qt.UserRole)))
            combo.blockSignals(False)

        specs = {
            "cartesian": [
                ("x", "X Axis", True),
                ("y", "Y Axis", False),
                ("z", "Z Axis", True),
            ],
            "cylindrical": [
                ("x", "Radial", True),
                ("y", "Axial", True),
                ("z", "Angular", False),
            ],
            "spherical": [
                ("x", "Radial", True),
                ("y", "Polar", False),
                ("z", "Azimuth", False),
            ],
        }

        for row_index, (axis_key, label_text, default_checked) in enumerate(specs[system]):
            row_widget = self.app._gradient_axis_rows[axis_key]
            check = self.app._gradient_axis_checks[axis_key]
            axis_label = getattr(self.app, "_gradient_axis_labels", {}).get(axis_key)
            if axis_label is not None:
                axis_label.setText(label_text)
            if system == "spherical" and axis_key in {"y", "z"}:
                row_widget.hide()
                check.setChecked(False)
            else:
                row_widget.show()
                if not any(cb.isChecked() for cb in self.app._gradient_axis_checks.values()):
                    check.setChecked(default_checked)
                elif axis_key == "x" and system in {"cylindrical", "spherical"}:
                    check.setChecked(default_checked)

        if system != "cartesian":
            font_px = self._input_button_font_px()
            self.app._gradient_btn_cell.setEnabled(False)
            self.app._gradient_btn_cell.setStyleSheet(
                "QPushButton { background:#E3DED0; color:#8A8168; font-weight:600; "
                f"border-radius:5px; border:1px solid #D0C6A8; font-size:{font_px}px; padding:0 6px; }}"
            )
            if getattr(self.app, "_gradient_mode", "density") == "cell_pitch":
                self.app._set_gradient_mode("density")
        else:
            self.app._gradient_btn_cell.setEnabled(True)
            self.app._set_gradient_mode(getattr(self.app, "_gradient_mode", "density"))
