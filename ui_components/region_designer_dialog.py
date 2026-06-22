from __future__ import annotations


from PySide6.QtCore import QPoint, QLocale, Qt
from PySide6.QtGui import QBrush, QColor, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QListView,
    QMenu,
    QPushButton,
    QSizePolicy,
    QScrollArea,
    QSplitter,
    QSpinBox,
    QSlider,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)
from services.window_size_state import bind_window_size_state
from services.mesh_spacing import mesh_spacing_unit_items

from services.region_project import (
    RegionProject,
    SOLIDWORKS_BOUNDARY_PADDING_MM,
)
from ui_components.custom_widgets import _fit_combo_popup_width
from resources import image_asset_path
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
    MESH_INPUT_DEFAULT_POINTS,
    MESH_INPUT_MIN_POINTS,
    MESH_INPUT_UI_MAX_POINTS,
    ACTION_BUTTON_HEIGHT,
    LATTICE_ITEMS,
    POROUS_ITEMS,
    TPMS_ITEMS,
    WINDOW_GEOMETRY_KEY_REGION_DESIGNER_DIALOG,
)
from styles import get_global_stylesheet
from core.libraries import AUXETIC_FUNCTIONS, LATTICE_FUNCTIONS, TPMS_FUNCTIONS
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from ui_components.button_styles import (
    ButtonFamily,
    axis_button_style,
    menu_popup_style,
    set_button_family,
)


REGION_COLORS = [
    "#E53935",
    "#1E88E5",
    "#43A047",
    "#FDD835",
    "#8E24AA",
    "#FB8C00",
    "#00ACC1",
    "#3949AB",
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
        menu.setStyleSheet(menu_popup_style(
            bg=ALD_FIELD_BG,
            text=ALD_TEXT_PRIMARY,
            border="#D5DFEA",
            selected=ALD_POPUP_SELECTED,
            selected_text=ALD_TEXT_HEADING,
            hover=ALD_POPUP_HOVER,
            item_height=25,
        ))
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


from .region_designer_table_mixin import RegionDesignerTableMixin
from .region_designer_merge_mixin import RegionDesignerMergeMixin
from .region_designer_preview_mixin import RegionDesignerPreviewMixin

class RegionDesignerDialog(RegionDesignerTableMixin, RegionDesignerMergeMixin, RegionDesignerPreviewMixin, QDialog):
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
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_REGION_DESIGNER_DIALOG)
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
        self.mesh_value_input = QDoubleSpinBox()
        self.mesh_value_input.setRange(MESH_INPUT_MIN_POINTS, MESH_INPUT_UI_MAX_POINTS)
        self.mesh_value_input.setValue(MESH_INPUT_DEFAULT_POINTS)
        self.mesh_value_input.setDecimals(3)
        self.mesh_value_input.setSingleStep(0.005)
        self.mesh_value_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mesh_value_input.setStyleSheet(
            f"QDoubleSpinBox {{ background: {ALD_FIELD_BG}; color: {ALD_TEXT_PRIMARY}; border: 1px solid {ALD_FIELD_BORDER}; "
            "border-radius: 4px; padding: 0px; font-size: 10pt; min-height: 20px; max-height: 20px; }}"
            f"QDoubleSpinBox:focus {{ background: #FCFDFF; border: 1px solid {ALD_FIELD_FOCUS}; }}"
            "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; border: none; }"
        )
        self.mesh_value_input.setFixedSize(72, 20)
        self.mesh_value_input.valueChanged.connect(self._on_global_mesh_value_changed)
        self.mesh_value_input.setToolTip("Ortak mesh aktifken tum region mesh araligini belirler.")
        mesh_value_layout.addWidget(self.mesh_value_input)
        self.mesh_value_unit_combo = QComboBox()
        self.mesh_value_unit_combo.addItems(list(mesh_spacing_unit_items()))
        self.mesh_value_unit_combo.setCurrentText("mm")
        self.mesh_value_unit_combo.setProperty("previous_unit", "mm")
        self.mesh_value_unit_combo.setFixedSize(54, 20)
        self.mesh_value_unit_combo.currentTextChanged.connect(self._on_global_mesh_unit_changed)
        mesh_value_layout.addWidget(self.mesh_value_unit_combo)
        self.mesh_value_range = QLabel(f"{MESH_INPUT_MIN_POINTS:g}-{MESH_INPUT_UI_MAX_POINTS:g} mm")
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
        self.mesh_btn.setToolTip("Acilinca ayni mesh araligini tum region'lara uygular.")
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
        self.send_btn = self._button("Gitterburg", 90, REGION_BTN_YELLOW)
        self.send_btn.clicked.connect(self.send_to_ald)
        self.send_btn.setEnabled(False)
        self.send_btn.setVisible(self.app_window is not None)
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
        action_layout.addWidget(self.export_btn)
        action_layout.addWidget(self.close_btn)
        action_layout.addWidget(self.send_btn)
        self.region_action_buttons = [
            self.preview_btn,
            self.final_btn,
            self.export_btn,
            self.close_btn,
        ]
        if self.send_btn.isVisible():
            self.region_action_buttons.append(self.send_btn)
        action_layout.addStretch(1)
        total_action_width = sum(button.width() for button in self.region_action_buttons)
        total_action_width += REGION_INNER_GAP * max(len(self.region_action_buttons) - 1, 0)
        self.action_buttons_widget.setFixedWidth(total_action_width)
        self.action_buttons_widget.setFixedHeight(ACTION_BUTTON_HEIGHT)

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
            set_button_family(view_button, ButtonFamily.AXIS)
            view_button.setStyleSheet(
                axis_button_style(
                    view_name == getattr(self, "current_preview_view", "Iso"),
                    font_px=11,
                    radius=6,
                    font_weight=700,
                    inactive_bg="#FFFFFF",
                    inactive_text="#243044",
                    inactive_border="#B8C3D1",
                    active_bg="#244F84",
                    active_text="#FFFFFF",
                    active_border="#244F84",
                )
            )
            view_button.clicked.connect(lambda _checked=False, name=view_name: self.set_preview_camera_view(name))
            camera_layout.addWidget(view_button)
            self.region_view_buttons[view_name] = view_button
        self.section_cut_btn = QPushButton("Cut")
        self.section_cut_btn.setCheckable(True)
        self.section_cut_btn.setFixedSize(50, 30)
        set_button_family(self.section_cut_btn, ButtonFamily.AXIS)
        self.section_cut_btn.setStyleSheet(
            axis_button_style(
                self.preview_section_enabled,
                font_px=12,
                radius=6,
                font_weight=700,
                inactive_bg=C_BG_SOFT,
                inactive_text=ALD_TEXT_PRIMARY,
                inactive_border="#C7D0DD",
                active_bg=REGION_BTN_BLUE,
                active_text="white",
                active_border=REGION_BTN_BLUE,
            )
        )
        self.section_cut_btn.toggled.connect(self._toggle_preview_section)
        camera_layout.addWidget(self.section_cut_btn)
        for axis in ("X", "Y", "Z"):
            axis_button = QPushButton(axis)
            axis_button.setCheckable(True)
            axis_button.setFixedSize(30, 30)
            set_button_family(axis_button, ButtonFamily.AXIS)
            axis_button.setStyleSheet(
                axis_button_style(
                    axis == self.preview_section_axis and self.preview_section_enabled,
                    font_px=12,
                    radius=6,
                    font_weight=700,
                    inactive_bg=C_BG_SOFT,
                    inactive_text=ALD_TEXT_PRIMARY,
                    inactive_border="#C7D0DD",
                    active_bg=REGION_BTN_GREEN,
                    active_text="white",
                    active_border=REGION_BTN_GREEN,
                )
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
        button.setFixedSize(width, ACTION_BUTTON_HEIGHT)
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
        arrow_path = image_asset_path("dropdown_chevron.xpm").as_posix()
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
