from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QLocale, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMessageBox,
    QMenu,
    QPushButton,
    QSizePolicy,
    QScrollArea,
    QSplitter,
    QSpinBox,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidgetAction,
    QWidget,
)

from services.export_stl import export_binary_stl
from services.region_project import (
    DEFAULT_STRUCTURE_BY_FAMILY,
    RegionProject,
    create_project_from_stl_paths,
    generate_region_project,
    load_region_project,
    region_project_to_dict,
    save_region_project,
    SOLIDWORKS_BOUNDARY_PADDING_MM,
    solidworks_transfer_model,
    solidworks_transfer_project,
)
from ui_components.custom_widgets import _fit_combo_popup_width
from services.merge_methods import merge_method_options
from services.merge_methods import merge_method_by_display_name
from constants import (
    AUXETIC_ITEMS,
    C_BG_MAIN,
    C_BG_PANEL,
    C_BG_SOFT,
    C_BORDER,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    C_BTN_RED,
    EXPERIMENTAL_REFERENCE_SUFFIX,
    LATTICE_ITEMS,
    POROUS_ITEMS,
    TPMS_ITEMS,
)
from styles import get_global_stylesheet
from core.libraries import AUXETIC_FUNCTIONS, LATTICE_FUNCTIONS, TPMS_FUNCTIONS
from services.advanced_porous_generators import ADVANCED_POROUS_MODES


REGION_COLORS = [
    "#B7892F",
    "#7D8F45",
    "#B05F3C",
    "#5F7F73",
    "#A37A58",
    "#8A6F9E",
    "#C49A47",
    "#6F8A55",
]
REGION_ROW_TINTS = [
    "#FBF0D8",
    "#F0F4DC",
    "#F8E7DC",
    "#E6F0EC",
    "#F2E7DC",
    "#EEE8F4",
    "#F8EBCB",
    "#E8F0E0",
]
ALD_COMBO_WIDTH = 108
ALD_COMBO_HEIGHT = 28
REGION_TABLE_ROW_HEIGHT = 24
TABLE_FAMILY_WIDTH = 70
TABLE_STRUCTURE_WIDTH = 90
TABLE_CELL_WIDTH = 40
TABLE_DENSITY_WIDTH = 55
TABLE_MESH_WIDTH = 42
MERGE_METHOD_WIDTH = ALD_COMBO_WIDTH
MERGE_INPUT_WIDTH = 55
MERGE_CHOICE_WIDTH = 80
MERGE_PARAMS_PER_ROW = 5
REGION_OUTER_MARGIN = 10
REGION_PANEL_MARGIN = 10
REGION_INNER_GAP = 5
REGION_BTN_BLUE = C_BTN_BLUE
REGION_BTN_GREEN = C_BTN_GREEN
REGION_BTN_RED = C_BTN_RED
REGION_BTN_YELLOW = C_BTN_BEIGE
REGION_BTN_ORANGE = C_BTN_BEIGE
ALD_TEXT_PRIMARY = "#18212F"
ALD_TEXT_SECONDARY = "#5F6B7C"
ALD_TEXT_HEADING = "#0F172A"
ALD_FIELD_BG = "#FFFFFF"
ALD_FIELD_BORDER = "#B8C3D1"
ALD_FIELD_HOVER = "#909EB1"
ALD_FIELD_FOCUS = "#7F8B9D"
ALD_FIELD_DISABLED_BG = "#ECF1F7"
ALD_FIELD_DISABLED_TEXT = "#8B98A9"
ALD_POPUP_SELECTED = "#DEE4D6"
ALD_POPUP_HOVER = "#F1F4EE"


class _LightPopupComboBox(QComboBox):
    def showPopup(self) -> None:
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        menu.setMinimumWidth(max(self.width(), self.view().minimumWidth() if self.view() is not None else 0))
        menu.setStyleSheet(
            f"QMenu {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; "
            "border: 1px solid #D5DFEA; border-radius: 5px; padding: 4px; }}"
            f"QMenu::item {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; "
            "min-height: 25px; padding: 0px 10px; border-radius: 5px; }}"
            f"QMenu::item:selected {{ background: {ALD_POPUP_SELECTED}; color: {ALD_TEXT_HEADING}; }}"
            f"QMenu::item:checked {{ background: {ALD_POPUP_SELECTED}; color: {ALD_TEXT_HEADING}; }}"
            f"QMenu::item:disabled {{ background: {ALD_FIELD_BG}; color: {ALD_FIELD_DISABLED_TEXT}; }}"
        )
        palette = menu.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(ALD_FIELD_BG))
        palette.setColor(QPalette.ColorRole.Base, QColor(ALD_FIELD_BG))
        palette.setColor(QPalette.ColorRole.Text, QColor(ALD_TEXT_PRIMARY))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(ALD_TEXT_PRIMARY))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(ALD_POPUP_SELECTED))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ALD_TEXT_HEADING))
        menu.setPalette(palette)

        for index in range(self.count()):
            action = menu.addAction(self.itemText(index))
            action.setData(index)
            action.setCheckable(True)
            action.setChecked(index == self.currentIndex())
            model_index = self.model().index(index, 0)
            action.setEnabled(bool(self.model().flags(model_index) & Qt.ItemFlag.ItemIsEnabled))

        chosen = menu.exec(self.mapToGlobal(QPoint(0, self.height())))
        if chosen is not None and chosen.data() is not None:
            self.setCurrentIndex(int(chosen.data()))

    def _force_light_popup(self) -> None:
        view = self.view()
        if view is None:
            return
        popup = view.window()
        popup_style = RegionDesignerDialog._combo_popup_style() if "RegionDesignerDialog" in globals() else ""
        for widget in (popup, view, view.viewport()):
            try:
                widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                widget.setAutoFillBackground(True)
                widget.setStyleSheet(
                    popup_style
                    + f" QWidget {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; }}"
                    + f" QListView {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; }}"
                )
                palette = widget.palette()
                palette.setColor(QPalette.ColorRole.Window, QColor(ALD_FIELD_BG))
                palette.setColor(QPalette.ColorRole.Base, QColor(ALD_FIELD_BG))
                palette.setColor(QPalette.ColorRole.Text, QColor(ALD_TEXT_PRIMARY))
                palette.setColor(QPalette.ColorRole.WindowText, QColor(ALD_TEXT_PRIMARY))
                palette.setColor(QPalette.ColorRole.Highlight, QColor(ALD_POPUP_SELECTED))
                palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ALD_TEXT_HEADING))
                widget.setPalette(palette)
            except Exception:
                pass


def _structure_key(label: str) -> str:
    text = str(label or "").strip()
    if text.endswith(EXPERIMENTAL_REFERENCE_SUFFIX):
        text = text[: -len(EXPERIMENTAL_REFERENCE_SUFFIX)]
    return text


def _merged_structure_items(*groups) -> list[str]:
    items: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for item in group:
            key = _structure_key(item)
            if not key or key in seen:
                continue
            items.append(str(item))
            seen.add(key)
    return items


STRUCTURES_BY_FAMILY: dict[str, list[str]] = {
    "solid": ["Solid"],
    "tpms": _merged_structure_items(TPMS_ITEMS, TPMS_FUNCTIONS.keys()),
    "lattice": _merged_structure_items(LATTICE_ITEMS, LATTICE_FUNCTIONS.keys()),
    "porous": _merged_structure_items(POROUS_ITEMS, ADVANCED_POROUS_MODES),
    "auxetic": _merged_structure_items(AUXETIC_ITEMS, AUXETIC_FUNCTIONS.keys()),
}
FAMILY_LABELS = {
    "solid": "Solid",
    "tpms": "TPMS",
    "lattice": "LATTICE",
    "porous": "POROUS",
    "auxetic": "AUXETIC",
}


class RegionDesignerDialog(QDialog):
    def __init__(self, app_window, project_path: str | None = None):
        super().__init__(app_window)
        self.app_window = app_window
        self.project_path = project_path
        self.project = RegionProject()
        self.current_model = None
        self.preview_vtk_widget = None
        self.preview_plotter = None
        self.preview_mesh = None
        self.preview_meshes = []
        self.preview_axes_actor = None
        self.region_view_buttons: dict[str, QPushButton] = {}
        self.current_preview_view = "Iso"
        self.preview_section_enabled = False
        self.preview_section_axis = "Z"
        self.preview_section_position = 0
        self.preview_section_axis_buttons: dict[str, QPushButton] = {}
        self.region_controls: list[dict] = []
        self.merge_controls: list[dict] = []
        self.global_mesh_enabled = False
        app = QApplication.instance()
        source_font = app_window.font() if app_window is not None else app.font() if app is not None else None
        if source_font is not None:
            self.setFont(source_font)
        self.setWindowTitle("Region Designer")
        self.resize(1280, 740)
        self.setMinimumSize(980, 600)
        self._build_ui()
        if project_path:
            self.load_project(project_path)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(REGION_OUTER_MARGIN, REGION_OUTER_MARGIN, REGION_OUTER_MARGIN, REGION_OUTER_MARGIN)
        root.setSpacing(REGION_INNER_GAP)
        theme = getattr(self.app_window, "theme_colors", None) or {}
        bg_main = theme.get("bg_main", C_BG_MAIN)
        bg_soft = theme.get("bg_soft", C_BG_SOFT)
        bg_panel = theme.get("bg_panel", C_BG_PANEL)
        border = theme.get("border", C_BORDER)
        self.setStyleSheet(
            get_global_stylesheet(theme)
            + (
                f"QDialog {{ background: {bg_main}; }}"
                f"QFrame#RegionEditorPanel, QFrame#RegionPreviewFrame {{ background: {bg_panel}; "
                f"border: 1px solid {border}; border-radius: 16px; }}"
                f"QFrame#RegionActionPanel {{ background: {bg_soft}; "
                f"border: 1px solid {border}; border-radius: 16px; }}"
                "QLabel[role='region-title'] { color: #0F172A; font-size: 19px; "
                "font-weight: 700; letter-spacing: 0.2px; padding: 0px; }"
                "QLabel[role='subtle'] { color: #5F6B7C; font-size: 12px; padding: 0px; }"
                "QPushButton { padding: 0px; }"
                "QPushButton:pressed { padding: 0px; }"
                "QComboBox { padding: 0px; }"
                "QComboBox QAbstractItemView { padding: 0px; }"
                "QComboBox QAbstractItemView::item { padding: 0px; }"
            )
        )

        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        content_splitter.setChildrenCollapsible(False)
        content_splitter.setHandleWidth(5)

        editor_panel = QFrame()
        editor_panel.setObjectName("RegionEditorPanel")
        editor_panel.setMaximumWidth(520)
        editor_panel.setMinimumWidth(430)
        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(REGION_PANEL_MARGIN, REGION_PANEL_MARGIN, REGION_PANEL_MARGIN, REGION_PANEL_MARGIN)
        editor_layout.setSpacing(REGION_INNER_GAP)

        title = QLabel("Region Designer")
        title.setProperty("role", "region-title")
        editor_layout.addWidget(title)
        self.path_label = QLabel("No region project loaded")
        self.path_label.hide()

        project_actions = QGridLayout()
        project_actions.setContentsMargins(0, 0, 0, 0)
        project_actions.setHorizontalSpacing(REGION_INNER_GAP)
        project_actions.setVerticalSpacing(REGION_INNER_GAP)
        self.open_btn = self._button("Open", 90, REGION_BTN_BLUE)
        self.open_btn.clicked.connect(self.open_project)
        self.add_stl_btn = self._button("Import", 90, REGION_BTN_GREEN)
        self.add_stl_btn.clicked.connect(self.add_stl_regions)
        self.save_btn = self._button("Save", 80, REGION_BTN_YELLOW)
        self.save_btn.clicked.connect(self.save_project)
        project_actions.addWidget(self.open_btn, 0, 0)
        project_actions.addWidget(self.add_stl_btn, 0, 1)
        project_actions.addWidget(self.save_btn, 0, 2)
        editor_layout.addLayout(project_actions)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Region", "Family", "Structure", "Cell", "Density", "Mesh"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_region_context_menu)
        self.table.setMinimumHeight(160)
        self.table.setMaximumHeight(230)
        self.table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.table.horizontalHeader().setMinimumSectionSize(30)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.setStyleSheet(
            f"QTableWidget {{ background: {bg_panel}; color: {ALD_TEXT_PRIMARY}; gridline-color: {border}; "
            f"border: 1px solid {border}; font-size: 13px; selection-background-color: {ALD_POPUP_SELECTED}; "
            f"selection-color: {ALD_TEXT_HEADING}; }}"
            f"QHeaderView::section {{ background: {bg_soft}; color: {ALD_TEXT_PRIMARY}; padding: 0px; "
            f"border: 1px solid {border}; font-size: 13px; }}"
        )
        editor_layout.addWidget(self.table, 1)
        self.table.hide()

        self.region_stack_scroll = QScrollArea()
        self.region_stack_scroll.setWidgetResizable(True)
        self.region_stack_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.region_stack_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.region_stack_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.region_stack_widget = QWidget()
        self.region_stack_layout = QVBoxLayout(self.region_stack_widget)
        self.region_stack_layout.setContentsMargins(0, 0, 0, 0)
        self.region_stack_layout.setSpacing(REGION_INNER_GAP)
        self.region_stack_scroll.setWidget(self.region_stack_widget)
        editor_layout.addWidget(self.region_stack_scroll, 2)

        tolerance_bar = QWidget()
        tolerance_bar.setFixedHeight(30)
        tolerance_row = QHBoxLayout(tolerance_bar)
        tolerance_row.setContentsMargins(0, 0, 0, 0)
        tolerance_row.setSpacing(2)
        tolerance_label = QLabel("Contact Tol.")
        tolerance_label.setFixedHeight(20)
        tolerance_range = QLabel("0-1 mm")
        tolerance_range.setProperty("role", "subtle")
        tolerance_range.setFixedHeight(20)
        self.contact_tolerance_input = QDoubleSpinBox()
        self.contact_tolerance_input.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        self.contact_tolerance_input.setRange(0.0, 1.0)
        self.contact_tolerance_input.setDecimals(2)
        self.contact_tolerance_input.setSingleStep(0.01)
        self.contact_tolerance_input.setValue(SOLIDWORKS_BOUNDARY_PADDING_MM)
        self.contact_tolerance_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.contact_tolerance_input.setStyleSheet(self._spin_style())
        self.contact_tolerance_input.setFixedSize(60, 20)
        tolerance_tip = (
            "Temas eden CAD region'lari arasinda bosluk kalmamasi icin boundary'ye eklenen tolerans.\n"
            "0 daha keskin sinir, daha buyuk deger daha fazla overlap anlamina gelir."
        )
        tolerance_label.setToolTip(tolerance_tip)
        tolerance_range.setToolTip(tolerance_tip)
        self.contact_tolerance_input.setToolTip(tolerance_tip)
        tolerance_row.addWidget(tolerance_label)
        tolerance_row.addWidget(tolerance_range)
        tolerance_row.addWidget(self.contact_tolerance_input)
        tolerance_row.addStretch(1)
        self.mesh_value_panel = QWidget()
        self.mesh_value_panel.setFixedHeight(28)
        mesh_value_layout = QHBoxLayout(self.mesh_value_panel)
        mesh_value_layout.setContentsMargins(0, 0, 0, 0)
        mesh_value_layout.setSpacing(2)
        self.mesh_value_input = QSpinBox()
        self.mesh_value_input.setRange(1, 5000)
        self.mesh_value_input.setValue(48)
        self.mesh_value_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mesh_value_input.setStyleSheet(
            f"QSpinBox {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border: 1px solid {ALD_FIELD_BORDER}; "
            "border-radius: 4px; padding: 0px; font-size: 10pt; min-height: 20px; max-height: 20px; }}"
            f"QSpinBox:focus {{ background: #FCFDFF; border: 1px solid {ALD_FIELD_FOCUS}; }}"
            "QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: none; }"
        )
        self.mesh_value_input.setFixedSize(55, 20)
        self.mesh_value_input.valueChanged.connect(self._on_global_mesh_value_changed)
        self.mesh_value_input.setToolTip("Ortak mesh aktifken tum region mesh degerlerini belirler.")
        mesh_value_layout.addWidget(self.mesh_value_input)
        self.mesh_value_range = QLabel("1-5000")
        self.mesh_value_range.setProperty("role", "subtle")
        self.mesh_value_range.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.mesh_value_range.setFixedHeight(20)
        mesh_value_layout.addWidget(self.mesh_value_range)
        self.mesh_value_input.setEnabled(self.global_mesh_enabled)
        tolerance_row.addWidget(self.mesh_value_panel)
        self.mesh_btn = self._button("Mesh", 75, REGION_BTN_ORANGE)
        self.mesh_btn.setCheckable(True)
        self.mesh_btn.setChecked(self.global_mesh_enabled)
        self.mesh_btn.setStyleSheet(
            f"QPushButton {{ background: {REGION_BTN_ORANGE}; color: white; font-weight: 700; "
            "font-size: 12px; border-radius: 7px; padding: 0px; }}"
            "QPushButton:hover { border: 1.5px solid rgba(255,255,255,0.35); }"
            "QPushButton:pressed { padding: 0px; }"
            f"QPushButton:checked {{ background: {REGION_BTN_GREEN}; color: white; border: 1.5px solid rgba(255,255,255,0.35); }}"
            f"QPushButton:disabled {{ background: {ALD_FIELD_DISABLED_BG}; color: {ALD_FIELD_DISABLED_TEXT}; "
            "border: 1px solid #D5DFEA; }"
        )
        self.mesh_btn.setToolTip("Acilinca ayni mesh degerini tum region'lara uygular.")
        self.mesh_btn.toggled.connect(self._toggle_global_mesh)
        tolerance_row.addWidget(self.mesh_btn)
        editor_layout.addWidget(tolerance_bar)

        merge_group = QGroupBox("Merge")
        merge_layout = QVBoxLayout(merge_group)
        merge_layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
        merge_layout.setSpacing(REGION_INNER_GAP)
        self.merge_scroll = QScrollArea()
        self.merge_scroll.setWidgetResizable(True)
        self.merge_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.merge_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.merge_scroll_widget = QWidget()
        self.merge_scroll_layout = QVBoxLayout(self.merge_scroll_widget)
        self.merge_scroll_layout.setContentsMargins(0, 0, 0, 0)
        self.merge_scroll_layout.setSpacing(REGION_INNER_GAP)
        self.merge_scroll.setWidget(self.merge_scroll_widget)
        merge_layout.addWidget(self.merge_scroll)
        editor_layout.addWidget(merge_group, 2)
        merge_group.hide()

        action_panel = QFrame()
        action_panel.setObjectName("RegionActionPanel")
        action_panel_layout = QVBoxLayout(action_panel)
        action_panel_layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
        action_panel_layout.setSpacing(2)
        self.preview_btn = self._button("Preview", 75, REGION_BTN_BLUE)
        self.preview_btn.clicked.connect(lambda: self.generate(preview=True))
        self.final_btn = self._button("Generate", 95, REGION_BTN_GREEN)
        self.final_btn.clicked.connect(lambda: self.generate(preview=False))
        self.send_btn = self._button("ALD", 60, REGION_BTN_YELLOW)
        self.send_btn.clicked.connect(self.send_to_ald)
        self.send_btn.setEnabled(False)
        self.send_btn.setVisible(self.app_window is not None)
        self.send_sw_btn = self._button("Send SW", 85, REGION_BTN_GREEN)
        self.send_sw_btn.clicked.connect(self.send_to_solidworks)
        self.send_sw_btn.setEnabled(False)
        self.send_sw_btn.setVisible(False)
        self.export_btn = self._button("Export", 75, REGION_BTN_BLUE)
        self.export_btn.clicked.connect(self.export_stl)
        self.close_btn = self._button("Close", 70, REGION_BTN_RED)
        self.close_btn.clicked.connect(self.accept)
        self.action_buttons_widget = QWidget()
        action_layout = QHBoxLayout(self.action_buttons_widget)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(REGION_INNER_GAP)
        action_layout.addWidget(self.preview_btn)
        action_layout.addWidget(self.final_btn)
        action_layout.addWidget(self.send_sw_btn)
        action_layout.addWidget(self.export_btn)
        action_layout.addWidget(self.close_btn)
        action_layout.addWidget(self.send_btn)
        self.region_action_buttons = [
            self.preview_btn,
            self.final_btn,
            self.send_sw_btn,
            self.export_btn,
            self.close_btn,
        ]
        if self.send_btn.isVisible():
            self.region_action_buttons.append(self.send_btn)
        action_layout.addStretch(1)
        total_action_width = sum(button.width() for button in self.region_action_buttons)
        total_action_width += REGION_INNER_GAP * max(len(self.region_action_buttons) - 1, 0)
        self.action_buttons_widget.setFixedWidth(total_action_width)
        self.action_buttons_widget.setFixedHeight(28)

        action_scroll = QScrollArea()
        action_scroll.setWidgetResizable(False)
        action_scroll.setFrameShape(QFrame.Shape.NoFrame)
        action_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        action_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        action_scroll.setFixedHeight(38)
        action_scroll.setWidget(self.action_buttons_widget)
        action_panel_layout.addWidget(action_scroll)
        editor_layout.addWidget(action_panel)

        self.preview_frame = QFrame()
        self.preview_frame.setObjectName("RegionPreviewFrame")
        self.preview_frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.preview_layout = QVBoxLayout(self.preview_frame)
        self.preview_layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
        self.preview_layout.setSpacing(REGION_INNER_GAP)
        self.preview_camera_bar = QWidget(self.preview_frame)
        camera_layout = QHBoxLayout(self.preview_camera_bar)
        camera_layout.setContentsMargins(0, 0, 0, 0)
        camera_layout.setSpacing(REGION_INNER_GAP)
        for view_name in ("Front", "Side", "Top", "Iso"):
            view_button = QPushButton(view_name)
            view_button.setCheckable(True)
            view_button.setFixedSize(50, 30)
            view_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            view_button.setStyleSheet(
                "QPushButton { background: #FFFFFF; color: #243044; border: 1px solid #B8C3D1; "
                "border-radius: 6px; padding: 0px; font-weight: 700; font-size: 11px; }"
                "QPushButton:hover { border-color: #7F8B9D; }"
                "QPushButton:checked { background: #244F84; color: #FFFFFF; border-color: #244F84; }"
                "QPushButton:pressed { padding: 0px; }"
            )
            view_button.clicked.connect(lambda _checked=False, name=view_name: self.set_preview_camera_view(name))
            camera_layout.addWidget(view_button)
            self.region_view_buttons[view_name] = view_button
        self.section_cut_btn = QPushButton("Cut")
        self.section_cut_btn.setCheckable(True)
        self.section_cut_btn.setFixedSize(50, 30)
        self.section_cut_btn.setStyleSheet(
            f"QPushButton {{ background: {C_BG_SOFT}; color: {ALD_TEXT_PRIMARY}; font-weight: 700; "
            "font-size: 12px; border: 1px solid #C7D0DD; border-radius: 6px; padding: 0px; }}"
            f"QPushButton:checked {{ background: {REGION_BTN_BLUE}; color: white; border: 1px solid {REGION_BTN_BLUE}; }}"
            "QPushButton:pressed { padding: 0px; }"
        )
        self.section_cut_btn.toggled.connect(self._toggle_preview_section)
        camera_layout.addWidget(self.section_cut_btn)
        for axis in ("X", "Y", "Z"):
            axis_button = QPushButton(axis)
            axis_button.setCheckable(True)
            axis_button.setFixedSize(30, 30)
            axis_button.setStyleSheet(
                f"QPushButton {{ background: {C_BG_SOFT}; color: {ALD_TEXT_PRIMARY}; font-weight: 700; "
                "font-size: 12px; border: 1px solid #C7D0DD; border-radius: 6px; padding: 0px; }}"
                f"QPushButton:checked {{ background: {REGION_BTN_GREEN}; color: white; border: 1px solid {REGION_BTN_GREEN}; }}"
                "QPushButton:pressed { padding: 0px; }"
            )
            axis_button.clicked.connect(lambda _checked=False, value=axis: self._set_preview_section_axis(value))
            camera_layout.addWidget(axis_button)
            self.preview_section_axis_buttons[axis] = axis_button
        self.section_position_slider = QSlider(Qt.Orientation.Horizontal)
        self.section_position_slider.setRange(-100, 100)
        self.section_position_slider.setValue(self.preview_section_position)
        self.section_position_slider.setFixedSize(150, 30)
        self.section_position_slider.setEnabled(False)
        self.section_position_slider.valueChanged.connect(self._set_preview_section_position)
        camera_layout.addWidget(self.section_position_slider)
        camera_layout.addStretch(1)
        self.preview_layout.addWidget(self.preview_camera_bar, 0, Qt.AlignmentFlag.AlignLeft)
        self._sync_region_view_buttons(self.current_preview_view)
        self._sync_preview_section_controls()
        self.preview_hint = QLabel("Preview")
        self.preview_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_hint.setProperty("role", "subtle")
        self.preview_layout.addWidget(self.preview_hint, 1)

        content_splitter.addWidget(editor_panel)
        content_splitter.addWidget(self.preview_frame)
        content_splitter.setStretchFactor(0, 0)
        content_splitter.setStretchFactor(1, 1)
        content_splitter.setSizes([500, 780])
        root.addWidget(content_splitter, 1)

    @staticmethod
    def _button(text: str, width: int, color: str = "#FFFFFF") -> QPushButton:
        button = QPushButton(text)
        button.setFixedSize(width, 28)
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        button.setStyleSheet(
            f"QPushButton {{ background: {color}; color: white; font-weight: 700; "
            "font-size: 12px; border-radius: 7px; padding: 0px; }}"
            "QPushButton:hover { border: 1.5px solid rgba(255,255,255,0.35); }"
            "QPushButton:pressed { padding: 0px; }"
            f"QPushButton:disabled {{ background: {ALD_FIELD_DISABLED_BG}; color: {ALD_FIELD_DISABLED_TEXT}; "
            "border: 1px solid #D5DFEA; }"
            "QPushButton:checked { border: 1.5px solid rgba(255,255,255,0.35); }"
        )
        return button

    @staticmethod
    def _combo_style() -> str:
        arrow_path = (Path(__file__).resolve().parents[1] / "dropdown_chevron.xpm").as_posix()
        return (
            f"QComboBox {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; "
            f"border: 1px solid {ALD_FIELD_BORDER}; border-radius: 4px; "
            "padding: 0px; font-size: 10pt; "
            "min-height: 22px; max-height: 22px; }"
            "QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; "
            "width: 18px; border: none; background: transparent; }"
            f"QComboBox::down-arrow {{ image: url(\"{arrow_path}\"); border: 0px; "
            "width: 12px; height: 12px; margin-right: 4px; }}"
            f"QComboBox:hover {{ background: {ALD_FIELD_BG}; border: 1px solid {ALD_FIELD_HOVER}; }}"
            "QComboBox::drop-down:hover { background: transparent; }"
            f"QComboBox:focus {{ border: 1px solid {ALD_FIELD_FOCUS}; background: #FCFDFF; }}"
            f"QComboBox:disabled {{ background: {ALD_FIELD_DISABLED_BG}; color: {ALD_FIELD_DISABLED_TEXT}; "
            "border: 1px solid #D5DFEA; }}"
            "QComboBox:disabled::drop-down { background: transparent; }"
            f"QComboBox QAbstractItemView {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; "
            f"border: 1px solid #D5DFEA; border-radius: 4px; selection-background-color: {ALD_POPUP_SELECTED}; "
            f"selection-color: {ALD_TEXT_HEADING}; outline: 0px; padding: 0px; }}"
            "QComboBox QAbstractItemView::item { min-height: 24px; padding: 0px; "
            "border-radius: 8px; font-size: 10pt; }"
            f"QComboBox QAbstractItemView::item:hover {{ background: {ALD_POPUP_HOVER}; }}"
        )

    @staticmethod
    def _combo_popup_style() -> str:
        return (
            f"QAbstractItemView {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; "
            f"alternate-background-color: {ALD_FIELD_BG}; border: 1px solid #D5DFEA; "
            f"border-radius: 4px; selection-background-color: {ALD_POPUP_SELECTED}; "
            f"selection-color: {ALD_TEXT_HEADING}; outline: 0px; padding: 0px; }}"
            f"QListView {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; "
            f"alternate-background-color: {ALD_FIELD_BG}; border: 1px solid #D5DFEA; "
            f"selection-background-color: {ALD_POPUP_SELECTED}; selection-color: {ALD_TEXT_HEADING}; "
            "outline: 0px; padding: 0px; }}"
            "QAbstractItemView::item { min-height: 24px; padding: 0px; "
            f"background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; }}"
            "QListView::item { min-height: 24px; padding: 0px; "
            f"background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; }}"
            f"QAbstractItemView::item:hover {{ background: {ALD_POPUP_HOVER}; color: {ALD_TEXT_PRIMARY}; }}"
            f"QAbstractItemView::item:selected {{ background: {ALD_POPUP_SELECTED}; color: {ALD_TEXT_HEADING}; }}"
            f"QAbstractItemView::item:selected:hover {{ background: {ALD_POPUP_SELECTED}; color: {ALD_TEXT_HEADING}; }}"
            f"QListView::item:hover {{ background: {ALD_POPUP_HOVER}; color: {ALD_TEXT_PRIMARY}; }}"
            f"QListView::item:selected {{ background: {ALD_POPUP_SELECTED}; color: {ALD_TEXT_HEADING}; }}"
            f"QListView::item:selected:hover {{ background: {ALD_POPUP_SELECTED}; color: {ALD_TEXT_HEADING}; }}"
        )

    @staticmethod
    def _apply_ald_combo_style(combo: QComboBox, width: int = ALD_COMBO_WIDTH) -> None:
        popup_view = QListView(combo)
        popup_view.setUniformItemSizes(True)
        popup_view.setMouseTracking(True)
        popup_view.setAutoFillBackground(True)
        popup_view.viewport().setAutoFillBackground(True)
        popup_view.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        popup_view.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        combo.setView(popup_view)
        combo.setStyleSheet(RegionDesignerDialog._combo_style())
        view = combo.view()
        view.setStyleSheet(RegionDesignerDialog._combo_popup_style())
        view.viewport().setStyleSheet(f"background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY};")
        palette = view.palette()
        palette.setColor(QPalette.ColorRole.Base, QColor(ALD_FIELD_BG))
        palette.setColor(QPalette.ColorRole.Text, QColor(ALD_TEXT_PRIMARY))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(ALD_POPUP_SELECTED))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ALD_TEXT_HEADING))
        view.setPalette(palette)
        view.viewport().setPalette(palette)
        combo.setPalette(palette)
        RegionDesignerDialog._apply_combo_item_roles(combo)
        combo.setMinimumSize(width, ALD_COMBO_HEIGHT)
        combo.setMaximumSize(width, ALD_COMBO_HEIGHT)
        combo.setFixedSize(width, ALD_COMBO_HEIGHT)
        combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        _fit_combo_popup_width(combo)
        if isinstance(combo, _LightPopupComboBox):
            combo._force_light_popup()

    @staticmethod
    def _apply_combo_item_roles(combo: QComboBox) -> None:
        model = combo.model()
        if model is None:
            return
        fg = QBrush(QColor(ALD_TEXT_PRIMARY))
        bg = QBrush(QColor(ALD_FIELD_BG))
        for index in range(combo.count()):
            item = model.item(index) if hasattr(model, "item") else None
            if item is not None:
                item.setForeground(fg)
                item.setBackground(bg)
            else:
                model.setData(model.index(index, 0), fg, Qt.ItemDataRole.ForegroundRole)
                model.setData(model.index(index, 0), bg, Qt.ItemDataRole.BackgroundRole)

    @staticmethod
    def _spin_style() -> str:
        return (
            f"QDoubleSpinBox {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border: 1px solid {ALD_FIELD_BORDER}; "
            "border-radius: 4px; padding: 0px; font-size: 10pt; min-height: 20px; max-height: 20px; }"
            f"QDoubleSpinBox:focus {{ background: #FCFDFF; border: 1px solid {ALD_FIELD_FOCUS}; }}"
            "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; border: none; }"
        )

    @staticmethod
    def _short_method_name(display_name: str) -> str:
        mapping = {
            "Linear Interpolation (Lerp)": "Linear",
            "Hermite Interpolation / Smoothstep": "Smoothstep",
            "Polynomial Smooth Boolean / IQ Smooth Min": "IQ Smooth Min",
            "Threshold Grading": "Threshold",
            "Gaussian Local Transition": "Gaussian",
            "Periodic / Sinusoidal Transition": "Periodic",
            "R-Function Based Merge": "R-Function",
            "Boolean Union": "Union",
            "Boolean Intersection": "Intersection",
            "Boolean Difference": "Difference",
            "Masking / Spatial Partition": "Masking",
        }
        return mapping.get(display_name, display_name)

    def open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open Region Project", "", "Region Project (*.json)")
        if path:
            self.load_project(path)

    def add_stl_regions(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Import Region Geometry",
            "",
            "Mesh files (*.stl *.obj *.ply *.vtp *.3mf);;STL files (*.stl);;All files (*.*)",
        )
        if not paths:
            return
        added = create_project_from_stl_paths(paths, start_index=len(self.project.regions) + 1)
        self.project.regions.extend(added.regions)
        self.project.transitions.extend(added.transitions)
        self._populate_table()
        self._set_host_status(f"Imported {len(added.regions)} region(s) from {len(paths)} file(s).")

    def load_project(self, path: str) -> None:
        self.project = load_region_project(path)
        self.project_path = path
        self._populate_table()

    def save_project(self) -> None:
        self._sync_project_from_table()
        path = self.project_path
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "Save Region Project", "ald_region_project.json", "Region Project (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        save_region_project(self.project, path)
        self.project_path = path

    def _populate_table(self) -> None:
        self.table.setRowCount(0)
        if hasattr(self, "contact_tolerance_input"):
            self.contact_tolerance_input.blockSignals(True)
            self.contact_tolerance_input.setValue(float(getattr(self.project, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM)))
            self.contact_tolerance_input.blockSignals(False)
        for recipe in self.project.regions:
            row = self.table.rowCount()
            self.table.insertRow(row)
            row_tint = REGION_ROW_TINTS[row % len(REGION_ROW_TINTS)]
            self.table.setItem(row, 0, self._region_name_item(recipe.name, self._region_color(row)))

            family_combo = _LightPopupComboBox()
            for family_key, family_label in FAMILY_LABELS.items():
                family_combo.addItem(family_label, family_key)
            self._apply_ald_combo_style(family_combo, TABLE_FAMILY_WIDTH)
            family_index = family_combo.findData(recipe.family)
            family_combo.setCurrentIndex(family_index if family_index >= 0 else 0)
            structure_combo = _LightPopupComboBox()
            self._set_structure_items(structure_combo, recipe.family, recipe.structure)
            self._apply_ald_combo_style(structure_combo, TABLE_STRUCTURE_WIDTH)
            family_combo.currentIndexChanged.connect(
                lambda _idx, family_widget=family_combo, combo=structure_combo: self._set_structure_items(
                    combo,
                    family_widget.currentData() or family_widget.currentText().lower(),
                )
            )
            self.table.setCellWidget(row, 1, family_combo)
            self.table.setCellWidget(row, 2, structure_combo)

            self.table.setItem(row, 3, self._table_item(f"{recipe.cell:g}", "#FFFFFF", align_center=True))
            self.table.setItem(row, 4, self._table_item(f"{recipe.density:g}", "#FFFFFF", align_center=True))
            self.table.setItem(row, 5, self._table_item(str(recipe.mesh), "#FFFFFF", align_center=True))
            self.table.setRowHeight(row, REGION_TABLE_ROW_HEIGHT)
        self.table.setColumnWidth(0, 85)
        self.table.setColumnWidth(1, TABLE_FAMILY_WIDTH)
        self.table.setColumnWidth(2, TABLE_STRUCTURE_WIDTH)
        self.table.setColumnWidth(3, TABLE_CELL_WIDTH)
        self.table.setColumnWidth(4, TABLE_DENSITY_WIDTH)
        self.table.setColumnWidth(5, TABLE_MESH_WIDTH)
        self._apply_global_mesh_state()
        self._populate_region_stack()

    @staticmethod
    def _table_item(text: str, background: str, align_center: bool = False) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        font = item.font()
        font.setWeight(QFont.Weight.Normal)
        font.setPointSize(10)
        item.setFont(font)
        item.setBackground(QColor(background))
        if align_center:
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return item

    @staticmethod
    def _region_name_item(text: str, color: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        font = item.font()
        font.setWeight(QFont.Weight.Normal)
        font.setPointSize(10)
        item.setFont(font)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        bg = QColor(color)
        item.setBackground(bg)
        luminance = (0.2126 * bg.redF()) + (0.7152 * bg.greenF()) + (0.0722 * bg.blueF())
        item.setForeground(QColor(ALD_TEXT_PRIMARY if luminance > 0.62 else "#FFFFFF"))
        return item

    def _region_color(self, row: int) -> str:
        if 0 <= row < len(self.project.regions):
            color = (self.project.regions[row].color or "").strip()
            if QColor(color).isValid():
                return color
        return REGION_COLORS[row % len(REGION_COLORS)]

    def _show_region_context_menu(self, position) -> None:
        item = self.table.itemAt(position)
        if item is None or item.column() != 0:
            return
        row = item.row()
        if row < 0 or row >= len(self.project.regions):
            return

        menu = QMenu(self)
        palette_widget = QWidget(menu)
        palette_layout = QGridLayout(palette_widget)
        palette_layout.setContentsMargins(0, 0, 0, 0)
        palette_layout.setHorizontalSpacing(2)
        palette_layout.setVerticalSpacing(2)
        swatches = [
            "#B7892F", "#D1A34A", "#E2C96B", "#7D8F45",
            "#6F8A55", "#5F7F73", "#B05F3C", "#A37A58",
            "#8A6F9E", "#6C735B", "#9E3828", "#2A4D78",
        ]
        for index, color in enumerate(swatches):
            button = QPushButton("")
            button.setFixedSize(25, 25)
            button.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 1px solid {ALD_FIELD_BORDER}; "
                "border-radius: 4px; padding: 0px; }}"
                f"QPushButton:hover {{ border: 1px solid {ALD_FIELD_HOVER}; }}"
            )
            button.clicked.connect(lambda _checked=False, value=color, menu_ref=menu: self._set_region_color(row, value, menu_ref))
            palette_layout.addWidget(button, index // 4, index % 4)

        custom_button = QPushButton("Custom")
        custom_button.setFixedHeight(28)
        custom_button.setStyleSheet(
            f"QPushButton {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border-radius: 12px; "
            f"padding: 0px; border: 1px solid {ALD_FIELD_BORDER}; font-size: 13px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {ALD_FIELD_BG}; border: 1px solid {ALD_FIELD_HOVER}; }}"
            f"QPushButton:pressed {{ background: #E9EEF5; border: 1px solid {ALD_FIELD_HOVER}; }}"
        )
        custom_button.clicked.connect(lambda _checked=False, menu_ref=menu: self._pick_custom_region_color(row, menu_ref))
        palette_layout.addWidget(custom_button, 3, 0, 1, 4)

        action = QWidgetAction(menu)
        action.setDefaultWidget(palette_widget)
        menu.addAction(action)
        menu.exec(self.table.viewport().mapToGlobal(position))

    def _set_region_color(self, row: int, color: str, menu: QMenu | None = None) -> None:
        if row < 0 or row >= len(self.project.regions):
            return
        self.project.regions[row].color = color
        item = self.table.item(row, 0)
        if item is not None:
            replacement = self._region_name_item(item.text(), color)
            self.table.setItem(row, 0, replacement)
        if self.current_model is not None:
            self._render_model(self.current_model)
        if menu is not None:
            menu.close()

    def _pick_custom_region_color(self, row: int, menu: QMenu | None = None) -> None:
        current = QColor(self._region_color(row))
        color = QColorDialog.getColor(current, self, "Region Color")
        if color.isValid():
            self._set_region_color(row, color.name(), menu)

    def _first_region_mesh_value(self) -> int:
        for control in getattr(self, "region_controls", []):
            mesh_widget = control.get("mesh")
            if isinstance(mesh_widget, QDoubleSpinBox):
                return max(1, min(5000, int(mesh_widget.value())))
        if self.table.rowCount():
            return max(1, min(5000, int(self._float_item(0, 5, 48))))
        return 48

    def _toggle_global_mesh(self, checked: bool) -> None:
        self.global_mesh_enabled = bool(checked)
        if hasattr(self, "mesh_value_input"):
            self.mesh_value_input.setEnabled(self.global_mesh_enabled)
        if self.global_mesh_enabled and self.table.rowCount() and hasattr(self, "mesh_value_input"):
            value = self._first_region_mesh_value()
            self.mesh_value_input.blockSignals(True)
            self.mesh_value_input.setValue(max(1, min(5000, value)))
            self.mesh_value_input.blockSignals(False)
        self._apply_global_mesh_state()

    def _on_global_mesh_value_changed(self, value: int) -> None:
        if not self.global_mesh_enabled:
            return
        self._apply_global_mesh_state(str(int(value)))

    def _apply_global_mesh_state(self, shared_mesh: str | None = None) -> None:
        if not hasattr(self, "table"):
            return
        if shared_mesh is None:
            shared_mesh = str(int(self.mesh_value_input.value())) if hasattr(self, "mesh_value_input") else "48"
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 5)
            if item is None:
                continue
            if self.global_mesh_enabled:
                item.setText(shared_mesh)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setForeground(Qt.GlobalColor.darkGray)
            else:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                item.setForeground(Qt.GlobalColor.black)
        for control in getattr(self, "region_controls", []):
            mesh_widget = control.get("mesh")
            if isinstance(mesh_widget, QDoubleSpinBox):
                if self.global_mesh_enabled:
                    mesh_widget.setValue(float(shared_mesh))
                    mesh_widget.setEnabled(False)
                else:
                    mesh_widget.setEnabled(True)
            self._apply_region_solid_state(control)

    @staticmethod
    def _set_structure_items(combo: QComboBox, family: str, current: str | None = None) -> None:
        combo.blockSignals(True)
        combo.clear()
        items = STRUCTURES_BY_FAMILY.get(family, STRUCTURES_BY_FAMILY["tpms"])
        combo.addItems(items)
        RegionDesignerDialog._apply_combo_item_roles(combo)
        target = current or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Gyroid")
        target_index = combo.findText(target)
        if target_index < 0:
            target_key = _structure_key(target)
            target_index = next(
                (index for index, item in enumerate(items) if _structure_key(item) == target_key),
                -1,
            )
        combo.setCurrentIndex(target_index if target_index >= 0 else 0)
        combo.blockSignals(False)
        _fit_combo_popup_width(combo)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _populate_region_stack(self) -> None:
        if not hasattr(self, "region_stack_layout"):
            return
        self._clear_layout(self.region_stack_layout)
        self.region_controls = []
        self.merge_controls = []
        for index, recipe in enumerate(self.project.regions):
            self.region_stack_layout.addWidget(self._make_region_card(index, recipe))
            if index < len(self.project.transitions):
                transition = self.project.transitions[index]
                self.region_stack_layout.addWidget(self._make_merge_card(index, transition))
        if not self.project.regions:
            empty = QLabel("Add STL or import a CAD region project.")
            empty.setProperty("role", "subtle")
            self.region_stack_layout.addWidget(empty)
        self.region_stack_layout.addStretch(1)
        self._apply_global_mesh_state()

    def _make_region_card(self, index: int, recipe) -> QFrame:
        card = QFrame()
        card.setObjectName("RegionCard")
        card.setStyleSheet(
            f"QFrame#RegionCard {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 16px; }}"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
        layout.setSpacing(2)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(2)
        color = self._region_color(index)
        color_chip = QPushButton("")
        color_chip.setFixedSize(20, 20)
        color_chip.setStyleSheet(
            f"QPushButton {{ background: {color}; border: 1px solid {ALD_FIELD_BORDER}; border-radius: 4px; padding: 0px; }}"
        )
        color_chip.clicked.connect(lambda _checked=False, row=index: self._pick_custom_region_color(row))
        name = QLineEdit(recipe.name)
        name.setFixedHeight(22)
        name.setStyleSheet(
            f"QLineEdit {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border: 1px solid {ALD_FIELD_BORDER}; "
            "border-radius: 4px; padding: 0px; font-size: 10pt; }}"
        )
        title_row.addWidget(color_chip)
        title_row.addWidget(name, 1)
        layout.addLayout(title_row)

        selector_row = QHBoxLayout()
        selector_row.setContentsMargins(0, 0, 0, 0)
        selector_row.setSpacing(2)
        family_combo = _LightPopupComboBox()
        for family_key, family_label in FAMILY_LABELS.items():
            family_combo.addItem(family_label, family_key)
        self._apply_ald_combo_style(family_combo, TABLE_FAMILY_WIDTH)
        family_index = family_combo.findData(recipe.family)
        family_combo.setCurrentIndex(family_index if family_index >= 0 else 0)
        structure_combo = _LightPopupComboBox()
        self._set_structure_items(structure_combo, recipe.family, recipe.structure)
        self._apply_ald_combo_style(structure_combo, TABLE_STRUCTURE_WIDTH)
        selector_row.addWidget(family_combo)
        selector_row.addWidget(structure_combo)
        selector_row.addStretch(1)
        layout.addLayout(selector_row)

        basic_row = QHBoxLayout()
        basic_row.setContentsMargins(0, 0, 0, 0)
        basic_row.setSpacing(2)
        cell = self._region_spin("Cell", 0.01, 500.0, recipe.cell, decimals=2, width=55, tooltip="Unit cell size for this region.")
        density = self._region_spin("Density", 0.0, 100.0, recipe.density, decimals=1, width=55, tooltip="Target relative density percentage.")
        mesh = self._region_spin("Mesh", 1, 5000, recipe.mesh, decimals=0, width=50, tooltip="Sampling mesh density for this region.")
        for widget in (cell["box"], density["box"], mesh["box"]):
            basic_row.addWidget(widget)
        basic_row.addStretch(1)
        tolerance_input = None
        if index < len(self.project.transitions):
            transition = self.project.transitions[index]
            tolerance = self._region_spin(
                "Tol.",
                0.0,
                1.0,
                getattr(transition, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM),
                decimals=2,
                width=55,
                tooltip="Tolerance from this region to the next region. Values above 0.20 mm are saved but capped for boundary padding.",
            )
            tolerance["input"].setSingleStep(0.01)
            basic_row.addWidget(tolerance["box"])
            tolerance_input = tolerance["input"]
        layout.addLayout(basic_row)

        params_widget = QWidget()
        params_layout = QVBoxLayout(params_widget)
        params_layout.setContentsMargins(0, 0, 0, 0)
        params_layout.setSpacing(2)
        layout.addWidget(params_widget)

        control = {
            "recipe": recipe,
            "name": name,
            "family": family_combo,
            "structure": structure_combo,
            "cell": cell["input"],
            "density": density["input"],
            "mesh": mesh["input"],
            "tolerance": tolerance_input,
            "params_layout": params_layout,
            "params": {},
        }
        family_combo.currentIndexChanged.connect(
            lambda _idx, ctl=control: self._on_region_family_changed(ctl)
        )
        name.editingFinished.connect(self._update_merge_titles)
        self.region_controls.append(control)
        self._rebuild_region_parameters(control, recipe.parameters)
        self._apply_region_solid_state(control)
        return card

    def _on_region_family_changed(self, control: dict) -> None:
        family = control["family"].currentData() or control["family"].currentText().lower()
        self._set_structure_items(control["structure"], family)
        self._rebuild_region_parameters(control, {})
        self._apply_region_solid_state(control)

    def _rebuild_region_parameters(self, control: dict, saved: dict | None = None) -> None:
        layout = control["params_layout"]
        self._clear_layout(layout)
        control["params"] = {}
        saved = dict(saved or {})
        definitions = self._region_parameter_definitions(control["family"].currentData())
        if not definitions:
            return
        row_layout = None
        for index, definition in enumerate(definitions):
            if index % MERGE_PARAMS_PER_ROW == 0:
                if index > 0:
                    separator = QFrame()
                    separator.setFrameShape(QFrame.Shape.HLine)
                    separator.setFixedHeight(1)
                    separator.setStyleSheet(f"background: {C_BORDER}; border: none;")
                    layout.addWidget(separator)
                row_widget = QWidget()
                row_layout = QHBoxLayout(row_widget)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(2)
                row_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
                layout.addWidget(row_widget)
            if definition.get("kind") == "bool":
                param = self._region_bool(definition, bool(saved.get(definition["key"], definition["default"])))
            else:
                param = self._region_spin(
                    definition["label"],
                    definition["minimum"],
                    definition["maximum"],
                    saved.get(definition["key"], definition["default"]),
                    decimals=definition.get("decimals", 2),
                    width=definition.get("width", 55),
                    tooltip=definition.get("tooltip", ""),
                )
            if row_layout is not None:
                row_layout.addWidget(param["box"])
            control["params"][definition["key"]] = param["input"]

    def _apply_region_solid_state(self, control: dict) -> None:
        is_solid = (control["family"].currentData() or "").lower() == "solid"
        for key in ("cell", "density", "mesh"):
            widget = control.get(key)
            if isinstance(widget, QDoubleSpinBox):
                widget.setEnabled(not is_solid and not (key == "mesh" and self.global_mesh_enabled))
        structure = control.get("structure")
        if isinstance(structure, QComboBox):
            structure.setEnabled(not is_solid)

    @staticmethod
    def _region_parameter_definitions(family: str) -> list[dict]:
        if str(family).lower() != "porous":
            return []
        return [
            {"key": "seed_count", "label": "Seeds", "default": 24, "minimum": 4, "maximum": 500, "decimals": 0, "width": 50, "tooltip": "Number of porous seed points."},
            {"key": "random_seed", "label": "Seed ID", "default": 42, "minimum": 0, "maximum": 999999, "decimals": 0, "width": 65, "tooltip": "Random seed for repeatable porous patterns."},
            {"key": "foam_sigma", "label": "Sigma", "default": 1.6, "minimum": 0.1, "maximum": 10.0, "decimals": 2, "width": 55, "tooltip": "Smoothing scale for stochastic foam."},
            {"key": "weight_scale", "label": "Weight", "default": 0.35, "minimum": 0.0, "maximum": 2.0, "decimals": 2, "width": 55, "tooltip": "Weighted Voronoi influence strength."},
            {"key": "centroidal_iterations", "label": "Iter.", "default": 2, "minimum": 0, "maximum": 20, "decimals": 0, "width": 50, "tooltip": "Centroidal relaxation iterations."},
            {"key": "weighted_voronoi", "label": "Weighted", "default": True, "kind": "bool", "tooltip": "Enable weighted Voronoi behavior."},
            {"key": "centroidal_voronoi", "label": "Centroid", "default": True, "kind": "bool", "tooltip": "Enable centroidal Voronoi relaxation."},
        ]

    def _region_spin(self, label: str, minimum: float, maximum: float, value: float, *, decimals: int, width: int, tooltip: str) -> dict:
        box = QWidget()
        box.setFixedWidth(width)
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(1)
        name = QLabel(label)
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setFixedHeight(16)
        name.setToolTip(tooltip)
        rng = QLabel(f"{minimum:g}-{maximum:g}")
        rng.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rng.setProperty("role", "subtle")
        rng.setFixedHeight(12)
        rng.setToolTip(tooltip)
        spin = QDoubleSpinBox()
        spin.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        spin.setRange(float(minimum), float(maximum))
        spin.setDecimals(int(decimals))
        spin.setSingleStep(1.0 if decimals == 0 else 0.01)
        spin.setValue(float(value))
        spin.setFixedSize(width, 22)
        spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        spin.setStyleSheet(self._spin_style())
        spin.setToolTip(tooltip)
        box_layout.addWidget(name)
        box_layout.addWidget(rng)
        box_layout.addWidget(spin)
        return {"box": box, "input": spin}

    def _region_bool(self, definition: dict, value: bool) -> dict:
        box = QWidget()
        box.setFixedWidth(65)
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(1)
        label = QLabel(definition["label"])
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setFixedHeight(16)
        label.setToolTip(definition.get("tooltip", ""))
        rng = QLabel("off-on")
        rng.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rng.setProperty("role", "subtle")
        rng.setFixedHeight(12)
        combo = _LightPopupComboBox()
        combo.addItem("Off", False)
        combo.addItem("On", True)
        self._apply_ald_combo_style(combo, 65)
        combo.setCurrentIndex(1 if value else 0)
        combo.setToolTip(definition.get("tooltip", ""))
        box_layout.addWidget(label)
        box_layout.addWidget(rng)
        box_layout.addWidget(combo)
        return {"box": box, "input": combo}

    def _make_merge_card(self, index: int, transition) -> QFrame:
        card = QFrame()
        card.setObjectName("MergeCard")
        card.setStyleSheet(
            f"QFrame#MergeCard {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 16px; }}"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
        layout.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(2)
        title = QLabel(f"M{index + 1}: {transition.left}-{transition.right}")
        title_row.addWidget(title)
        method_combo = _LightPopupComboBox()
        for display_name in merge_method_options():
            method_combo.addItem(self._short_method_name(display_name), display_name)
        self._apply_ald_combo_style(method_combo, MERGE_METHOD_WIDTH)
        selected_index = method_combo.findData(transition.method)
        method_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
        title_row.addWidget(method_combo)
        layout.addLayout(title_row)
        desc = QLabel("")
        desc.setWordWrap(True)
        desc.setProperty("role", "subtle")
        layout.addWidget(desc)
        params_widget = QWidget()
        params_layout = QVBoxLayout(params_widget)
        params_layout.setContentsMargins(0, 0, 0, 0)
        params_layout.setSpacing(2)
        layout.addWidget(params_widget)
        merge_control = {
            "title": title,
            "method": method_combo,
            "params": {},
            "params_layout": params_layout,
            "description": desc,
            "transition": transition,
        }
        method_combo.currentIndexChanged.connect(lambda _idx, ctl=merge_control: self._rebuild_merge_parameters(ctl))
        self.merge_controls.append(merge_control)
        self._rebuild_merge_parameters(merge_control)
        return card

    def _update_merge_titles(self) -> None:
        names = []
        controls = getattr(self, "region_controls", [])
        for index, recipe in enumerate(self.project.regions):
            name = recipe.name
            if index < len(controls):
                widget = controls[index].get("name")
                if isinstance(widget, QLineEdit) and widget.text().strip():
                    name = widget.text().strip()
                    recipe.name = name
            names.append(name)
        for index, transition in enumerate(self.project.transitions):
            if index + 1 >= len(names):
                continue
            transition.left = names[index]
            transition.right = names[index + 1]
            if index < len(getattr(self, "merge_controls", [])):
                title = self.merge_controls[index].get("title")
                if isinstance(title, QLabel):
                    title.setText(f"M{index + 1}: {transition.left}-{transition.right}")

    def _populate_merge_controls(self) -> None:
        while self.merge_scroll_layout.count():
            item = self.merge_scroll_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.merge_controls = []

        if not self.project.transitions:
            empty = QLabel("Add at least two regions to edit merge settings.")
            empty.setProperty("role", "subtle")
            self.merge_scroll_layout.addWidget(empty)
            self.merge_scroll_layout.addStretch(1)
            return

        for index, transition in enumerate(self.project.transitions):
            card = QFrame()
            card.setObjectName("MergeCard")
            card.setStyleSheet(
                f"QFrame#MergeCard {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 16px; }}"
            )
            layout = QVBoxLayout(card)
            layout.setContentsMargins(REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP, REGION_INNER_GAP)
            layout.setSpacing(REGION_INNER_GAP)

            title_row = QHBoxLayout()
            title_row.setContentsMargins(0, 0, 0, 0)
            title_row.setSpacing(5)
            title = QLabel(f"M{index + 1}: {transition.left}-{transition.right}")
            title_row.addWidget(title)
            method_combo = _LightPopupComboBox()
            for display_name in merge_method_options():
                method_combo.addItem(self._short_method_name(display_name), display_name)
            self._apply_ald_combo_style(method_combo, MERGE_METHOD_WIDTH)
            selected_index = method_combo.findData(transition.method)
            method_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
            title_row.addWidget(method_combo, 1)
            layout.addLayout(title_row)

            desc = QLabel("")
            desc.setWordWrap(True)
            desc.setProperty("role", "subtle")
            layout.addWidget(desc)

            params_widget = QWidget()
            params_layout = QVBoxLayout(params_widget)
            params_layout.setContentsMargins(0, 0, 0, 0)
            params_layout.setSpacing(2)
            layout.addWidget(params_widget)

            merge_control = {
                "title": title,
                "method": method_combo,
                "params": {},
                "params_layout": params_layout,
                "description": desc,
                "transition": transition,
            }
            method_combo.currentIndexChanged.connect(lambda _idx, ctl=merge_control: self._rebuild_merge_parameters(ctl))
            self.merge_controls.append(merge_control)
            self.merge_scroll_layout.addWidget(card)
            self._rebuild_merge_parameters(merge_control)

        self.merge_scroll_layout.addStretch(1)

    def _rebuild_merge_parameters(self, control: dict) -> None:
        layout = control["params_layout"]
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        control["params"] = {}

        transition = control["transition"]
        display_name = control["method"].currentData() or control["method"].currentText()
        method = merge_method_by_display_name(display_name)
        control["description"].setText(method.short_description)
        saved = dict(getattr(transition, "parameters", {}) or {})

        definitions = method.parameter_definitions()
        if not definitions:
            label = QLabel("No numeric parameters for this boolean merge.")
            label.setProperty("role", "subtle")
            layout.addWidget(label, 0, 0, 1, 2)
            return

        row_layout = None
        for index, parameter in enumerate(definitions):
            if index % MERGE_PARAMS_PER_ROW == 0:
                if index > 0:
                    separator = QFrame()
                    separator.setFrameShape(QFrame.Shape.HLine)
                    separator.setFixedHeight(1)
                    separator.setStyleSheet(f"background: {C_BORDER}; border: none;")
                    layout.addWidget(separator)
                row_widget = QWidget()
                row_layout = QHBoxLayout(row_widget)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(2)
                row_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
                layout.addWidget(row_widget)
            param_box = QWidget()
            param_box.setFixedWidth(MERGE_CHOICE_WIDTH if parameter.kind == "choice" else MERGE_INPUT_WIDTH)
            param_box.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            param_layout = QVBoxLayout(param_box)
            param_layout.setContentsMargins(0, 0, 0, 0)
            param_layout.setSpacing(1)
            tooltip = self._parameter_tooltip(parameter)

            label = QLabel(self._compact_param_label(parameter.key, parameter.label))
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setFixedHeight(16)
            label.setToolTip(tooltip)
            param_layout.addWidget(label)

            range_label = QLabel(self._parameter_range_text(parameter))
            range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            range_label.setProperty("role", "subtle")
            range_label.setFixedHeight(12)
            range_label.setToolTip(tooltip)
            param_layout.addWidget(range_label)

            value = saved.get(parameter.key, parameter.default)
            if parameter.kind == "choice":
                widget = _LightPopupComboBox()
                widget.addItems(list(parameter.options))
                widget.setCurrentText(str(value))
                self._apply_ald_combo_style(widget, MERGE_CHOICE_WIDTH)
            else:
                widget = QDoubleSpinBox()
                widget.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
                widget.setStyleSheet(self._spin_style())
                widget.setFixedWidth(MERGE_INPUT_WIDTH)
                widget.setDecimals(0 if parameter.kind == "int" else min(max(int(parameter.decimals), 0), 2))
                widget.setRange(
                    float(parameter.minimum if parameter.minimum is not None else -9999.0),
                    float(parameter.maximum if parameter.maximum is not None else 9999.0),
                )
                step = 1.0 if parameter.kind == "int" else 0.01
                if parameter.maximum is not None and parameter.minimum is not None:
                    span = abs(float(parameter.maximum) - float(parameter.minimum))
                    step = max(0.001, span / 100.0)
                widget.setSingleStep(step)
                widget.setValue(float(value))
            widget.setToolTip(tooltip)
            widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            if not isinstance(widget, QComboBox):
                widget.setMinimumHeight(22)
                widget.setMaximumHeight(22)
            param_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
            if parameter.unit:
                unit = QLabel(parameter.unit)
                unit.setAlignment(Qt.AlignmentFlag.AlignCenter)
                unit.setProperty("role", "subtle")
                unit.setFixedHeight(12)
                unit.setToolTip(tooltip)
                param_layout.addWidget(unit)
            else:
                spacer = QLabel("")
                spacer.setFixedHeight(12)
                param_layout.addWidget(spacer)
            if row_layout is not None:
                row_layout.addWidget(param_box)
            control["params"][parameter.key] = widget

    @staticmethod
    def _parameter_tooltip(parameter) -> str:
        descriptions = {
            "blend_width": "Geçiş bölgesinin genişliğini ayarlar. Büyük değer iki yapı arasındaki karışımı daha uzun ve yumuşak yapar.",
            "center_shift": "Geçiş merkezini sol veya sağ bölgeye kaydırır. Negatif değer geçişi ilk region tarafına, pozitif değer ikinci region tarafına taşır.",
            "profile_power": "Geçiş eğrisinin sertliğini ayarlar. Büyük değer geçiş profilini daha belirgin hale getirir.",
            "smoothness": "Boolean merge yumuşaklığını ayarlar. Büyük değer kesişim bölgesini daha yumuşak yapar.",
            "blend_strength": "Karışım etkisinin gücünü ayarlar. 0 etkiyi azaltır, 1 tam geçiş uygular.",
            "center_x": "Lokal geçiş merkezinin X konumunu normalize eksende belirler.",
            "center_y": "Lokal geçiş merkezinin Y konumunu normalize eksende belirler.",
            "center_z": "Lokal geçiş merkezinin Z konumunu normalize eksende belirler.",
            "sigma": "Lokal geçişin yayılımını ayarlar. Büyük değer etki alanını genişletir.",
            "strength": "Lokal geçişin toplam etkisini ayarlar.",
            "anisotropy_x": "Lokal geçiş yayılımını X yönünde ölçekler.",
            "anisotropy_y": "Lokal geçiş yayılımını Y yönünde ölçekler.",
            "anisotropy_z": "Lokal geçiş yayılımını Z yönünde ölçekler.",
            "periods": "Geçiş bölgesindeki dalga tekrar sayısını ayarlar.",
            "amplitude": "Periyodik geçiş dalgasının genliğini ayarlar.",
            "threshold": "Grading veya boolean eşik değerini ayarlar.",
            "start_scale": "Geçiş başlangıcındaki ölçek/density etkisini ayarlar.",
            "end_scale": "Geçiş sonundaki ölçek/density etkisini ayarlar.",
        }
        details = descriptions.get(parameter.key, parameter.tooltip or "")
        range_text = RegionDesignerDialog._parameter_range_text(parameter)
        pieces = [parameter.label]
        if range_text:
            pieces.append(f"Aralık: {range_text}")
        if details:
            pieces.append(details)
        return "\n".join(pieces)

    @staticmethod
    def _parameter_range_text(parameter) -> str:
        if parameter.kind == "choice":
            return ""
        minimum = getattr(parameter, "minimum", None)
        maximum = getattr(parameter, "maximum", None)
        if minimum is None and maximum is None:
            return ""
        left = "-inf" if minimum is None else RegionDesignerDialog._format_bound(minimum)
        right = "inf" if maximum is None else RegionDesignerDialog._format_bound(maximum)
        return f"{left}-{right}"

    @staticmethod
    def _format_bound(value) -> str:
        try:
            numeric = float(value)
        except Exception:
            return str(value)
        if numeric.is_integer():
            return str(int(numeric))
        return f"{numeric:g}"

    @staticmethod
    def _compact_param_label(key: str, label: str) -> str:
        mapping = {
            "blend_width": "Blend W.",
            "center_shift": "Shift",
            "profile_power": "Profile",
            "smoothness": "Smooth",
            "blend_strength": "Strength",
            "grading_width": "Grade W.",
            "start_scale": "Start",
            "end_scale": "End",
            "center_x": "Center X",
            "center_y": "Center Y",
            "center_z": "Center Z",
            "sigma": "Sigma",
            "smoothing_k": "S. Fact.",
            "operator_type": "Operator",
            "sharpness": "Sharp.",
            "boundary_emphasis": "B.Emph.",
            "anisotropy_x": "Aniso X",
            "anisotropy_y": "Aniso Y",
            "anisotropy_z": "Aniso Z",
        }
        return mapping.get(key, label)

    def _sync_project_from_table(self) -> None:
        if hasattr(self, "contact_tolerance_input"):
            self.project.contact_tolerance = float(self.contact_tolerance_input.value())
        if self.global_mesh_enabled:
            self._apply_global_mesh_state()
        shared_mesh = int(self.mesh_value_input.value()) if self.global_mesh_enabled and hasattr(self, "mesh_value_input") else None
        if getattr(self, "region_controls", None):
            for row, recipe in enumerate(self.project.regions):
                if row >= len(self.region_controls):
                    continue
                control = self.region_controls[row]
                recipe.name = control["name"].text().strip() or recipe.name
                recipe.family = control["family"].currentData() or control["family"].currentText().lower()
                recipe.structure = control["structure"].currentData() or control["structure"].currentText()
                if recipe.family == "solid":
                    recipe.structure = "Solid"
                recipe.cell = float(control["cell"].value())
                recipe.density = float(control["density"].value())
                recipe.mesh = int(shared_mesh if shared_mesh is not None else control["mesh"].value())
                parameters = {}
                for key, widget in control.get("params", {}).items():
                    if isinstance(widget, QComboBox):
                        parameters[key] = widget.currentData()
                    elif isinstance(widget, QDoubleSpinBox):
                        value = widget.value()
                        parameters[key] = int(round(value)) if widget.decimals() == 0 else float(value)
                recipe.parameters = parameters
        else:
            shared_mesh = int(self._float_item(0, 5, 48)) if self.global_mesh_enabled and self.project.regions else None
            for row, recipe in enumerate(self.project.regions):
                recipe.name = self._item_text(row, 0, recipe.name)
                recipe.family = self._combo_text(row, 1, recipe.family)
                recipe.structure = self._combo_text(row, 2, recipe.structure)
                if str(recipe.family).lower() == "solid":
                    recipe.structure = "Solid"
                recipe.cell = self._float_item(row, 3, recipe.cell)
                recipe.density = self._float_item(row, 4, recipe.density)
                recipe.mesh = shared_mesh if shared_mesh is not None else int(self._float_item(row, 5, recipe.mesh))

        self._update_merge_titles()
        for index, transition in enumerate(self.project.transitions):
            control = self.merge_controls[index] if index < len(self.merge_controls) else {}
            method_widget = control.get("method")
            if method_widget is not None:
                transition.method = method_widget.currentData() or method_widget.currentText()
            parameters = {}
            for key, widget in control.get("params", {}).items():
                if isinstance(widget, QComboBox):
                    parameters[key] = widget.currentText()
                elif isinstance(widget, QDoubleSpinBox):
                    parameters[key] = widget.value()
            transition.parameters = parameters
            if "blend_width" in parameters:
                transition.width = float(parameters["blend_width"])
            if "center_shift" in parameters:
                transition.center_shift = float(parameters["center_shift"])
            if "profile_power" in parameters:
                transition.profile_power = float(parameters["profile_power"])
            if "smoothness" in parameters:
                transition.strength = float(parameters["smoothness"])
            elif "blend_strength" in parameters:
                transition.strength = float(parameters["blend_strength"])
            region_control = self.region_controls[index] if index < len(getattr(self, "region_controls", [])) else {}
            tolerance_widget = region_control.get("tolerance") if isinstance(region_control, dict) else None
            transition.contact_tolerance = (
                float(tolerance_widget.value())
                if hasattr(tolerance_widget, "value")
                else float(getattr(transition, "contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM))
            )
        for index, recipe in enumerate(self.project.regions):
            recipe.contact_tolerance = (
                float(self.project.transitions[index].contact_tolerance)
                if index < len(self.project.transitions)
                else 0.0
            )

    def _item_text(self, row: int, col: int, fallback: str) -> str:
        item = self.table.item(row, col)
        return item.text().strip() if item and item.text().strip() else fallback

    def _combo_text(self, row: int, col: int, fallback: str) -> str:
        combo = self.table.cellWidget(row, col)
        if isinstance(combo, QComboBox):
            return combo.currentData() or combo.currentText()
        return fallback

    def _float_item(self, row: int, col: int, fallback: float) -> float:
        item = self.table.item(row, col)
        return self._safe_float(item.text() if item else "", fallback)

    @staticmethod
    def _safe_float(text: str, fallback: float) -> float:
        try:
            return float(str(text).replace(",", "."))
        except Exception:
            return float(fallback)

    def generate(self, preview: bool) -> None:
        try:
            self.preview_btn.setEnabled(False)
            self.final_btn.setEnabled(False)
            self.preview_hint.setText("Generating...")
            self._sync_project_from_table()
            model = generate_region_project(self.project, preview=preview)
            self.current_model = model
            self._render_model(model)
            if False:
                preview_path = ""
                export_binary_stl(preview_path, model.vertices, model.faces, solid_name="ALD Preview")
                try:
                    pass
                except Exception as sw_exc:
                    QMessageBox.warning(
                        self,
                        "Region Designer",
                        "Preview üretildi, fakat SolidWorks canlı önizlemesine gönderilemedi.\n\n"
                        f"Ayrıntı: {sw_exc}\n\n"
                        "Log: C:\\ALD\\python_live_log.txt",
                    )
            self.send_btn.setEnabled(True)
            status = (
                f"Region Designer {'preview' if preview else 'final'} | "
                f"{len(model.vertices)} vertices | {len(model.faces)} faces"
            )
            self.preview_hint.setText(status)
            self._set_host_status(status)
        except Exception as exc:
            self.preview_hint.setText("Preview failed")
            QMessageBox.critical(self, "Region Designer", str(exc))
        finally:
            self.preview_btn.setEnabled(True)
            self.final_btn.setEnabled(True)

    def _ensure_preview_viewport(self) -> None:
        if self.preview_vtk_widget is not None:
            return
        import vedo
        import vtk
        from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

        self.preview_hint.hide()
        self.preview_vtk_widget = QVTKRenderWindowInteractor(self.preview_frame)
        self.preview_layout.addWidget(self.preview_vtk_widget, 1)
        self.preview_plotter = vedo.Plotter(qt_widget=self.preview_vtk_widget, bg="white", interactive=False)
        try:
            interactor = self.preview_vtk_widget.GetRenderWindow().GetInteractor()
            interactor.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
            interactor.Initialize()
        except Exception:
            pass

    def _sync_region_view_buttons(self, view_name: str) -> None:
        self.current_preview_view = view_name
        for name, button in self.region_view_buttons.items():
            button.blockSignals(True)
            button.setChecked(name == view_name)
            button.blockSignals(False)

    def _sync_preview_section_controls(self) -> None:
        if hasattr(self, "section_cut_btn"):
            self.section_cut_btn.blockSignals(True)
            self.section_cut_btn.setChecked(self.preview_section_enabled)
            self.section_cut_btn.blockSignals(False)
        if hasattr(self, "section_position_slider"):
            self.section_position_slider.blockSignals(True)
            self.section_position_slider.setValue(int(self.preview_section_position))
            self.section_position_slider.setEnabled(self.preview_section_enabled)
            self.section_position_slider.blockSignals(False)
        for axis, button in getattr(self, "preview_section_axis_buttons", {}).items():
            button.blockSignals(True)
            button.setChecked(axis == self.preview_section_axis)
            button.setEnabled(self.preview_section_enabled)
            button.blockSignals(False)

    def _toggle_preview_section(self, checked: bool) -> None:
        self.preview_section_enabled = bool(checked)
        self._sync_preview_section_controls()
        if self.current_model is not None:
            self._render_model(self.current_model)

    def _set_preview_section_axis(self, axis: str) -> None:
        if axis not in {"X", "Y", "Z"}:
            return
        self.preview_section_axis = axis
        self._sync_preview_section_controls()
        if self.preview_section_enabled and self.current_model is not None:
            self._render_model(self.current_model)

    def _set_preview_section_position(self, value: int) -> None:
        self.preview_section_position = int(value)
        if self.preview_section_enabled and self.current_model is not None:
            self._render_model(self.current_model)

    def _preview_camera_bounds(self):
        bounds_list = []
        for mesh in self.preview_meshes or ([self.preview_mesh] if self.preview_mesh is not None else []):
            bounds = None
            try:
                actor = getattr(mesh, "actor", None)
                if actor is not None:
                    bounds = actor.GetBounds()
            except Exception:
                bounds = None
            if bounds is None:
                try:
                    raw_bounds = mesh.bounds() if callable(getattr(mesh, "bounds", None)) else getattr(mesh, "bounds", None)
                    if raw_bounds is not None:
                        bounds = raw_bounds
                except Exception:
                    bounds = None
            if bounds is not None and len(bounds) == 6:
                bounds_list.append(tuple(float(value) for value in bounds))
        if not bounds_list:
            return None
        return (
            min(bounds[0] for bounds in bounds_list),
            max(bounds[1] for bounds in bounds_list),
            min(bounds[2] for bounds in bounds_list),
            max(bounds[3] for bounds in bounds_list),
            min(bounds[4] for bounds in bounds_list),
            max(bounds[5] for bounds in bounds_list),
        )

    @staticmethod
    def _make_numbered_axes(vedo, mesh):
        return vedo.Axes(
            mesh,
            xtitle="X",
            ytitle="Y",
            ztitle="Z",
            c="#20242A",
            number_of_divisions=5,
            digits=3,
            text_scale=1.35,
            axes_linewidth=2,
            grid_linewidth=1,
            xygrid=True,
            yzgrid=True,
            zxgrid=True,
            xygrid2=False,
            yzgrid2=False,
            zxgrid2=False,
            xyplane_color="#F7F7F7",
            yzplane_color="#FAFAFA",
            zxplane_color="#FAFAFA",
            xygrid_color="#C8CCD2",
            yzgrid_color="#D5D8DE",
            zxgrid_color="#D5D8DE",
            xyalpha=0.10,
            yzalpha=0.06,
            zxalpha=0.06,
            show_ticks=True,
            xminor_ticks=1,
            yminor_ticks=1,
            zminor_ticks=1,
            xtick_length=0.018,
            ytick_length=0.018,
            ztick_length=0.018,
            xlabel_size=0.022,
            ylabel_size=0.022,
            zlabel_size=0.022,
            xtitle_size=0.032,
            ytitle_size=0.032,
            ztitle_size=0.032,
            xlabel_color="#20242A",
            ylabel_color="#20242A",
            zlabel_color="#20242A",
            xtitle_color="#111827",
            ytitle_color="#111827",
            ztitle_color="#111827",
            xline_color="#BD2D2D",
            yline_color="#2D7A3E",
            zline_color="#285A9B",
            z_use_bounds=True,
            use_global=False,
        )

    def set_preview_camera_view(self, view_name: str) -> None:
        if self.preview_plotter is None:
            self._sync_region_view_buttons(view_name)
            return
        bounds = self._preview_camera_bounds()
        if bounds is None:
            self._sync_region_view_buttons(view_name)
            return
        xmin, xmax, ymin, ymax, zmin, zmax = bounds
        center = (
            (xmin + xmax) * 0.5,
            (ymin + ymax) * 0.5,
            (zmin + zmax) * 0.5,
        )
        span_x = max(xmax - xmin, 1.0)
        span_y = max(ymax - ymin, 1.0)
        span_z = max(zmax - zmin, 1.0)
        distance = max(span_x, span_y, span_z) * 2.8
        view_name = view_name if view_name in {"Front", "Side", "Top", "Iso"} else "Iso"
        self._sync_region_view_buttons(view_name)
        if view_name == "Front":
            position = (center[0], center[1] + distance, center[2])
            view_up = (0.0, 0.0, 1.0)
            scale = max(span_x, span_z) * 0.62
        elif view_name == "Side":
            position = (center[0] + distance, center[1], center[2])
            view_up = (0.0, 0.0, 1.0)
            scale = max(span_y, span_z) * 0.62
        elif view_name == "Top":
            position = (center[0], center[1], center[2] + distance)
            view_up = (0.0, -1.0, 0.0)
            scale = max(span_x, span_y) * 0.62
        else:
            position = (center[0] + distance, center[1] + distance, center[2] + distance)
            view_up = (0.0, 0.0, 1.0)
            scale = max(span_x, span_y, span_z) * 0.75
        try:
            camera = self.preview_plotter.renderer.GetActiveCamera()
            camera.SetFocalPoint(*center)
            camera.SetPosition(*position)
            camera.SetViewUp(*view_up)
            camera.ParallelProjectionOff()
            camera.SetWindowCenter(0.0, 0.0)
            self.preview_plotter.renderer.ResetCamera(*bounds)
            camera.Zoom(0.88)
            self.preview_plotter.renderer.ResetCameraClippingRange(*bounds)
            self.preview_plotter.render()
        except Exception:
            try:
                self.preview_plotter.renderer.ResetCameraClippingRange()
                self.preview_plotter.render()
            except Exception:
                pass

    def _render_model(self, model) -> None:
        self._ensure_preview_viewport()
        import numpy as np
        import vedo

        vertices = model.vertices
        faces = model.faces
        self.preview_plotter.clear()
        self.preview_mesh = None
        self.preview_meshes = []
        meshes = self._region_preview_meshes(vedo, np.asarray(vertices), np.asarray(faces), getattr(model, "overlay_info", None))
        self.preview_meshes = meshes
        for mesh in meshes:
            self.preview_plotter.add(mesh)
        try:
            self.preview_axes_actor = self._make_numbered_axes(vedo, meshes[0]) if meshes else None
            if self.preview_axes_actor is not None:
                self.preview_plotter.add(self.preview_axes_actor)
        except Exception:
            self.preview_axes_actor = None
        try:
            self.preview_plotter.show(resetcam=False)
        except Exception:
            self.preview_plotter.render()
        self.set_preview_camera_view(self.current_preview_view)

    def _region_preview_meshes(self, vedo, vertices, faces, overlay_info) -> list:
        if faces.size == 0:
            return []
        meshes = []
        if isinstance(overlay_info, dict) and overlay_info.get("mode") == "regions":
            for index, region in enumerate(overlay_info.get("regions", [])):
                start = int(region.get("start", 0))
                end = int(region.get("end", 0))
                region_vertices, region_faces = self._section_preview_geometry(vertices, faces[start:end])
                if len(region_faces):
                    meshes.append(self._make_preview_mesh(vedo, region_vertices, region_faces, self._region_color(index)))
        elif isinstance(overlay_info, dict) and overlay_info.get("mode") == "region_merge":
            axis_index = {"X": 0, "Y": 1, "Z": 2}.get(str(overlay_info.get("axis", "X")).upper(), 0)
            boundaries = [float(value) for value in overlay_info.get("boundaries", [])]
            centers = vertices[faces].mean(axis=1)[:, axis_index]
            low = float("-inf")
            for index, high in enumerate([*boundaries, float("inf")]):
                mask = (centers >= low) & (centers <= high if index == len(boundaries) else centers < high)
                region_vertices, region_faces = self._section_preview_geometry(vertices, faces[mask])
                if len(region_faces):
                    meshes.append(self._make_preview_mesh(vedo, region_vertices, region_faces, self._region_color(index)))
                low = high
        if not meshes:
            display_vertices, display_faces = self._section_preview_geometry(vertices, faces)
            if len(display_faces):
                meshes.append(self._make_preview_mesh(vedo, display_vertices, display_faces, self._region_color(0)))
        self.preview_mesh = meshes[0] if meshes else None
        return meshes

    def _section_preview_geometry(self, vertices, faces):
        if not self.preview_section_enabled or faces.size == 0:
            return vertices, faces
        try:
            import numpy as np
            import pyvista as pv

            axis_index = {"X": 0, "Y": 1, "Z": 2}.get(self.preview_section_axis, 2)
            mins = np.min(vertices, axis=0)
            maxs = np.max(vertices, axis=0)
            center = (mins + maxs) * 0.5
            half_span = max(float(maxs[axis_index] - mins[axis_index]) * 0.5, 1e-6)
            origin = center.astype(float)
            origin[axis_index] = float(center[axis_index] + half_span * (self.preview_section_position / 100.0))
            normal = [0.0, 0.0, 0.0]
            normal[axis_index] = 1.0
            pv_faces = np.column_stack([np.full(len(faces), 3, dtype=np.int32), faces.astype(np.int32)]).ravel()
            clipped = pv.PolyData(np.asarray(vertices, dtype=np.float32), pv_faces).clip(
                normal=normal,
                origin=tuple(float(value) for value in origin),
                invert=False,
            ).triangulate()
            if clipped.n_cells == 0 or clipped.n_points == 0:
                return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
            clipped_faces = np.asarray(clipped.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
            return np.asarray(clipped.points, dtype=np.float32), clipped_faces
        except Exception:
            return vertices, faces

    @staticmethod
    def _make_preview_mesh(vedo, vertices, faces, color: str):
        mesh = vedo.Mesh([vertices, faces], c=color, alpha=1.0)
        try:
            prop = mesh.actor.GetProperty()
            prop.SetInterpolationToPBR()
            prop.SetRoughness(0.58)
            prop.SetMetallic(0.03)
        except Exception:
            pass
        return mesh

    def send_to_ald(self) -> None:
        if self.current_model is None or self.app_window is None:
            return
        self.app_window.current_model = self.current_model
        self.app_window._render_current_model("Region Designer", preview=True)
        self._set_host_status("Region Designer model sent to ALD viewport.")

    def send_to_solidworks(self) -> None:
        try:
            self._sync_project_from_table()
            output = self.project.output
            if not output:
                output = str(Path(self.project_path or ".").with_name("solidworks_region_output.stl"))
                self.project.output = output
            transfer_project = solidworks_transfer_project(self.project)
            model = generate_region_project(transfer_project, preview=False)
            model = solidworks_transfer_model(model)
            self._align_model_to_solidworks_selection(model)
            export_binary_stl(output, model.vertices, model.faces, solid_name="ALD Region Designer SW Transfer")
            if self.project_path:
                save_region_project(self.project, self.project_path)
            self._set_host_status(
                f"Region STL ready for SolidWorks: {len(model.faces)} faces | {output}"
            )
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Region Designer", str(exc))

    def _align_model_to_solidworks_selection(self, model) -> None:
        solidworks = self.project.solidworks if isinstance(self.project.solidworks, dict) else {}
        selected_box = solidworks.get("selected_box") if solidworks else None
        if not isinstance(selected_box, list) or len(selected_box) < 6:
            return
        try:
            import numpy as np

            vertices = np.asarray(model.vertices, dtype=np.float32)
            if vertices.size == 0:
                return
            target_min = np.asarray(selected_box[:3], dtype=np.float32)
            current_min = np.min(vertices, axis=0)
            delta = target_min - current_min
            model.vertices = (vertices + delta).astype(np.float32, copy=False)
        except Exception:
            return

    def export_stl(self) -> None:
        try:
            self._sync_project_from_table()
            output = self.project.output or "ald_region_lattice.stl"
            path, _ = QFileDialog.getSaveFileName(self, "Export Region STL", output, "STL files (*.stl)")
            if not path:
                return
            if not path.lower().endswith(".stl"):
                path += ".stl"
            model = generate_region_project(self.project, preview=False)
            export_binary_stl(path, model.vertices, model.faces, solid_name="ALD Region Designer")
            self.project.output = str(Path(path))
            self._set_host_status(f"Region STL exported: {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Region Designer", str(exc))

    def _set_host_status(self, text: str) -> None:
        status = getattr(self.app_window, "status", None)
        if status is not None:
            status.setText(text)

    def closeEvent(self, event) -> None:
        try:
            if self.preview_plotter is not None:
                self.preview_plotter.close()
        except Exception:
            pass
        super().closeEvent(event)
