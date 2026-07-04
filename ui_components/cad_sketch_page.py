from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from constants import C_BTN_GREEN
from services.cad_sketch_mode import CAD_SKETCH_MODE
from ui_components.button_styles import action_button_style, family_for_action_color, set_button_family

CAD_SKETCH_OPEN_BUTTON_TEXT = "Open Sketch Editor"
CAD_SKETCH_OPEN_BUTTON_WIDTH = 150
CAD_SKETCH_OPEN_BUTTON_HEIGHT = 30


class CadSketchPageMixin:
    """Builds the CAD Sketch sub-tab page."""

    def _create_cad_sketch_page(self):
        """Create the CAD Sketch page inside the CAD tab."""
        scroll, _, layout = self._make_scroll_page()
        layout.addLayout(self._cad_sketch_title_row())
        layout.addWidget(self._cad_sketch_subtitle())
        layout.addWidget(self._cad_sketch_group())
        layout.addStretch()
        return scroll

    def _cad_sketch_title_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        title = QLabel(self.app.mode_titles[CAD_SKETCH_MODE])
        title.setProperty("role", "heading")
        row.addWidget(title)
        row.addStretch()
        return row

    def _cad_sketch_subtitle(self) -> QLabel:
        label = QLabel("Draw a 2D profile, extrude it, and load it as custom CAD geometry.")
        label.setProperty("role", "subtle")
        label.setWordWrap(True)
        return label

    def _cad_sketch_group(self):
        group = self._make_group("Sketch2Solid")
        group.layout().addWidget(self._cad_sketch_description())
        group.layout().addWidget(self._cad_sketch_open_button())
        return group

    def _cad_sketch_description(self) -> QLabel:
        label = QLabel("Rectangle, circle, and polygon profiles are exported through the existing STL import path.")
        label.setWordWrap(True)
        return label

    def _cad_sketch_open_button(self) -> QPushButton:
        button = QPushButton(CAD_SKETCH_OPEN_BUTTON_TEXT)
        button.setFixedSize(CAD_SKETCH_OPEN_BUTTON_WIDTH, CAD_SKETCH_OPEN_BUTTON_HEIGHT)
        button.setStyleSheet(action_button_style(C_BTN_GREEN, 11))
        set_button_family(button, family_for_action_color(C_BTN_GREEN))
        button.clicked.connect(self.app.open_cad_sketch)
        return button

