from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

import constants
from constants import (
    C_BTN_GREEN, C_BTN_RED, TRUSS_LATTICE_LABEL,
)
from services.region_project_domain import RegionProject
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.opacity_control import make_opacity_button, make_opacity_panel, make_opacity_wrap
from ui_components.opacity_control_constants import OPACITY_COLLAPSED_WIDTH, OPACITY_PANEL_WIDTH
from ui_components.region_designer_dialog import (
    REGION_INNER_GAP,
)

from ui_components.region_studio_widgets import RegionOpacityCloser


from modules.cad.generation import RegionStudioGenerationMixin
from modules.cad.contacts import RegionStudioContactsMixin
from modules.cad.controls import RegionStudioControlsMixin

class RegionStudioMixin(RegionStudioGenerationMixin, RegionStudioContactsMixin, RegionStudioControlsMixin):
    """Mixin providing all Region Studio page-building and generation methods.

    Used by ModePageBuilder (ui_components/mode_pages.py).
    All methods reference `self.app` (the main window) and helpers from
    ModePageBuilder that are resolved at runtime via Python's MRO.
    """

    def _open_sketch(self):
        if not constants.SKETCH_UI_ENABLED:
            return
        from ui_components.cad_sketch_dialog import SketchEditor
        app = self.app
        if not hasattr(app, "cad_sketch_editor"):
            editor = app.cad_sketch_editor = SketchEditor(app)
            app.content_layout.addWidget(editor, 1)
            editor.finished.connect(self._leave_sketch)
            app.stacked_widget.currentChanged.connect(self._sketch_mode_changed)
        app.content_splitter.hide()
        app.feature_workbench.command_bar.hide()
        app.cad_sketch_editor.show()
        app.cad_sketch_editor.operation.setFocus()

    def _sketch_mode_changed(self, index):
        if index != self.app.page_index_by_mode["Region Studio"]:
            self._leave_sketch()

    def _leave_sketch(self, path=""):
        app = self.app
        if app.cad_sketch_editor.isHidden():
            return
        app.cad_sketch_editor.hide()
        app.content_splitter.show()
        app.feature_workbench.command_bar.show()
        if path:
            self._region_studio_import(sources=[path])

    def _create_region_studio_page(self):
        scroll, _, layout = self._make_scroll_page()
        self.app.region_studio_project = RegionProject()
        self.app.region_studio_controls = []
        self.app.region_studio_merge_controls = []

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(5)
        title = QLabel("Studio")
        title.setProperty("role", "heading")
        header_row.addWidget(title)
        header_row.addStretch(1)
        live_btn = QPushButton("3D Live")
        live_btn.setCheckable(True)
        live_btn.setFixedSize(48, 30)
        live_btn.setToolTip("Enable lightweight live 3D preview for CAD edits.")
        self._region_studio_style_live_button(live_btn)
        self.app.inputs["Region Studio_live_preview"] = live_btn
        self.app.register_live_preview_widget(live_btn, "Region Studio")
        sketch = self._region_studio_button("Sketch", C_BTN_GREEN, 64)
        sketch.setEnabled(constants.SKETCH_UI_ENABLED)
        sketch.clicked.connect(self._open_sketch)
        import_btn = self._region_studio_button("Import", C_BTN_GREEN, 62)
        clear_btn = self._region_studio_button("Clear", C_BTN_RED, 54)
        import_btn.clicked.connect(self._region_studio_import)
        clear_btn.clicked.connect(self._region_studio_clear)
        header_row.addWidget(live_btn)
        header_row.addWidget(sketch)
        header_row.addWidget(import_btn)
        header_row.addWidget(clear_btn)
        subtitle = QLabel(
            "Import geometry.\n"
            f"Choose Solid, TPMS, {TRUSS_LATTICE_LABEL}, or Porous per region."
        )
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)
        layout.addLayout(header_row)
        layout.addWidget(subtitle)
        self.app.region_studio_status = QLabel("No geometry imported.")
        self.app.region_studio_status.setProperty("role", "subtle")
        layout.addWidget(self.app.region_studio_status)
        from ui_components.anatomy_panel import AnatomyPanel
        self.app.anatomy_panel = AnatomyPanel(self)
        layout.addWidget(self.app.anatomy_panel.pick)
        layout.addWidget(self.app.anatomy_panel.group)
        layout.addWidget(self.app.anatomy_panel.motion.group)

        if not hasattr(self.app, "region_card_alpha"):
            self.app.region_card_alpha = 62
        regions_group = self._make_group("Region Settings")
        regions_layout = regions_group.layout()
        regions_header = QHBoxLayout()
        regions_header.setContentsMargins(0, 0, 0, 0)
        regions_header.setSpacing(5)
        regions_title = QLabel("Regions")
        regions_title.setStyleSheet("font-weight: 400; color: #000000;")
        opacity_btn = make_opacity_button(self._region_studio_opacity_button_style(False))
        opacity_btn.setToolTip("Adjust transparent region card background intensity.")
        opacity_value = QLabel(f"{int(self.app.region_card_alpha)}")
        opacity_value.setFixedWidth(25)
        opacity_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        opacity_value.setProperty("role", "subtle")
        opacity_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        opacity_slider.setRange(0, 120)
        opacity_slider.setValue(int(self.app.region_card_alpha))
        opacity_slider.setFixedSize(120, 20)
        opacity_panel = make_opacity_panel(opacity_slider, opacity_value)
        opacity_wrap = make_opacity_wrap(opacity_btn, opacity_panel)

        def show_opacity_slider(checked: bool) -> None:
            if checked:
                opacity_wrap.setFixedWidth(OPACITY_PANEL_WIDTH)
                opacity_btn.hide()
                opacity_panel.show()
                opacity_slider.setFocus(Qt.FocusReason.MouseFocusReason)
                opacity_btn.setStyleSheet(self._region_studio_opacity_button_style(True))
            else:
                opacity_panel.hide()
                opacity_wrap.setFixedWidth(OPACITY_COLLAPSED_WIDTH)
                opacity_btn.show()
                opacity_btn.setStyleSheet(self._region_studio_opacity_button_style(False))

        opacity_btn.toggled.connect(show_opacity_slider)
        opacity_slider.valueChanged.connect(lambda value, v=opacity_value: self._region_studio_card_opacity_changed(value, v))
        opacity_filter = RegionOpacityCloser(opacity_btn, opacity_panel)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(opacity_filter)
        self.app.region_opacity_filter = opacity_filter
        regions_header.addWidget(regions_title)
        regions_header.addStretch(1)
        regions_header.addWidget(opacity_wrap)
        regions_layout.addLayout(regions_header)
        self.app.region_studio_stack_scroll = QScrollArea()
        self.app.region_studio_stack_scroll.setWidgetResizable(True)
        self.app.region_studio_stack_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.app.region_studio_stack_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.app.region_studio_stack_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.app.region_studio_stack_scroll.setMinimumHeight(340)
        self.app.region_studio_stack_widget = QWidget()
        self.app.region_studio_stack_layout = QVBoxLayout(self.app.region_studio_stack_widget)
        from PySide6.QtWidgets import QLayout
        self.app.region_studio_stack_layout.setSizeConstraint(QLayout.SetMinimumSize)
        self.app.region_studio_stack_layout.setContentsMargins(0, 0, 0, 0)
        self.app.region_studio_stack_layout.setSpacing(REGION_INNER_GAP)
        self.app.region_studio_stack_scroll.setWidget(self.app.region_studio_stack_widget)
        regions_layout.addWidget(self.app.region_studio_stack_scroll)
        layout.addWidget(regions_group)
        self.app.page_meta["Region Studio"] = {
            "inspector_subtitle": subtitle,
            "inspector_sections": {"source": self.app.region_studio_status, "regions": regions_group},
        }
        self._region_studio_refresh_table()

        layout.addStretch(1)
        return scroll
