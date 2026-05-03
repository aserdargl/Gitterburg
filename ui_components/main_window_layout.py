from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QProgressBar,
    QPushButton, QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from constants import C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from localization import PAGE_TITLES, UI_LABELS
from .custom_widgets import _EditablePercentLabel, _NoScrollSlider


class _MatteQuickCloser(QObject):
    def __init__(self, button: QPushButton, panel: QWidget):
        super().__init__(panel)
        self.button = button
        self.panel = panel

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.MouseButtonPress or not self.panel.isVisible():
            return False
        widget = QApplication.widgetAt(event.globalPosition().toPoint())
        current = widget
        while current is not None:
            if current in {self.panel, self.button}:
                return False
            current = current.parentWidget()
        self.panel.hide()
        self.button.show()
        return False


class _GothicHeaderFrame(QFrame):
    _background_tile: QPixmap | None = None

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = self.rect().adjusted(2, 2, -2, -2)
        painter.setClipRect(rect)
        has_image = self._draw_background_tile(painter, rect)
        if not has_image:
            self._draw_arcade_band(painter, rect, top=True)
            self._draw_arcade_band(painter, rect, top=False)
            self._draw_eastern_lattice(painter, rect)
        painter.end()

    @classmethod
    def _load_background_tile(cls) -> QPixmap:
        if cls._background_tile is None:
            image_path = Path(__file__).resolve().parents[1] / "Background1.jpg"
            source = QPixmap(str(image_path))
            if source.isNull():
                cls._background_tile = QPixmap()
            else:
                cls._background_tile = source.scaledToHeight(
                    170,
                    Qt.TransformationMode.SmoothTransformation,
                )
        return cls._background_tile

    def _draw_background_tile(self, painter: QPainter, rect) -> bool:
        tile = self._load_background_tile()
        if tile.isNull():
            return False
        painter.save()
        painter.setOpacity(0.28)
        painter.drawTiledPixmap(rect, tile, QPointF(0, 0).toPoint())
        painter.setOpacity(1.0)
        painter.fillRect(rect, QColor(12, 48, 72, 78))
        painter.restore()
        return True

    @staticmethod
    def _draw_arcade_band(painter: QPainter, rect, top: bool) -> None:
        span = 40
        half = span / 2
        if top:
            base_y = rect.top() + 22
            apex_y = rect.top() + 5
            inner_base_y = rect.top() + 19
            inner_apex_y = rect.top() + 11
        else:
            base_y = rect.bottom() - 22
            apex_y = rect.bottom() - 5
            inner_base_y = rect.bottom() - 19
            inner_apex_y = rect.bottom() - 11

        painter.setPen(QPen(QColor(228, 199, 125, 42), 1.0))
        start_x = rect.left() - span
        end_x = rect.right() + span
        x = start_x
        while x < end_x:
            arch = QPainterPath()
            arch.moveTo(QPointF(x, base_y))
            arch.quadTo(QPointF(x + half, apex_y), QPointF(x + span, base_y))
            painter.drawPath(arch)

            inner = QPainterPath()
            inner.moveTo(QPointF(x + 7, inner_base_y))
            inner.quadTo(QPointF(x + half, inner_apex_y), QPointF(x + span - 5, inner_base_y))
            painter.drawPath(inner)
            painter.drawLine(QPointF(x + half, base_y), QPointF(x + half, apex_y + 3))
            x += span

    @staticmethod
    def _draw_eastern_lattice(painter: QPainter, rect) -> None:
        painter.setPen(QPen(QColor(238, 215, 151, 28), 0.9))
        step = 30
        top = rect.top() + 10
        bottom = rect.bottom() - 10
        x = rect.left()
        while x <= rect.right() + step:
            painter.drawLine(QPointF(x, top), QPointF(x + step, bottom))
            painter.drawLine(QPointF(x + step, top), QPointF(x, bottom))
            x += step


class _CameraViewButton(QPushButton):
    def __init__(self, owner, view_name: str):
        super().__init__(view_name)
        self._owner = owner
        self._view_name = view_name
        if view_name in {"Front", "Side", "Top"}:
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.customContextMenuRequested.connect(self._show_default_menu)

    def _show_default_menu(self, pos) -> None:
        self._owner.show_camera_default_menu(self._view_name, self, pos)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._view_name in {"Front", "Side", "Top"} and event.button() == Qt.MouseButton.RightButton:
            self._owner.show_camera_default_menu(self._view_name, self, event.pos())
            event.accept()
            return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event) -> None:
        if self._view_name in {"Front", "Side", "Top"}:
            self._owner.show_camera_default_menu(self._view_name, self, event.pos())
            event.accept()
            return
        super().contextMenuEvent(event)


class MainWindowLayoutMixin:
    def _initialize_preview_viewport(self) -> None:
        if getattr(self, "preview_vtk_widget", None) is not None:
            return

        try:
            import vedo
            import vtk
            from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

            self.preview_vtk_widget = QVTKRenderWindowInteractor(self.preview_container)
            self.plotter = vedo.Plotter(qt_widget=self.preview_vtk_widget, bg="white", interactive=False)
            self.preview_layout.addWidget(self.preview_vtk_widget, 0, 0)

            try:
                self._scale_bar = vtk.vtkLegendScaleActor()
                self._scale_bar.RightAxisVisibilityOff()
                self._scale_bar.TopAxisVisibilityOff()
                self._scale_bar.LeftAxisVisibilityOff()
                self._scale_bar.BottomAxisVisibilityOn()
                self._scale_bar.SetLabelFormat("%.0f mm")
                for _axis in (self._scale_bar.GetBottomAxis(),):
                    _axis.GetLabelTextProperty().SetColor(0.3, 0.3, 0.3)
                    _axis.GetLabelTextProperty().SetFontSize(10)
                    _axis.GetProperty().SetColor(0.3, 0.3, 0.3)
                self.plotter.renderer.AddActor(self._scale_bar)
            except Exception:
                self._scale_bar = None

            self.preview_interactor = self.preview_vtk_widget.GetRenderWindow().GetInteractor()
            self.preview_interactor.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())

            self.corner_axes_actor = vtk.vtkAxesActor()
            self.corner_axes_actor.SetTotalLength(1.55, 1.55, 1.55)
            self.corner_axes_actor.SetCylinderRadius(0.032)
            self.corner_axes_actor.SetConeRadius(0.48)
            self.corner_axes_actor.SetSphereRadius(0.14)
            self.corner_axes_actor.SetNormalizedLabelPosition(1.18, 1.18, 1.18)
            self.corner_axes_actor.SetXAxisLabelText("X")
            self.corner_axes_actor.SetYAxisLabelText("Y")
            self.corner_axes_actor.SetZAxisLabelText("Z")
            self.orientation_widget = vtk.vtkOrientationMarkerWidget()
            self.orientation_widget.SetOrientationMarker(self.corner_axes_actor)
            self.orientation_widget.SetInteractor(self.preview_interactor)
            self.orientation_widget.SetViewport(0.0, 0.0, 0.23, 0.23)
            self.orientation_widget.SetEnabled(1)
            self.orientation_widget.InteractiveOff()

            self.preview_vtk_widget.lower()
            self.preview_image_label.raise_()
            self.preview_loading_label.hide()
        except Exception as exc:
            self.preview_loading_label.setText("Viewport initialization failed.")
            if hasattr(self, "status"):
                self.status.setText(f"Viewport init failed: {exc}")

    def _apply_display_group_style(self) -> None:
        self.display_group.setStyleSheet("")

    @staticmethod
    def _modern_side_button_style(primary: bool = False) -> str:
        if primary:
            return (
                "QPushButton { background: #EEECE4; color: #4F5645; font-weight: 400; "
                "border-radius: 8px; border: 1px solid #D7D3C4; padding: 0px 10px; font-size: 10px; }"
                "QPushButton:hover { background: #E4E0D2; color: #43493A; border: 1px solid #B9B39F; }"
                "QPushButton:checked { background: #6C735B; color: #F8FAF6; border: 1px solid #565D48; }"
                "QPushButton:pressed { background: #5C634D; color: #F8FAF6; border: 1px solid #4D5440; }"
                "QPushButton:disabled { background: #F3F1EA; color: #AAA695; border: 1px solid #E1DED2; }"
            )
        return (
            "QPushButton { background: #FFFFFF; color: #18212F; font-weight: 400; "
            "border-radius: 8px; border: 1px solid #CBD5E1; padding: 0px 10px; font-size: 10px; }"
            "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
            "QPushButton:checked { background: #6C735B; color: #F8FAF6; border: 1px solid #565D48; }"
            "QPushButton:pressed { background: #EEF2F7; border: 1px solid #64748B; }"
            "QPushButton:disabled { background: #EAEFF5; color: #94A3B8; border: 1px solid #D6DEE8; }"
        )

    @staticmethod
    def _modern_view_button_style(accent: bool = False) -> str:
        if accent:
            return (
                "QPushButton { background: #F0EEE7; color: #5A604C; font-weight: 700; "
                "border-radius: 8px; border: 1px solid #D3CFBE; font-size: 10px; padding: 0px 8px; }"
                "QPushButton:hover { background: #E4E0D2; border: 1px solid #A7A18B; }"
                "QPushButton:checked { background: #6C735B; color: #F8FAF6; border: 1px solid #565D48; }"
                "QPushButton:pressed { background: #5C634D; color: #F8FAF6; border: 1px solid #4D5440; }"
            )
        return (
            "QPushButton { background: #FFFFFF; color: #18212F; font-weight: 700; "
            "border-radius: 8px; border: 1px solid #CBD5E1; font-size: 10px; padding: 0px 8px; }"
            "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
            "QPushButton:checked { background: #6C735B; color: #FFFFFF; border: 1px solid #565D48; }"
            "QPushButton:pressed { background: #5C634D; color: #FFFFFF; border: 1px solid #4D5440; }"
        )

    def _show_matte_quick_slider(self) -> None:
        if not bool(getattr(self, "matte_enabled", False)):
            self.matte_enabled = True
            if getattr(self, "current_mesh", None) is not None:
                self.apply_render_settings(reset_camera=False)
        self._refresh_matte_controls()
        self.matte_quick_button.hide()
        self.matte_quick_panel.show()
        self.matte_quick_slider.show()
        self.matte_quick_slider.setFocus(Qt.FocusReason.MouseFocusReason)

    def build_header(self) -> None:
        self.header_frame = _GothicHeaderFrame()
        self.header_frame.setObjectName("PanelFrame")
        self.header_frame.setStyleSheet(
            f"QFrame#PanelFrame {{ "
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 #0E2A3B, stop:0.5 #14394C, stop:1 #0E2A3B); "
            f"border: 2px solid #9B8141; border-radius: 8px; }}"
        )
        layout = QHBoxLayout(self.header_frame)
        layout.setContentsMargins(15, 10, 15, 10)
        layout.setSpacing(5)

        title_wrap = QVBoxLayout()
        title_wrap.setSpacing(1)
        title_row = QHBoxLayout()
        title_row.setSpacing(0)
        self.title_label = QLabel("Lattice Designer")
        self.title_label.setStyleSheet(
            "color: #F7E9BC; background: rgba(12, 48, 72, 95); border-radius: 5px; "
            "font-size: 20px; font-weight: 700; letter-spacing: 0px;"
        )
        title_row.addWidget(self.title_label)
        title_row.addStretch()
        self.subtitle_label = QLabel(UI_LABELS["EN"]["app_subtitle"])
        self.subtitle_label.setStyleSheet(
            "color: #B7D3DF; background: rgba(12, 48, 72, 70); border-radius: 4px; "
            "font-size: 12px;"
        )
        self.imported_geometry_label = QLabel("")
        self.imported_geometry_label.setStyleSheet("color: #D8E7CB; font-size: 11px; padding-top: 2px;")
        self.imported_geometry_label.hide()
        title_wrap.addLayout(title_row)
        title_wrap.addWidget(self.subtitle_label)
        title_wrap.addWidget(self.imported_geometry_label)
        layout.addLayout(title_wrap)
        layout.addStretch()
        self.btn_open_project = self._make_header_button("Open", C_BTN_BLUE, 88)
        self.btn_open_project.clicked.connect(self.open_project)
        self.btn_save_project = self._make_header_button("Save", C_BTN_BEIGE, 88)
        self.btn_save_project.clicked.connect(self.save_project)
        self.btn_upload_geometry = self._make_header_button("Upload", C_BTN_GREEN, 88)
        self.btn_upload_geometry.clicked.connect(self.upload_custom_geometry)
        self.btn_clear_geometry = self._make_header_button("Clear", C_BTN_RED, 88)
        self.btn_clear_geometry.clicked.connect(self.clear_imported_geometry)
        self.btn_en = self._make_header_button("EN", C_BTN_GREEN, 62)
        self.btn_en.clicked.connect(lambda: self.set_language("EN"))
        self.btn_tr = self._make_header_button("TR", C_BTN_BEIGE, 62)
        self.btn_tr.clicked.connect(lambda: self.set_language("TR"))
        self.btn_region_designer = self._make_header_button("Regions", C_BTN_BLUE, 90)
        self.btn_region_designer.clicked.connect(self.open_region_designer)
        self.btn_settings = self._make_header_button("Settings", C_BTN_BEIGE, 96)
        self.btn_settings.clicked.connect(self.open_theme_dialog)
        self.btn_academics = self._make_header_button("Academics", C_BTN_GREEN, 104)
        self.btn_academics.clicked.connect(self.show_academics)
        self.btn_about = self._make_header_button("About", C_BTN_BLUE, 92)
        self.btn_about.clicked.connect(self.show_about)

        layout.addWidget(self.btn_en)
        layout.addWidget(self.btn_tr)
        layout.addWidget(self.btn_region_designer)
        layout.addWidget(self.btn_settings)
        layout.addWidget(self.btn_academics)
        layout.addWidget(self.btn_about)
        self.main_layout.addWidget(self.header_frame)

    def _make_header_button(self, text: str, color: str, width: int) -> QPushButton:
        button = QPushButton(text)
        button.setFixedSize(width, 28)
        button.setStyleSheet(self._header_button_style(color))
        return button

    @staticmethod
    def _header_button_style(color: str, font_size: int = 13, font_weight: int = 700) -> str:
        return (
            f"QPushButton {{ background: {color}; color: white; font-weight: {font_weight}; "
            f"font-size: {font_size}px; border-radius: 6px; border: 1.2px solid rgba(255,255,255,0.24); padding: 0px; }}"
            f"QPushButton:hover {{ border: 1.6px solid rgba(255,255,255,0.50); }}"
            f"QPushButton:pressed {{ border: 1px solid rgba(0,0,0,0.25); padding: 0px; }}"
        )

    def build_tabs(self) -> None:
        self.main_layout.addWidget(self.navigation_builder.build_main_tabs())
        self.main_layout.addWidget(self.navigation_builder.build_sub_tabs())

    def build_content(self) -> None:
        self.content_layout = QHBoxLayout()
        self.content_layout.setSpacing(8)
        self.content_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.content_splitter.setChildrenCollapsible(False)
        self.content_splitter.setHandleWidth(8)
        self.content_splitter.setStyleSheet(
            "QSplitter::handle { background: #C2D2DD; border-radius: 3px; }"
        )
        self.build_left_panel()
        self.build_right_panel()
        self.content_splitter.addWidget(self.left_panel)
        self.content_splitter.addWidget(self.right_panel)
        self.content_splitter.setStretchFactor(0, 0)
        self.content_splitter.setStretchFactor(1, 1)
        self.input_panel_width_px = 500
        self.content_splitter.setSizes(
            [self.input_panel_width_px, max(700, 1300 - self.input_panel_width_px)]
        )
        self.content_splitter.splitterMoved.connect(self._on_content_splitter_moved)
        self.content_layout.addWidget(self.content_splitter)
        self.main_layout.addLayout(self.content_layout, stretch=1)

    def build_left_panel(self) -> None:
        panel = QFrame()
        panel.setObjectName("PanelFrame")
        panel.setMaximumWidth(720)
        panel.setMinimumWidth(280)
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.stacked_widget = QStackedWidget()
        self.page_index_by_mode = {}
        self._created_mode_pages = set()
        for mode in self.all_modes:
            self.page_index_by_mode[mode] = self.stacked_widget.count()
            self.stacked_widget.addWidget(QWidget())
        layout.addWidget(self.stacked_widget, 1)
        self._build_sticky_actions_bar(layout)

        self.left_panel_default_width = 500
        self.left_panel = panel

    def _ensure_mode_page(self, mode: str) -> None:
        if mode in getattr(self, "_created_mode_pages", set()):
            return
        index = self.page_index_by_mode.get(mode)
        if index is None:
            return
        old_widget = self.stacked_widget.widget(index)
        page = self.page_builder.create_mode_page(mode)
        self.stacked_widget.removeWidget(old_widget)
        old_widget.deleteLater()
        self.stacked_widget.insertWidget(index, page)
        self._created_mode_pages.add(mode)

        actions_group = self.page_meta.get(mode, {}).get("section_titles", {}).get("actions")
        if actions_group is not None:
            actions_group.hide()
        mesh_row = self.input_meta.get(f"{mode}_mesh", {}).get("row")
        if mesh_row is not None:
            mesh_row.hide()

    def _build_sticky_actions_bar(self, layout: QVBoxLayout) -> None:
        self.sticky_actions_group = QFrame()
        self.sticky_actions_group.setObjectName("StickyActionsBar")
        self.sticky_actions_group.setStyleSheet(
            "QFrame#StickyActionsBar { "
            "background: rgba(247, 244, 236, 0.98); "
            "border: 1px solid #D6D0C0; border-radius: 8px; }"
        )
        outer = QVBoxLayout(self.sticky_actions_group)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(8)

        self.sticky_actions_title = QLabel(PAGE_TITLES["EN"]["actions"])
        self.sticky_actions_title.setStyleSheet("font-weight: 700; color: #352E18;")
        header_row.addWidget(self.sticky_actions_title)
        header_row.addStretch(1)

        self.sticky_mesh_label = QLabel("Mesh Density Points")
        self.sticky_mesh_label.setStyleSheet("font-weight: 600; color: #51472F;")
        header_row.addWidget(self.sticky_mesh_label)

        self.sticky_mesh_input = QSpinBox()
        self.sticky_mesh_input.setRange(1, 5000)
        self.sticky_mesh_input.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.sticky_mesh_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sticky_mesh_input.setFixedWidth(76)
        self.sticky_mesh_input.setFixedHeight(24)
        self.sticky_mesh_input.setStyleSheet(
            "QSpinBox { background: #FFFFFF; color: #18212F; border: 1px solid #D1D9E6; "
            "border-radius: 10px; padding: 0px 8px; font-size: 10pt; }"
            "QSpinBox:focus { background: #FCFDFF; border: 1px solid #3B82F6; }"
            "QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: none; }"
        )
        self.sticky_mesh_input.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sticky_mesh_input.lineEdit().setStyleSheet(
            "QLineEdit { background: transparent; color: #18212F; border: none; padding: 0px; font-size: 10pt; }"
        )
        self.sticky_mesh_input.valueChanged.connect(self._on_sticky_mesh_changed)
        header_row.addWidget(self.sticky_mesh_input, 0, Qt.AlignmentFlag.AlignRight)
        outer.addLayout(header_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        outer.addLayout(grid)

        self.sticky_generate_btn = self.page_builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
        self.sticky_preview_btn = self.page_builder._make_action_button(UI_LABELS["EN"]["preview"], C_BTN_BLUE)
        self.sticky_save_btn = self.page_builder._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
        self.sticky_stop_btn = self.page_builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)

        self.sticky_generate_btn.clicked.connect(lambda: self.run_generator(self.current_mode))
        self.sticky_preview_btn.clicked.connect(lambda: self.run_generator(self.current_mode, preview=True))
        self.sticky_save_btn.clicked.connect(self.save_current_stl)
        self.sticky_stop_btn.clicked.connect(self.clear_current_model)

        grid.addWidget(self.sticky_generate_btn, 0, 0)
        grid.addWidget(self.sticky_preview_btn, 0, 1)
        grid.addWidget(self.sticky_save_btn, 0, 2)
        grid.addWidget(self.sticky_stop_btn, 0, 3)
        layout.addWidget(self.sticky_actions_group, 0)

    def build_right_panel(self) -> None:
        panel = QFrame()
        panel.setObjectName("PanelFrame")
        panel.setMinimumWidth(480)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(5)

        viewer_row = QHBoxLayout()
        viewer_row.setSpacing(5)
        viewer_row.setContentsMargins(0, 0, 0, 0)

        self.preview_container = QWidget(panel)
        self.preview_layout = QGridLayout(self.preview_container)
        self.preview_layout.setContentsMargins(0, 0, 0, 0)
        self.preview_layout.setSpacing(0)
        self.preview_vtk_widget = None
        self.plotter = None
        self.preview_interactor = None
        self.orientation_widget = None
        self._scale_bar = None

        self.preview_loading_label = QLabel("Initializing viewport...", self.preview_container)
        self.preview_loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_loading_label.setStyleSheet(
            "background: #F7F4EC; border: 1px solid #D6D0C0; border-radius: 8px; "
            "padding: 10px; color: #4A5670; font-weight: 600;"
        )
        self.preview_layout.addWidget(self.preview_loading_label, 0, 0)
        self.export_btn = QPushButton("Export", self.preview_container)
        self.export_btn.setParent(None)
        self.export_btn.setFixedSize(74, 28)
        self.export_btn.setStyleSheet(self._header_button_style(C_BTN_BLUE, font_size=10, font_weight=700))
        self.export_btn.clicked.connect(self.open_export_dialog)

        self.preview_image_label = QLabel(self.preview_container)
        self.preview_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image_label.setStyleSheet(
            "background: #F7F4EC; border: 1px solid #D6D0C0; border-radius: 8px; padding: 6px;"
        )
        self.preview_image_label.setScaledContents(True)
        self.preview_image_label.hide()
        self.preview_layout.addWidget(self.preview_image_label, 0, 0)

        self.viewport_view_buttons = {}

        self.appearance_button = QPushButton(UI_LABELS["EN"]["display_panel"])
        self.appearance_button.setFixedSize(84, 28)
        self.appearance_button.setStyleSheet(self._modern_view_button_style())
        self.appearance_button.clicked.connect(self.open_appearance_dialog)
        self.sub_tabs_display_container = QWidget()
        sub_tabs_display_layout = QHBoxLayout(self.sub_tabs_display_container)
        sub_tabs_display_layout.setContentsMargins(0, 0, 0, 0)
        sub_tabs_display_layout.setSpacing(4)
        self.gradient_button = QPushButton(UI_LABELS["EN"]["gradient_button"])
        self.gradient_button.setCheckable(True)
        self.gradient_button.setEnabled(False)
        self.gradient_button.setFixedSize(75, 25)
        self.gradient_button.setStyleSheet(self._modern_view_button_style())
        self.gradient_button.clicked.connect(self.toggle_gradient_overlay)
        self.field_view_button = QPushButton("Field")
        self.field_view_button.setCheckable(True)
        self.field_view_button.setEnabled(False)
        self.field_view_button.setFixedSize(75, 25)
        self.field_view_button.setStyleSheet(self._modern_view_button_style())
        self.field_view_button.clicked.connect(self.toggle_field_view_overlay)
        self.matte_quick_button = QPushButton("Matte")
        self.matte_quick_button.setFixedSize(84, 25)
        self.matte_quick_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.matte_quick_slider.setRange(0, 100)
        self.matte_quick_slider.setValue(int(getattr(self, "matte_strength", 35)))
        self.matte_quick_slider.setFixedSize(95, 20)
        self.matte_quick_slider.valueChanged.connect(self.on_matte_strength_changed)
        self.matte_quick_value = QLabel(str(int(getattr(self, "matte_strength", 35))))
        self.matte_quick_value.setFixedWidth(25)
        self.matte_quick_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.matte_quick_value.setStyleSheet("font-size: 10px; color: #2F3A4A; border: none; background: transparent;")
        self.matte_quick_panel = QWidget()
        self.matte_quick_panel.setFixedSize(125, 25)
        matte_quick_panel_layout = QHBoxLayout(self.matte_quick_panel)
        matte_quick_panel_layout.setContentsMargins(0, 0, 0, 0)
        matte_quick_panel_layout.setSpacing(5)
        matte_quick_panel_layout.addWidget(self.matte_quick_slider)
        matte_quick_panel_layout.addWidget(self.matte_quick_value)
        self.matte_quick_panel.hide()
        self.matte_quick_group = QWidget()
        self.matte_quick_group.setFixedSize(125, 25)
        matte_quick_layout = QVBoxLayout(self.matte_quick_group)
        matte_quick_layout.setContentsMargins(0, 0, 0, 0)
        matte_quick_layout.setSpacing(0)
        matte_quick_layout.addWidget(self.matte_quick_button, alignment=Qt.AlignmentFlag.AlignRight)
        matte_quick_layout.addWidget(self.matte_quick_panel, alignment=Qt.AlignmentFlag.AlignRight)
        self.matte_quick_button.clicked.connect(self._show_matte_quick_slider)
        matte_filter = _MatteQuickCloser(self.matte_quick_button, self.matte_quick_panel)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(matte_filter)
        self.matte_quick_filter = matte_filter
        sub_tabs_display_layout.addWidget(self.matte_quick_group, 0, Qt.AlignmentFlag.AlignRight)
        sub_tabs_display_layout.addWidget(self.appearance_button, 0, Qt.AlignmentFlag.AlignRight)
        self.section_button = QPushButton("Section")
        self.section_button.setCheckable(True)
        self.section_button.setFixedSize(75, 25)
        self.section_button.setStyleSheet(self._modern_view_button_style())
        self.section_button.clicked.connect(self._on_section_button_toggled)
        cam_col = QVBoxLayout()
        cam_col.setSpacing(5)
        cam_col.setContentsMargins(0, 0, 0, 0)

        self.view_group = QGroupBox("View")
        view_group_layout = QVBoxLayout(self.view_group)
        view_group_layout.setContentsMargins(5, 10, 5, 6)
        view_group_layout.setSpacing(3)
        view_group_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        rotate_wrap = QWidget()
        rotate_wrap.setFixedWidth(65)
        rotate_row = QHBoxLayout(rotate_wrap)
        rotate_row.setContentsMargins(0, 0, 0, 0)
        rotate_row.setSpacing(3)
        self.view_rotate_minus_btn = QPushButton("←")
        self.view_rotate_plus_btn = QPushButton("→")
        for btn, angle, tooltip in (
            (self.view_rotate_minus_btn, 90, "Rotate view left"),
            (self.view_rotate_plus_btn, -90, "Rotate view right"),
        ):
            btn.setFixedSize(30, 25)
            btn.setToolTip(tooltip)
            btn.setStyleSheet(
                self._modern_view_button_style()
                + "QPushButton { font-size: 15px; font-weight: 900; padding: 0px; }"
            )
            btn.clicked.connect(lambda _checked=False, a=angle: self.rotate_camera_roll(a))
            rotate_row.addWidget(btn)
        view_group_layout.addWidget(rotate_wrap, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.view_buttons = {}
        for name in ["Front", "Side", "Top", "Iso"]:
            btn = _CameraViewButton(self, name)
            btn.setCheckable(True)
            btn.setFixedSize(65, 30)
            btn.setStyleSheet(self._modern_view_button_style())
            btn.clicked.connect(lambda _, v=name: self.set_camera_view(v))
            self.view_buttons[name] = btn
            view_group_layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.axes_group = QGroupBox("Axes")
        axes_layout = QGridLayout(self.axes_group)
        axes_layout.setContentsMargins(5, 11, 5, 8)
        axes_layout.setSpacing(3)
        self.axis_view_buttons = {}
        axis_button_style = (
            "QPushButton { background: #FFFFFF; color: #18212F; font-weight: 700; "
            "border-radius: 8px; border: 1px solid #CBD5E1; padding: 0px; "
            "font-size: 10px; text-align: center; }"
            "QPushButton:hover { background: #F8FAFC; border: 1px solid #94A3B8; }"
            "QPushButton:checked { background: #6C735B; color: #F8FAF6; border: 1px solid #565D48; }"
            "QPushButton:pressed { background: #EEF2F7; border: 1px solid #64748B; padding: 0px; }"
        )
        for row, (name, opposite_name) in enumerate([("X", "X'"), ("Y", "Y'"), ("Z", "Z'")]):
            for column, axis_name in enumerate([name, opposite_name]):
                btn = QPushButton(axis_name)
                btn.setCheckable(True)
                btn.setFixedSize(30, 25)
                btn.setStyleSheet(axis_button_style)
                btn.clicked.connect(lambda _, v=axis_name: self.set_camera_view(v))
                self.axis_view_buttons[axis_name] = btn
                axes_layout.addWidget(btn, row, column)

        _divider = QFrame()
        _divider.setFrameShape(QFrame.Shape.HLine)
        _divider.setFixedWidth(65)
        _divider.setStyleSheet("color: #D8E0EA; margin: 2px 4px;")
        view_group_layout.addWidget(_divider, alignment=Qt.AlignmentFlag.AlignHCenter)

        for label, slot, bg, hover in [
            ("Vedo", self.show_vedo, "#7A4020", "#9A5030"),
        ]:
            btn = QPushButton(label)
            btn.setFixedSize(65, 25)
            btn.setStyleSheet(
                "QPushButton { background: #3B5323; color: #EAE0C0; font-weight: 700; "
                "border-radius: 5px; border: 1px solid #2A3C18; padding: 0px; font-size: 11px; }"
                "QPushButton:hover { background: #4A6329; border: 1px solid #36501F; }"
                "QPushButton:pressed { background: #2A3C18; padding: 0px; }"
            )
            btn.clicked.connect(slot)
            view_group_layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.display_group = QGroupBox("Display")
        self._apply_display_group_style()
        display_layout = QVBoxLayout(self.display_group)
        display_layout.setContentsMargins(5, 10, 5, 6)
        display_layout.setSpacing(3)
        gradient_field_group = QWidget()
        gradient_field_layout = QVBoxLayout(gradient_field_group)
        gradient_field_layout.setContentsMargins(0, 0, 0, 0)
        gradient_field_layout.setSpacing(3)
        gradient_field_layout.addWidget(self.gradient_button, alignment=Qt.AlignmentFlag.AlignCenter)
        gradient_field_layout.addWidget(self.field_view_button, alignment=Qt.AlignmentFlag.AlignCenter)
        display_layout.addWidget(gradient_field_group, alignment=Qt.AlignmentFlag.AlignCenter)
        display_layout.addWidget(self.section_button, alignment=Qt.AlignmentFlag.AlignCenter)
        self._refresh_matte_controls()
        self.section_quick_panel = QWidget()
        self.section_quick_panel.setFixedWidth(96)
        self.section_quick_panel.setStyleSheet(
            "QWidget { background: #FFFFFF; border: 1px solid #D1D5DB; border-radius: 12px; }"
            "QLabel { color: #111827; font-size: 10pt; font-weight: 600; border: none; background: transparent; }"
        )
        quick_layout = QVBoxLayout(self.section_quick_panel)
        quick_layout.setContentsMargins(4, 3, 4, 4)
        quick_layout.setSpacing(3)
        quick_axis_row = QHBoxLayout()
        quick_axis_row.setContentsMargins(0, 0, 0, 0)
        quick_axis_row.setSpacing(3)
        self.section_quick_axis_buttons = {}
        for axis in ["X", "Y", "Z"]:
            btn = QPushButton(axis)
            btn.setCheckable(True)
            btn.setFixedSize(24, 24)
            btn.clicked.connect(lambda _checked=False, a=axis: self._set_section_axis(a))
            self.section_quick_axis_buttons[axis] = btn
            quick_axis_row.addWidget(btn)
        quick_layout.addLayout(quick_axis_row)
        quick_slider_row = QHBoxLayout()
        quick_slider_row.setContentsMargins(0, 0, 0, 0)
        quick_slider_row.setSpacing(2)
        self.section_quick_minus = QPushButton("-")
        self.section_quick_minus.setFixedSize(15, 15)
        self.section_quick_minus.clicked.connect(lambda: self._nudge_section_position(-5))
        self.section_quick_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.section_quick_slider.setRange(-100, 100)
        self.section_quick_slider.setValue(self.section_position)
        self.section_quick_slider.setFixedHeight(12)
        self.section_quick_slider.setStyleSheet(
            "QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: #D9E2EC; }"
            "QSlider::sub-page:horizontal { border-radius: 2px; background: #3B82F6; }"
            "QSlider::handle:horizontal { width: 12px; height: 12px; margin: -4px 0; "
            "border-radius: 6px; background: #FFFFFF; border: 1px solid #90A4BE; }"
            "QSlider::handle:horizontal:hover { background: #FFFFFF; border: 1px solid #64748B; }"
        )
        self.section_quick_slider.valueChanged.connect(self._on_section_slider_changed)
        self.section_quick_plus = QPushButton("+")
        self.section_quick_plus.setFixedSize(15, 15)
        self.section_quick_plus.clicked.connect(lambda: self._nudge_section_position(5))
        quick_slider_row.addWidget(self.section_quick_minus)
        quick_slider_row.addWidget(self.section_quick_slider, 1)
        quick_slider_row.addWidget(self.section_quick_plus)
        quick_layout.addLayout(quick_slider_row)
        self.section_quick_value_label = _EditablePercentLabel(0)
        self.section_quick_value_label.setFixedWidth(42)
        self.section_quick_value_label.valueSubmitted.connect(self._on_section_quick_value_submitted)
        quick_layout.addWidget(self.section_quick_value_label, 0, Qt.AlignmentFlag.AlignHCenter)
        # section_quick_panel is a floating overlay, not part of the layout.
        # Reparent to the main window so it can be positioned freely over the viewport
        # without shifting any other widget when it is shown or hidden.
        self.section_quick_panel.hide()
        display_layout.addWidget(self.section_quick_panel, alignment=Qt.AlignmentFlag.AlignCenter)
        viewer_row.addWidget(self.preview_container, stretch=1)
        cam_col.addWidget(self.export_btn, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.view_group, alignment=Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.axes_group, alignment=Qt.AlignmentFlag.AlignTop)
        cam_col.addWidget(self.display_group, alignment=Qt.AlignmentFlag.AlignTop)
        cam_col.addStretch(1)
        viewer_row.addLayout(cam_col)
        outer.addLayout(viewer_row, stretch=1)

        self.preview_hint = QLabel(UI_LABELS["EN"]["view_empty"])
        self.preview_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_hint.setStyleSheet(
            "background: rgba(245,245,245,0.92); border: 1px dashed #B0BAC8; "
            "padding: 9px; border-radius: 8px; color: #4A5670;"
        )
        outer.addWidget(self.preview_hint)

        self._build_appearance_dialog()
        self._build_theme_dialog()
        self.right_panel = panel
        QTimer.singleShot(150, self._initialize_preview_viewport)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if (
            getattr(self, "section_enabled", False)
            and getattr(self, "section_quick_panel", None) is not None
            and self.section_quick_panel.parentWidget() is self
        ):
            self._reposition_section_panel()
        self._schedule_layout_repaint()

    def _schedule_layout_repaint(self) -> None:
        timer = getattr(self, "_layout_repaint_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(45)
            timer.timeout.connect(self._force_layout_repaint)
            self._layout_repaint_timer = timer
        timer.start()

    def _force_layout_repaint(self) -> None:
        for widget in (
            self.centralWidget(),
            getattr(self, "header_frame", None),
            getattr(self, "main_tabs_frame", None),
            getattr(self, "sub_tabs_frame", None),
            getattr(self, "content_splitter", None),
            getattr(self, "left_panel", None),
            getattr(self, "right_panel", None),
        ):
            if widget is not None:
                widget.update()
                widget.repaint()
        preview = getattr(self, "preview_vtk_widget", None)
        if preview is not None:
            try:
                preview.GetRenderWindow().Render()
            except Exception:
                pass
            preview.update()

    def build_status_bar(self) -> None:
        frame = QFrame()
        frame.setObjectName("PanelFrame")
        frame.setStyleSheet(
            f"QFrame#PanelFrame {{ "
            f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            f"stop:0 #E2C86C, stop:1 #CCB050); "
            f"border: 1px solid #B89A40; border-radius: 8px; }}"
        )
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 5, 14, 5)
        self.status = QLabel(self.tr("ready"))
        self.status.setStyleSheet("font-weight: 600; color: #261E08; font-size: 12px;")
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        
        self.spinner = QProgressBar()
        self.spinner.setRange(0, 100)
        self.spinner.setValue(0)
        self.spinner.setFixedSize(120, 16)
        self.spinner.setTextVisible(True)
        self.spinner.setFormat("%p%")
        self.spinner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spinner.setStyleSheet(
            "QProgressBar { border: 1px solid #7FA67A; border-radius: 6px; background: rgba(255,255,255,0.6); color: #2B4721; font-weight: 800; font-size: 11px; }"
            "QProgressBar::chunk { background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #93C47D, stop:1 #A9D18E); border-radius: 5px; }"
        )
        self.spinner.hide()

        self._progress_timer = QTimer(self)
        self._progress_timer.timeout.connect(self._simulate_progress)

        layout.addWidget(self.status)
        layout.addStretch()
        layout.addWidget(self.spinner)
        self.main_layout.addWidget(frame)

    def _simulate_progress(self):
        val = self.spinner.value()
        if val < 95:
            # Gradually slow down as it approaches 95%
            step = max(1, (95 - val) // 10)
            self.spinner.setValue(val + step)
