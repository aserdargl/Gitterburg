from .inspector_sections import organize_inspector_sections_steps, prepend_cell_rows, prepare_advanced_section
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QGroupBox, QLabel, QLineEdit,
    QHBoxLayout, QPushButton, QVBoxLayout, QWidget,
)

from constants import CUSTOM_STRUT_EDIT_BUTTON_TEXT, CUSTOM_STRUT_ITEM
from localization import PAGE_TITLES, UI_LABELS
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from services.negative_geometry_constants import NEGATIVE_BUTTON_LABEL
from services.structure_item_catalog import structure_items_for_family
from services.structure_equation_choice import items_with_equation_choice
from ui_components.node_sphere_controls import add_node_sphere_control
from services.lattice_variant_constants import LATTICE_VARIANT_KEY, LATTICE_VARIANTS
from services.ui_performance_constants import (
    UI_STEP_DIMENSION_FIELDS_CREATED,
    UI_STEP_EQUATION_CONTROLS_CREATED,
    UI_STEP_MODE_FIELDS_CREATED,
    UI_STEP_MODE_PAGE_FINALIZED,
    UI_STEP_MODE_PAGE_HEADER_CREATED,
    UI_STEP_MODE_PAGE_SHELL_CREATED,
    UI_STEP_SEQUENTIAL_CONTROLS_CREATED,
    UI_STEP_STRUCTURE_SELECTOR_CREATED,
)
from services.ui_performance_log import record_ui_performance_step
from .advanced_pages import AdvancedPageMixin
from .custom_pages import CustomPageMixin
from .plate_pages import create_plate_page as _create_plate_page_helper, plate_equation_text as _plate_equation_text_helper
from .porous_pages import PorousPageMixin
from .region_studio_mixin import RegionStudioMixin
from .texture_studio_mixin import TextureStudioPageMixin
from .fdm_printing_page import FdmPrintingPageMixin
from .mesh_workspace_page import MeshWorkspacePageMixin
from .topology_page import TopologyPageMixin
from .multiple_page import MultiplePageMixin
from .button_styles import (
    action_button_style,
    header_button_style,
)
from .equation_editor_factory import create_custom_equation_editor
from .custom_strut_editor_dialog import show_custom_strut_editor
from .coordinate_system_selector import CoordinateSystemSelector
from .gradient_spatial_profile_editor import connect_gradient_spatial_profile_dimensions
from .structure_equation_selection import sync_structure_equation_editor

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value


from .mode_page_core_mixin import FORM_LABEL_MIN_WIDTH, FORM_ROW_SPACING, ModePageCoreMixin
from .mode_page_sequential_mixin import ModePageSequentialMixin
from .mode_page_equation_mixin import ModePageEquationMixin

from .mode_page_variant_mixin import ModePageVariantMixin

from .mode_page_fields_mixin import ModePageFieldsMixin
from .mode_page_registry import DEFAULT_MODE_PAGE_REGISTRY, ModePageRegistry

NEGATIVE_TOGGLE_FONT_PX = 12
NEGATIVE_TOGGLE_HEIGHT = 20
NEGATIVE_TOGGLE_COLUMN_MIN_WIDTH = FORM_LABEL_MIN_WIDTH
NEGATIVE_TOGGLE_STYLE = "QCheckBox { color: #18212F; font-size: 12px; font-weight: 400; spacing: 6px; }"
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
COORDINATE_VIEWPORT_NOTE_TEMPLATES = {
    "EN": "Transform/Gradient coordinates: {coord}; viewport and export axes remain Cartesian XYZ.",
    "TR": "Donusum/Gradient koordinatlari: {coord}; gorunum ve disa aktarma eksenleri Kartezyen XYZ kalir.",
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
    TopologyPageMixin,
    MultiplePageMixin,
    PorousPageMixin,
    CustomPageMixin,
):
    def __init__(
        self,
        app,
        registry: ModePageRegistry = DEFAULT_MODE_PAGE_REGISTRY,
    ):
        self.app = app
        self._registry = registry
        self._mode_header_layouts = {}


    def create_mode_page(self, mode):
        """Build a page synchronously for startup and explicit state restoration."""
        from ui_components.gui_slices import drain_slices

        return drain_slices(ModePageBuilder.mode_page_steps(self, mode))

    def mode_page_steps(self, mode, prepared=None):
        """Yield between construction stages; every widget stays GUI-owned."""
        yield
        if self._registry is DEFAULT_MODE_PAGE_REGISTRY:
            from services.model_service_constants import CORE_LAYERS_MODE
            from ui_components.fusion_pages import create_sequential_merge_page_steps

            if mode == "Texture Studio":
                page = yield from self._create_texture_studio_page_steps()
                self._place_dimensions_first(page)
                return page
            sequential = {"Hybrid", "Advanced", "Architecture Regions", CORE_LAYERS_MODE}
            if mode in sequential or self._is_fusion_mode(mode):
                page = yield from create_sequential_merge_page_steps(self, mode)
                self._place_dimensions_first(page)
                return page
        yield
        resolution = self._registry.resolve(self, mode)
        yield
        if resolution.matched:
            self._place_dimensions_first(resolution.page)
            return resolution.page
        yield
        scroll, _, layout = self._make_scroll_page()
        yield
        existing_input_keys = set(self.app.inputs)
        record_ui_performance_step(UI_STEP_MODE_PAGE_SHELL_CREATED)
        title, subtitle = yield from self._add_mode_page_header_steps(
            layout,
            mode,
            self._subtitle_for_mode(mode),
            coordinate_selector=True,
        )
        yield
        record_ui_performance_step(UI_STEP_MODE_PAGE_HEADER_CREATED)

        catalog_items = prepared["structure_items"] if prepared is not None else self._items_for_mode(mode)
        type_items = items_with_equation_choice(catalog_items)
        selector_row = QWidget(layout.parentWidget())
        yield
        selector_layout = QVBoxLayout(selector_row)
        yield
        selector_layout.setContentsMargins(0, 0, 0, 0)
        selector_layout.setSpacing(4)
        yield from self.add_input_steps(selector_layout, f"{mode}_type", self._structure_selector_label(mode), is_dropdown=True, combo_items=type_items, wide=196)
        self._place_tpms_morphology_next_to_structure(mode)
        yield
        yield from self.add_input_steps(
            selector_layout,
            f"{mode}_{LATTICE_VARIANT_KEY}",
            "Form",
            is_dropdown=True,
            combo_items=list(LATTICE_VARIANTS),
            wide=196,
        )
        variant_row = self.app.input_meta[f"{mode}_{LATTICE_VARIANT_KEY}"]["row"]
        variant_row.setVisible(self._family_for_mode(mode) == "lattice")
        yield
        add_node_sphere_control(self, selector_layout, mode)
        yield
        self._add_custom_strut_editor_button(selector_layout, mode)
        yield
        if mode == "Graded":
            type_meta = self.app.input_meta.get(f"{mode}_type", {})
            if type_meta.get("label") is not None:
                type_meta["label"].hide()
            if type_meta.get("unit") is not None:
                type_meta["unit"].hide()
        yield
        layout.addWidget(selector_row)
        yield
        record_ui_performance_step(UI_STEP_STRUCTURE_SELECTOR_CREATED)

        parameters = self._make_group(PAGE_TITLES["EN"]["parameters"])
        yield
        parameters_layout = parameters.layout()
        yield from self._add_mode_specific_fields_steps(mode, parameters_layout)
        record_ui_performance_step(UI_STEP_MODE_FIELDS_CREATED)
        inline_unit_cell_keys = {
            "Normal": "Normal_cell",
            "Gradient": "g_cell",
            "Shift": "Shift_cell",
        }
        inline_unit_cell_key = inline_unit_cell_keys.get(mode)
        if inline_unit_cell_key and inline_unit_cell_key in self.app.input_meta:
            selector_layout.addWidget(self.app.input_meta[inline_unit_cell_key]["row"])
        yield

        inline_density_keys = {
            "Normal": "Normal_dens",
            "Shift": "Shift_dens",
        }
        inline_density_key = inline_density_keys.get(mode)
        if inline_density_key and inline_density_key in self.app.input_meta:
            selector_layout.addWidget(self.app.input_meta[inline_density_key]["row"])
        yield

        sample = self._make_group(PAGE_TITLES["EN"]["dimensions"])
        yield
        sample_layout = sample.layout()
        yield from self.add_input_steps(sample_layout, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
        yield from self.add_input_steps(sample_layout, f"{mode}_radius", "Radius", 1, "mm")
        yield from self.add_input_steps(sample_layout, f"{mode}_lx", SAMPLE_LENGTH_X_LABEL, 5, "mm")
        yield from self.add_input_steps(sample_layout, f"{mode}_ly", SAMPLE_WIDTH_Y_LABEL, 5, "mm")
        yield from self.add_input_steps(sample_layout, f"{mode}_lz", SAMPLE_HEIGHT_Z_LABEL, 5, "mm")
        if mode == "Gradient":
            connect_gradient_spatial_profile_dimensions(self.app)
        yield
        yield from self.add_input_steps(sample_layout, f"{mode}_mesh", "Mesh Spacing", 0.05, "mm")
        yield
        sandwich = yield from self._create_sandwich_row_steps(mode, parent=sample_layout.parentWidget())
        sample_layout.addWidget(sandwich)
        yield
        record_ui_performance_step(UI_STEP_DIMENSION_FIELDS_CREATED)
        boundary_widget = self.app.inputs[f"{mode}_bound"]
        boundary_widget.currentTextChanged.connect(lambda _, m=mode: self.app.update_radius_state(m))
        if mode in getattr(self.app, "coordinate_system_selectors", {}):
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
        yield

        custom_group = self._make_group(PAGE_TITLES["EN"]["custom"])
        yield
        custom_group.setVisible(False)
        yield
        custom_layout = custom_group.layout()
        custom_editor = create_custom_equation_editor(UI_LABELS["EN"]["custom_placeholder"])
        custom_editor.setEnabled(False)
        custom_editor.setVisible(False)
        yield

        def on_structure_changed(structure_name):
            sync_structure_equation_editor(structure_name, custom_editor, custom_group)

        structure_selector = self.app.inputs[f"{mode}_type"]
        structure_selector.currentTextChanged.connect(on_structure_changed)
        on_structure_changed(structure_selector.currentText())
        yield

        self.app.inputs[f"{mode}_custom_eq"] = custom_editor
        custom_layout.addWidget(custom_editor)
        yield

        unit_cell_keys = {
            "Normal": [],
            "Gradient": [],
            "Anisotropic": ["aniso_cx", "aniso_cy", "aniso_cz"],
            "Shift": [],
            "Hierarchic": ["hi_c1", "hi_c2"],
        }.get(mode, [])
        unit_cell_group = self._build_unit_cell_group(mode, unit_cell_keys)
        yield
        if unit_cell_group is not None:
            layout.addWidget(unit_cell_group)
        yield
        if parameters_layout.count() > 0:
            layout.addWidget(parameters)
        yield
        if mode == "Gradient" and hasattr(self.app, "_gradient_parameter_host"):
            layout.addWidget(self.app._gradient_parameter_host)
        yield
        layout.addWidget(sample)
        yield
        if mode in getattr(self.app, "coordinate_system_selectors", {}):
            layout.addWidget(coord_note)
        yield
        layout.addWidget(custom_group)
        yield
        advanced_group = prepare_advanced_section(mode, layout)
        twist_group = self._add_twist_fields(mode, advanced_group)
        yield
        twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
        generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
        if twist_toggle is not None:
            twist_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
        yield
        if generated_toggle is not None:
            generated_toggle.toggled.connect(lambda _checked, m=mode: self._refresh_sequential_ui(m))
        yield
        (advanced_group.layout() if advanced_group is not None else layout).addWidget(twist_group)
        yield

        live_keys = [
            key for key in self.app.inputs
            if key not in existing_input_keys and isinstance(self.app.inputs[key], QLineEdit)
        ]
        live_widgets = [self.app.inputs[key] for key in self.app.inputs if key not in existing_input_keys]
        _live_group, live_toggle, _live_controls_layout = self._add_live_slider_panel(
            layout, mode, live_keys, live_widgets
        )
        yield

        equation_group, equation_box = self._create_equation_group()
        yield
        layout.addWidget(equation_group)
        yield
        self._bind_mode_equation(mode, equation_box)
        yield
        record_ui_performance_step(UI_STEP_EQUATION_CONTROLS_CREATED)
        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "custom_editor": custom_editor,
            "section_titles": {
                "custom": custom_group,
                "unit_cell": unit_cell_group,
                "parameters": parameters,
                "sample": sample,
                "twist": twist_group,
                "equation": equation_group,
            },
            "groups": [
                g for g in (
                    [unit_cell_group, sample, parameters, custom_group, twist_group, equation_group]
                    if mode == "Gradient"
                    else [unit_cell_group, parameters, sample, custom_group, twist_group, equation_group]
                ) if g is not None
            ],
            "equation_group": equation_group,
            "equation_box": equation_box,
            "live_toggle": live_toggle,
            "unit_cell_geometry": {
                "before": twist_group if advanced_group is not None else sample,
                "group": None,
                "layout": advanced_group.layout() if advanced_group is not None else layout,
            },
        }
        if advanced_group is not None:
            self.app.page_meta[mode]["advanced_group"] = advanced_group
        yield from self._sync_unit_cell_geometry_group_steps(mode)
        yield from organize_inspector_sections_steps(self, mode, layout, selector_row, sample, twist_group)
        self.app.update_radius_state(mode)
        yield
        record_ui_performance_step(UI_STEP_SEQUENTIAL_CONTROLS_CREATED)
        layout.addStretch()
        record_ui_performance_step(UI_STEP_MODE_PAGE_FINALIZED)
        self._place_dimensions_first(scroll)
        yield
        return scroll


    def _place_dimensions_first(self, page):
        """Keep dimensions before every other settings group on mode pages."""
        if page is None or not hasattr(page, "widget") or page.widget() is None:
            return
        layout = page.widget().layout()
        groups = [
            (index, layout.itemAt(index).widget())
            for index in range(layout.count())
            if isinstance(layout.itemAt(index).widget(), QGroupBox)
        ]
        dimension_titles = {PAGE_TITLES["EN"][key] for key in ("dimensions", "sample")}
        for _, group in groups:
            if (group.accessibleName() or group.title()) in dimension_titles:
                self._merge_unit_cell_into_sample(layout, group)
                layout.removeWidget(group)
                layout.insertWidget(groups[0][0], group)
                break

    def _merge_unit_cell_into_sample(self, layout, sample):
        """Merge specialized pages' cell parameters into their sample group."""
        for meta in self.app.page_meta.values():
            sections = meta.get("section_titles", {})
            if sections.get("sample") is not sample:
                continue
            cell = sections.get("unit_cell")
            if cell is None:
                return
            rows = []
            while cell.layout().count():
                rows.append(cell.layout().takeAt(0).widget())
            prepend_cell_rows(sample, [row for row in rows if row is not None])
            layout.removeWidget(cell)
            sections["unit_cell"] = None
            meta["groups"] = [group for group in meta.get("groups", []) if group is not cell]
            cell.hide()
            cell.deleteLater()
            return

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

    def _fusion_items_for_family(self, family: str):
        if family == "porous":
            return structure_items_for_family("porous")
        if family == "lattice":
            return structure_items_for_family("lattice")
        return structure_items_for_family("tpms")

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
        if not hasattr(self.app, "coordinate_system_selectors"):
            self.app.coordinate_system_selectors = {}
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
        selector = self._create_coordinate_system_selector(mode, active_system)
        self.app.coordinate_system_selectors[mode] = selector
        if mode == "Gradient":
            self.app._gradient_coord_selector = selector
        selector_row_layout.addWidget(selector)
        selector_row_layout.addStretch()
        layout.addWidget(selector_row)

    def _create_coordinate_system_selector(self, mode: str, active_system: str) -> CoordinateSystemSelector:
        """Create the shared icon-only coordinate-system selector."""
        labels = COORDINATE_SYSTEM_LABELS[self._language_key()]
        selector = CoordinateSystemSelector(labels, active_system)
        selector.systemChanged.connect(lambda system, selected_mode=mode: self._on_coordinate_selector_clicked(selected_mode, system))
        return selector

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
        mismatch = natural.get(coord_system) != boundary
        if not mismatch and coord_system == "cartesian":
            note.setVisible(False)
            return
        note.setText(self._coordinate_note_text(coord_system, boundary, mismatch))
        note.setVisible(True)

    def _update_gradient_coord_note(self):
        self._update_coord_note("Gradient")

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

    def _coordinate_note_text(self, coord_system: str, boundary: str, mismatch: bool = True) -> str:
        """Return the coordinate-system context shown below the sample controls."""
        templates = COORDINATE_NOTE_TEMPLATES if mismatch else COORDINATE_VIEWPORT_NOTE_TEMPLATES
        template = templates[self._language_key()]
        return template.format(
            coord=self._coordinate_system_label(coord_system),
            bound=self._boundary_shape_label(boundary),
        )

    def _refresh_coordinate_selector_texts(self) -> None:
        """Refresh all coordinate selector labels from the active language."""
        labels = COORDINATE_SYSTEM_LABELS[self._language_key()]
        for selector in getattr(self.app, "coordinate_system_selectors", {}).values():
            selector.refresh_labels(labels)

    def _set_gradient_coordinate_system(self, system):
        self.app._gradient_coord_system = system
        profile_editor = getattr(self.app, "_gradient_profile_editor", None)
        if profile_editor is not None:
            profile_editor.set_available(
                system == "cartesian"
                and getattr(self.app, "_gradient_mode", "density") == "density"
            )
        selector = getattr(self.app, "_gradient_coord_selector", None)
        if selector is not None:
            selector.set_current_system(system)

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

        for axis_key, label_text, default_checked in specs[system]:
            row_widget = self.app._gradient_axis_rows[axis_key]
            check = self.app._gradient_axis_checks[axis_key]
            axis_label = getattr(self.app, "_gradient_axis_labels", {}).get(axis_key)
            if axis_label is not None:
                axis_label.setText(label_text)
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
