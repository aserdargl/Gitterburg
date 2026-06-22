from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from constants import (
    C_BTN_GREEN, C_BTN_RED,
)
from services.region_project import (
    RegionProject,
)
from .custom_widgets import _NoScrollSlider
from .region_designer_dialog import (
    REGION_INNER_GAP,
)

from .region_studio_widgets import RegionOpacityCloser


from .region_studio_generation_mixin import RegionStudioGenerationMixin
from .region_studio_contacts_mixin import RegionStudioContactsMixin
from .region_studio_controls_mixin import RegionStudioControlsMixin

class RegionStudioMixin(RegionStudioGenerationMixin, RegionStudioContactsMixin, RegionStudioControlsMixin):
    """Mixin providing all Region Studio page-building and generation methods.

    Used by ModePageBuilder (ui_components/mode_pages.py).
    All methods reference `self.app` (the main window) and helpers from
    ModePageBuilder that are resolved at runtime via Python's MRO.
    """

    def _create_region_studio_page(self):
        scroll, _, layout = self._make_scroll_page()
        self.app.region_studio_project = RegionProject()
        self.app.region_studio_controls = []
        self.app.region_studio_merge_controls = []

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(5)
        title = QLabel("Region Studio")
        title.setProperty("role", "heading")
        header_row.addWidget(title)
        header_row.addSpacing(5)
        live_btn = QPushButton("3D Live")
        live_btn.setCheckable(True)
        live_btn.setFixedSize(80, 30)
        live_btn.setToolTip("Enable lightweight live 3D preview for CAD edits.")
        live_btn.toggled.connect(lambda checked, b=live_btn: self._region_studio_update_live_button(b, checked))
        self._region_studio_update_live_button(live_btn, False)
        self.app.inputs["Region Studio_live_preview"] = live_btn
        self.app.register_live_preview_widget(live_btn, "Region Studio")
        import_btn = self._region_studio_button("Import", C_BTN_GREEN, 80)
        clear_btn = self._region_studio_button("Clear", C_BTN_RED, 70)
        import_btn.clicked.connect(self._region_studio_import)
        clear_btn.clicked.connect(self._region_studio_clear)
        header_row.addWidget(live_btn)
        header_row.addWidget(import_btn)
        header_row.addWidget(clear_btn)
        header_row.addStretch(1)
        subtitle = QLabel(
            "Import geometry and auto-detect separate regions.\n"
            "Choose Solid, TPMS, Lattice, Porous or Auxetic per region."
        )
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)
        layout.addLayout(header_row)
        layout.addWidget(subtitle)
        self.app.region_studio_status = QLabel("No geometry imported.")
        self.app.region_studio_status.setProperty("role", "subtle")
        layout.addWidget(self.app.region_studio_status)

        if not hasattr(self.app, "region_card_alpha"):
            self.app.region_card_alpha = 62
        regions_group = self._make_group("")
        regions_layout = regions_group.layout()
        regions_header = QHBoxLayout()
        regions_header.setContentsMargins(0, 0, 0, 0)
        regions_header.setSpacing(5)
        regions_title = QLabel("Regions")
        regions_title.setStyleSheet("font-weight: 400; color: #000000;")
        opacity_btn = QPushButton("Opacity")
        opacity_btn.setCheckable(True)
        opacity_btn.setFixedSize(65, 25)
        opacity_btn.setToolTip("Adjust transparent region card background intensity.")
        opacity_btn.setStyleSheet(self._region_studio_opacity_button_style(False))
        opacity_value = QLabel(f"{int(self.app.region_card_alpha)}")
        opacity_value.setFixedWidth(25)
        opacity_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        opacity_value.setProperty("role", "subtle")
        opacity_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        opacity_slider.setRange(0, 120)
        opacity_slider.setValue(int(self.app.region_card_alpha))
        opacity_slider.setFixedSize(120, 20)
        opacity_panel = QWidget()
        opacity_panel.setFixedSize(150, 25)
        opacity_panel_layout = QHBoxLayout(opacity_panel)
        opacity_panel_layout.setContentsMargins(0, 0, 0, 0)
        opacity_panel_layout.setSpacing(5)
        opacity_panel_layout.addWidget(opacity_slider)
        opacity_panel_layout.addWidget(opacity_value)
        opacity_panel.hide()

        opacity_wrap = QWidget()
        opacity_wrap.setFixedSize(150, 25)
        opacity_wrap_layout = QHBoxLayout(opacity_wrap)
        opacity_wrap_layout.setContentsMargins(0, 0, 0, 0)
        opacity_wrap_layout.setSpacing(0)
        opacity_wrap_layout.addWidget(opacity_btn, 0, Qt.AlignmentFlag.AlignRight)
        opacity_wrap_layout.addWidget(opacity_panel, 0, Qt.AlignmentFlag.AlignRight)

        def show_opacity_slider(checked: bool) -> None:
            if checked:
                opacity_btn.hide()
                opacity_panel.show()
                opacity_slider.setFocus(Qt.FocusReason.MouseFocusReason)
                opacity_btn.setStyleSheet(self._region_studio_opacity_button_style(True))
            else:
                opacity_panel.hide()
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
        self.app.region_studio_stack_layout.setContentsMargins(0, 0, 0, 0)
        self.app.region_studio_stack_layout.setSpacing(REGION_INNER_GAP)
        self.app.region_studio_stack_scroll.setWidget(self.app.region_studio_stack_widget)
        regions_layout.addWidget(self.app.region_studio_stack_scroll)
        layout.addWidget(regions_group)
        self._region_studio_refresh_table()

        layout.addStretch(1)
        return scroll
