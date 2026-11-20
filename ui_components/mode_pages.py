from .inspector_sections import prepend_cell_rows
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QGroupBox, QLabel, QLineEdit,
    QHBoxLayout, QPushButton, QVBoxLayout, QWidget,
)

from localization import PAGE_TITLES
from services.negative_geometry_constants import NEGATIVE_BUTTON_LABEL
from services.structure_item_catalog import structure_items_for_family
from .advanced_pages import AdvancedPageMixin
from .custom_pages import CustomPageMixin
from .plate_pages import create_plate_page as _create_plate_page_helper, plate_equation_text as _plate_equation_text_helper
from modules.porous.pages import PorousPageMixin
from modules.truss.pages import TrussPageMixin, page_steps as truss_page_steps
from modules.tpms.pages import page_steps as tpms_page_steps
from modules.truss.catalog import MODES as TRUSS_MODES
from modules.tpms.catalog import MODES as TPMS_MODES
from modules.cad.pages import RegionStudioMixin
from modules.texture.pages import TextureStudioPageMixin
from modules.printing.pages import FdmPrintingPageMixin
from .mesh_workspace_page import MeshWorkspacePageMixin
from modules.topology.pages import TopologyPageMixin
from .multiple_page import MultiplePageMixin
from .button_styles import (
    action_button_style,
    header_button_style,
)
from .coordinate_system_selector import CoordinateSystemSelector, create_mode_text_toggle

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value


from .mode_page_core_mixin import FORM_LABEL_MIN_WIDTH, FORM_ROW_SPACING, ModePageCoreMixin
from .mode_page_sequential_mixin import ModePageSequentialMixin
from .mode_page_equation_mixin import ModePageEquationMixin

from .mode_page_variant_mixin import ModePageVariantMixin

from .mode_page_fields_mixin import ModePageFieldsMixin
from .mode_page_registry import DEFAULT_MODE_PAGE_REGISTRY, ModePageRegistry

COORDINATE_SELECTOR_ROW_SPACING = 3
COORDINATE_TOGGLE_GROUP_GAP = 6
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
    TrussPageMixin,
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
        self._mode_control_layouts = {}


    def create_mode_page(self, mode):
        """Build a page synchronously for startup and explicit state restoration."""
        from ui_components.gui_slices import drain_slices

        return drain_slices(ModePageBuilder.mode_page_steps(self, mode))

    def _create_mesh_workbench(self):
        from .mesh_workbench import MeshWorkbench

        scroll, container, layout = self._make_scroll_page()
        self.app.mesh_workbench = MeshWorkbench(self.app, container)
        layout.addWidget(self.app.mesh_workbench)
        layout.addStretch()
        return scroll

    def mode_page_steps(self, mode, prepared=None):
        """Yield between construction stages; every widget stays GUI-owned."""
        yield
        if self._registry is DEFAULT_MODE_PAGE_REGISTRY:
            family = getattr(self.app, "current_main_tab", None)
            if family == "lattice" and mode in TRUSS_MODES:
                return (yield from truss_page_steps(self, mode, prepared))
            if family == "tpms" and mode in TPMS_MODES:
                return (yield from tpms_page_steps(self, mode, prepared))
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
        return (yield from ModePageBuilder._registered_mode_page_steps(self, mode, prepared))

    def _registered_mode_page_steps(self, mode, prepared=None):
        yield
        resolution = self._registry.resolve(self, mode)
        yield
        if resolution.matched:
            self._place_dimensions_first(resolution.page)
            return resolution.page
        yield
        from modules.structures.pages import standard_page_steps

        return (yield from standard_page_steps(self, mode, prepared))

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
            cell.setParent(None)
            cell.deleteLater()
            return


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
        self._mode_control_layouts[mode] = selector_row_layout
        negative = self._create_negative_toggle(mode)
        self._mode_header_layouts[mode].addWidget(negative)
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

    def _create_negative_toggle(self, mode: str) -> QPushButton:
        """Create the labeled Negative button beside coordinate controls."""
        toggle = create_mode_text_toggle("Negative", NEGATIVE_BUTTON_LABEL)
        if not hasattr(self.app, "negative_generation_buttons"):
            self.app.negative_generation_buttons = {}
        self.app.negative_generation_buttons[mode] = toggle
        return toggle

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
