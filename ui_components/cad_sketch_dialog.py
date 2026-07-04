from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from constants import C_BG_PANEL, C_BG_SOFT, C_BORDER, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from services.file_dialog_history import get_save_file_name
from services.sketch_export import export_sketch_profile
from services.sketch_mesh_constants import SKETCH_DEFAULT_HEIGHT_MM, SKETCH_MAX_HEIGHT_MM, SKETCH_MIN_HEIGHT_MM
from services.sketch_profile import SketchProfile
from styles import get_global_stylesheet
from ui_components.button_styles import action_button_style, family_for_action_color, set_button_family
from ui_components.cad_sketch_canvas import CadSketchCanvas
from ui_components.cad_sketch_constants import (
    SKETCH_BUTTON_HEIGHT,
    SKETCH_DIALOG_MIN_HEIGHT,
    SKETCH_DIALOG_MIN_WIDTH,
    SKETCH_STL_FILTER,
    SKETCH_TOOL_POLYGON,
    SKETCH_TOOLS,
)
from ui_components.message_dialogs import show_error_box, show_warning_box


class CadSketchDialog(QDialog):
    """Small 2D sketch-to-3D extrusion dialog."""

    def __init__(self, app_window):
        super().__init__(app_window)
        self.app_window = app_window
        self.profile: SketchProfile | None = None
        self.setWindowTitle("CAD Sketch")
        self.setMinimumSize(SKETCH_DIALOG_MIN_WIDTH, SKETCH_DIALOG_MIN_HEIGHT)
        self.setStyleSheet(get_global_stylesheet())
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        self.canvas = CadSketchCanvas(self._set_profile)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(self._build_controls())

    def _build_controls(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("PanelFrame")
        panel.setStyleSheet(_panel_style())
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        self._add_controls(layout)
        return panel

    def _add_controls(self, layout: QVBoxLayout) -> None:
        layout.addWidget(_heading("Tool"))
        layout.addWidget(self._tool_buttons())
        layout.addWidget(_heading("Extrude"))
        layout.addWidget(self._height_input())
        self.status_label = QLabel("Draw a closed 2D profile.")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch()
        layout.addWidget(self._action_button("Finish Polygon", C_BTN_BLUE, self.canvas.finish_polygon))
        layout.addWidget(self._action_button("Clear", C_BTN_RED, self.canvas.clear))
        layout.addWidget(self._action_button("Export STL", C_BTN_BLUE, self._export_stl))
        layout.addWidget(self._action_button("Use as Geometry", C_BTN_GREEN, self._use_as_geometry))

    def _tool_buttons(self) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tool_group = QButtonGroup(self)
        for tool in SKETCH_TOOLS:
            self._add_tool_button(layout, tool)
        return row

    def _add_tool_button(self, layout: QHBoxLayout, tool: str) -> None:
        button = QPushButton(tool)
        button.setCheckable(True)
        button.setFixedHeight(SKETCH_BUTTON_HEIGHT)
        button.clicked.connect(lambda checked=False, value=tool: self._select_tool(value))
        self.tool_group.addButton(button)
        layout.addWidget(button)
        if tool == SKETCH_TOOLS[0]:
            button.setChecked(True)

    def _height_input(self) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        self.height_spin = QDoubleSpinBox()
        self.height_spin.setRange(SKETCH_MIN_HEIGHT_MM, SKETCH_MAX_HEIGHT_MM)
        self.height_spin.setValue(SKETCH_DEFAULT_HEIGHT_MM)
        self.height_spin.setSuffix(" mm")
        layout.addWidget(QLabel("Height"))
        layout.addWidget(self.height_spin)
        return row

    def _action_button(self, text: str, color: str, handler) -> QPushButton:  # noqa: ANN001
        button = QPushButton(text)
        button.setFixedHeight(SKETCH_BUTTON_HEIGHT)
        button.clicked.connect(handler)
        button.setStyleSheet(action_button_style(color, 11))
        set_button_family(button, family_for_action_color(color))
        return button

    def _select_tool(self, tool: str) -> None:
        self.canvas.set_tool(tool)
        self.status_label.setText(_tool_status(tool))

    def _set_profile(self, profile: SketchProfile | None) -> None:
        self.profile = profile
        self.status_label.setText("Closed profile ready." if profile else "Draw a closed 2D profile.")

    def _use_as_geometry(self) -> None:
        path = self._export_current_profile(None)
        if path:
            self.app_window._load_imported_geometry_from_path(path)
            self.accept()

    def _export_stl(self) -> None:
        path = get_save_file_name(self, "Export Sketch STL", "gitterburg_sketch.stl", SKETCH_STL_FILTER)
        exported = self._export_current_profile(path)
        if exported:
            self.status_label.setText(f"Exported: {exported}")

    def _export_current_profile(self, path: str | None) -> str:
        if self.profile is None:
            show_warning_box(self, "CAD Sketch", "Draw or finish a closed profile first.")
            return ""
        try:
            return export_sketch_profile(self.profile, self.height_spin.value(), path)
        except Exception as exc:
            show_error_box(self, "CAD Sketch", "Sketch could not be converted to 3D.", details=str(exc))
            return ""


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("font-weight: 700; color: #224068;")
    return label


def _panel_style() -> str:
    return (
        f"QFrame#PanelFrame {{ background: {C_BG_PANEL}; border: 1px solid {C_BORDER}; border-radius: 8px; }}"
        f"QWidget {{ background: {C_BG_PANEL}; }}"
        f"QLabel {{ background: transparent; color: #18212F; }}"
        f"QDoubleSpinBox {{ background: {C_BG_SOFT}; }}"
    )


def _tool_status(tool: str) -> str:
    if tool == SKETCH_TOOL_POLYGON:
        return "Click points, then Finish Polygon or double-click."
    return "Drag on the canvas to draw the profile."
