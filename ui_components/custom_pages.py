from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from core.libraries import extract_equation_parameters, parse_custom_parameters
from localization import PAGE_TITLES
from services.custom_equation_catalog import (
    CUSTOM_EQUATION_FAMILIES,
    CUSTOM_EQUATION_FAMILY_LABELS,
    save_custom_equation,
)
from services.dimension_label_text import SAMPLE_HEIGHT_Z_LABEL, SAMPLE_LENGTH_X_LABEL, SAMPLE_WIDTH_Y_LABEL
from .custom_widgets import _NoScrollComboBox, _NoScrollSlider
from .collapsible_group_box import create_collapsible_group_box
from .equation_editor_factory import create_custom_equation_editor
from .inline_live_slider_constants import INLINE_LIVE_TOGGLE_TEXT, INLINE_LIVE_TOGGLE_TOOLTIP

_SLIDER_MIN = -500
_SLIDER_MAX = 500
_SLIDER_SCALE = 100


from modules.tpms.pages import TPMSPageMixin


class CustomPageMixin(TPMSPageMixin):
    def _create_placeholder_page(self, mode):
        scroll, _, layout = self._make_scroll_page()
        title, subtitle = self._add_mode_page_header(
            layout,
            mode,
            "This module is prepared for the next expansion stage.",
        )

        intro = self._make_group("Coming Soon")
        intro_label = QLabel(
            "This workspace is reserved for a future generator family.\n"
            "The navigation is ready, so we can add its own sub-tools without touching the TPMS flow."
        )
        intro_label.setWordWrap(True)
        intro.layout().addWidget(intro_label)
        layout.addWidget(intro)

        roadmap = self._make_group("Planned Direction")
        roadmap_label = QLabel(self._placeholder_description(mode))
        roadmap_label.setWordWrap(True)
        roadmap.layout().addWidget(roadmap_label)
        layout.addWidget(roadmap)

        self.app.page_meta[mode] = {
            "title": title,
            "subtitle": subtitle,
            "section_titles": {
                "intro": intro,
                "roadmap": roadmap,
            },
            "groups": [intro, roadmap],
        }
        layout.addStretch()
        return scroll


    def _add_custom_equation_save_row(self, layout, name_input, equation_editor, params_editor):
        row_wrap = QWidget()
        row = QHBoxLayout(row_wrap)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        category = self._custom_equation_category_combo()
        button = QPushButton("Save")
        button.setFixedSize(58, 26)
        button.clicked.connect(lambda: self._save_custom_equation(name_input, category, equation_editor, params_editor))
        row.addWidget(QLabel("Save As"))
        row.addWidget(category)
        row.addStretch()
        row.addWidget(button)
        layout.addWidget(row_wrap)

    def _custom_equation_category_combo(self):
        combo = _NoScrollComboBox()
        combo.setFixedWidth(92)
        for family in CUSTOM_EQUATION_FAMILIES:
            combo.addItem(CUSTOM_EQUATION_FAMILY_LABELS[family], family)
        combo.setCurrentIndex(0)
        return combo

    def _save_custom_equation(self, name_input, category, equation_editor, params_editor):
        result = save_custom_equation(
            name_input.text(),
            category.currentData(),
            equation_editor.toPlainText(),
            params_editor.toPlainText(),
        )
        self.app.status.setText(result.message)
        if result.ok:
            self.app.page_builder.refresh_lattice_family_ui()

    def _on_hybrid_apply(self):
        self._on_sequential_apply("Hybrid")

    def _rebuild_hybrid_regions(self, count):
        self._rebuild_sequential_regions("Hybrid", count)

    def _placeholder_description(self, mode):
        descriptions = {
            "Lattice Beam": "Beam-based lattices such as BCC, FCC, octet and custom strut topologies.",
            "Voronoi Cell": "Voronoi and centroidal cellular structures with seed, density and thickness control.",
            "Stochastic Foam": "Random foam-like structures with statistical pore control and seeded reproducibility.",
            "Fusion": "Fusion tools for combining TPMS, lattice, and porous families with per-region merge methods.",
            "Periodic": "Planned for oscillatory or repeating transition masks in the fusion region.",
            "Union": "Planned for true voxel-domain boolean union between generated fields.",
            "Intersection": "Planned for true voxel-domain boolean intersection between generated fields.",
            "Difference": "Planned for true voxel-domain boolean subtraction between generated fields.",
            "Masking / Spatial Partitioning": "Planned for voxel masks, domains and region-based partition workflows.",
        }
        return descriptions.get(mode, "This area is reserved for a future design workflow.")

    def _create_hybrid_page(self):
        return self._create_sequential_merge_page("Hybrid")

    def _create_advanced_assembly_page(self):
        """Create the fixed-size Assembly composition page."""
        return self._create_sequential_merge_page("Advanced")

    def _create_architecture_regions_page(self):
        """Partition a previously generated Normal sample."""
        return self._create_sequential_merge_page("Architecture Regions")
