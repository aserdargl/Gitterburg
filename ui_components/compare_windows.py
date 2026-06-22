import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from services.window_size_state import bind_window_size_state
from constants import (
    WINDOW_GEOMETRY_KEY_VEDO_COMPARE_WINDOW,
)

# â”€â”€ Lazy rendering imports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# vedo and QVTKRenderWindowInteractor are heavy (pulls in full VTK stack).
# They are loaded on demand the first time a compare window is instantiated so
# that merely importing this module does not inflate cold-start time.
_vedo = None
_QVTKRenderWindowInteractor = None


def _ensure_rendering_libs() -> None:
    """Import vedo and VTK interactor once; subsequent calls are no-ops."""
    global _vedo, _QVTKRenderWindowInteractor
    if _vedo is None:
        import vedo as _v  # noqa: PLC0415
        _vedo = _v
    if _QVTKRenderWindowInteractor is None:
        from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor as _cls  # noqa: PLC0415
        _QVTKRenderWindowInteractor = _cls

from .custom_widgets import _compute_display_color, _NoScrollSlider

# â”€â”€ Background gradient presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
_BG_PRESETS: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
    "Studio":  ((0.820, 0.835, 0.860), (0.955, 0.960, 0.968)),
    "White":   ((0.960, 0.960, 0.960), (1.000, 1.000, 1.000)),
    "Slate":   ((0.110, 0.125, 0.150), (0.240, 0.255, 0.285)),
    "Dark":    ((0.045, 0.045, 0.055), (0.100, 0.105, 0.120)),
}


from .compare_render_controls_mixin import CompareRenderControlsMixin
from .compare_camera_export_mixin import CompareCameraExportMixin

class _VedoCompareWindow(CompareRenderControlsMixin, CompareCameraExportMixin, QWidget):
    """Standalone Vedo preview with studio-quality lighting and ambient occlusion."""

    def __init__(
        self,
        title,
        vertices,
        faces,
        base_color,
        tone,
        roughness,
        metallic,
        light_azimuth,
        light_elevation,
        visualization_field=None,
        visualization_label=None,
        grid_min=None,
        grid_max=None,
        grid_shape=None,
    ):
        _ensure_rendering_libs()
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle(title)
        self.resize(1180, 760)
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_VEDO_COMPARE_WINDOW)

        self._vertices = vertices
        self._faces = faces
        self._visualization_field = visualization_field
        self._visualization_label = visualization_label or "Field"
        self._grid_min = grid_min
        self._grid_max = grid_max
        self._grid_shape = grid_shape
        self._color = _compute_display_color(base_color, tone)
        self._bg_preset = "Studio"
        self._vtk_widget = None
        self._plotter = None
        self._vedo_mesh = None
        self._axes_actor = None
        self._use_pbr = False
        self._current_view = "iso"
        self._active_preset = "studio"
        self._preset_buttons = {}
        self._bg_buttons: dict[str, QPushButton] = {}
        self._ssao_enabled = False
        self._gradient_enabled = False
        self._field_enabled = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        splitter.setStyleSheet("QSplitter::handle { background: #C8C0A0; }")
        root.addWidget(splitter)

        self._vtk_widget = _QVTKRenderWindowInteractor(self)
        self._plotter = _vedo.Plotter(qt_widget=self._vtk_widget, bg="white", interactive=False)
        splitter.addWidget(self._vtk_widget)
        splitter.addWidget(self._build_ctrl_panel(roughness, metallic, light_azimuth, light_elevation))
        splitter.setSizes([920, 260])

        self._full_refresh()

    # â”€â”€ Control panel â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _build_ctrl_panel(self, roughness, metallic, light_azimuth, light_elevation) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(260)
        panel.setStyleSheet(
            "QWidget { background: #F6F2E8; }"
            "QLabel { background: transparent; }"
        )
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(5)

        heading = QLabel("Vedo Preview")
        heading.setFixedHeight(25)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet(
            "font-size: 13px; font-weight: 800; color: #162514; "
            "background: #ECE5D2; border: 1px solid #C8B87A; border-radius: 5px; padding:0px;"
        )
        lay.addWidget(heading)

        # â”€â”€ Color â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        color_box = QGroupBox("Color")
        color_box.setStyleSheet(self._group_style())
        color_grid = QGridLayout(color_box)
        color_grid.setContentsMargins(8, 10, 8, 8)
        color_grid.setHorizontalSpacing(6)
        color_grid.setVerticalSpacing(5)

        self._btn_mesh_color = QPushButton()
        self._btn_mesh_color.setFixedSize(60, 20)
        self._btn_mesh_color.clicked.connect(self._pick_mesh_color)
        self._btn_mesh_color.setStyleSheet(f"background:{self._color}; border:1px solid #888; border-radius:4px;")
        color_grid.addWidget(QLabel("Mesh"), 0, 0)
        color_grid.addWidget(self._btn_mesh_color, 0, 1)
        lay.addWidget(color_box)

        # â”€â”€ View â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        view_box = QGroupBox("View")
        view_box.setStyleSheet(self._group_style())
        view_grid = QGridLayout(view_box)
        view_grid.setContentsMargins(8, 10, 8, 8)
        view_grid.setHorizontalSpacing(5)
        view_grid.setVerticalSpacing(5)
        for col, (label, view) in enumerate([("Front", "front"), ("Top", "top"), ("Right", "right"), ("Iso", "iso")]):
            btn = QPushButton(label)
            btn.setFixedSize(55, 25)
            btn.setStyleSheet(self._command_button_style())
            btn.clicked.connect(lambda _, v=view: self._set_view(v))
            view_grid.addWidget(btn, 0, col)
        lay.addWidget(view_box)

        # â”€â”€ Background â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        bg_box = QGroupBox("Background")
        bg_box.setStyleSheet(self._group_style())
        bg_grid = QGridLayout(bg_box)
        bg_grid.setContentsMargins(8, 10, 8, 8)
        bg_grid.setHorizontalSpacing(5)
        bg_grid.setVerticalSpacing(5)
        bg_names = list(_BG_PRESETS.keys())
        for index, name in enumerate(bg_names):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setChecked(name == self._bg_preset)
            btn.setFixedSize(110, 25)
            btn.setStyleSheet(self._bg_btn_style(name == self._bg_preset))
            btn.clicked.connect(lambda _, n=name: self._apply_bg_preset(n))
            self._bg_buttons[name] = btn
            bg_grid.addWidget(btn, index // 2, index % 2)
        lay.addWidget(bg_box)

        # â”€â”€ Presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        preset_box = QGroupBox("Lighting Preset")
        preset_box.setStyleSheet(self._group_style())
        preset_grid = QGridLayout(preset_box)
        preset_grid.setContentsMargins(8, 10, 8, 8)
        preset_grid.setHorizontalSpacing(5)
        preset_grid.setVerticalSpacing(5)
        preset_defs = [
            ("Clean", "clean"),
            ("Studio", "studio"),
            ("Inspect", "inspect"),
            ("Drama", "drama"),
            ("Publish", "publication"),
        ]
        for index, (label, preset) in enumerate(preset_defs):
            button = self._make_preset_button(label, preset == self._active_preset)
            button.clicked.connect(lambda _, p=preset: self._apply_preset(p))
            self._preset_buttons[preset] = button
            preset_grid.addWidget(button, index // 2, index % 2)
        lay.addWidget(preset_box)

        # â”€â”€ Material â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        mat_box = QGroupBox("Material")
        mat_box.setStyleSheet(self._group_style())
        mat_grid = QGridLayout(mat_box)
        mat_grid.setContentsMargins(8, 10, 8, 8)
        mat_grid.setHorizontalSpacing(6)
        mat_grid.setVerticalSpacing(4)
        self._sl_shadow   = self._make_slider(0, 100,  18, self._on_shadow,   mat_grid, 0, "Contrast")
        self._sl_ambient  = self._make_slider(0, 200, 115, self._on_material, mat_grid, 1, "Ambient")
        self._sl_diffuse  = self._make_slider(0, 220, 110, self._on_material, mat_grid, 2, "Diffuse")
        self._sl_specular = self._make_slider(0, 250,  35, self._on_material, mat_grid, 3, "Specular")
        self._sl_spec_pow = self._make_slider(1, 300,  55, self._on_material, mat_grid, 4, "Sharpness")
        lay.addWidget(mat_box)

        # â”€â”€ Lighting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        light_box = QGroupBox("Lighting")
        light_box.setStyleSheet(self._group_style())
        light_grid = QGridLayout(light_box)
        light_grid.setContentsMargins(8, 10, 8, 8)
        light_grid.setHorizontalSpacing(6)
        light_grid.setVerticalSpacing(4)
        self._sl_key_int  = self._make_slider(0, 500, 180, self._on_lights, light_grid, 0, "Key")
        self._sl_fill_int = self._make_slider(0, 500, 155, self._on_lights, light_grid, 1, "Fill")
        self._sl_rim_int  = self._make_slider(0, 500,  80, self._on_lights, light_grid, 2, "Rim")
        self._sl_key_az   = self._make_slider(-180, 180, light_azimuth,   self._on_lights, light_grid, 3, "Key Az")
        self._sl_key_el   = self._make_slider(-90,   90, light_elevation, self._on_lights, light_grid, 4, "Key El")
        lay.addWidget(light_box)

        # â”€â”€ Toggles â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        toggle_box = QGroupBox("Toggles")
        toggle_box.setStyleSheet(self._group_style())
        toggle_grid = QGridLayout(toggle_box)
        toggle_grid.setContentsMargins(8, 10, 8, 8)
        toggle_grid.setHorizontalSpacing(5)
        toggle_grid.setVerticalSpacing(5)

        self._cb_smooth = self._make_toggle_button("Smooth", True)
        self._cb_smooth.setChecked(True)
        self._cb_smooth.toggled.connect(self._toggle_smooth_shading)

        self._cb_axes = self._make_toggle_button("Axes", True)
        self._cb_axes.setChecked(True)
        self._cb_axes.toggled.connect(self._toggle_axes)

        self._cb_edges = self._make_toggle_button("Edges", False)
        self._cb_edges.setChecked(False)
        self._cb_edges.toggled.connect(self._toggle_edges)

        self._cb_ao = self._make_toggle_button("AO", False)
        self._cb_ao.setChecked(False)
        self._cb_ao.toggled.connect(self._toggle_ao)

        self._cb_planes = self._make_toggle_button("Planes", False)
        self._cb_planes.setChecked(False)
        self._cb_planes.toggled.connect(self._toggle_axis_planes)

        self._cb_ortho = self._make_toggle_button("Ortho", True)
        self._cb_ortho.setChecked(True)
        self._cb_ortho.toggled.connect(self._toggle_projection)

        self._cb_gradient = self._make_toggle_button("Gradient", False)
        self._cb_gradient.setToolTip("Color the Vedo mesh by the generated scalar/gradient field.")
        self._cb_gradient.setEnabled(self._has_scalar_field())
        self._cb_gradient.toggled.connect(self._toggle_gradient)

        self._cb_field = self._make_toggle_button("Field", False)
        self._cb_field.setToolTip("Show the model field colors in the Vedo renderer.")
        self._cb_field.setEnabled(self._has_scalar_field())
        self._cb_field.toggled.connect(self._toggle_field)

        for index, btn in enumerate([
            self._cb_smooth, self._cb_axes, self._cb_edges,
            self._cb_ao, self._cb_planes, self._cb_ortho,
            self._cb_gradient, self._cb_field,
        ]):
            toggle_grid.addWidget(btn, index // 3, index % 3)
        lay.addWidget(toggle_box)

        bottom_grid = QGridLayout()
        bottom_grid.setContentsMargins(0, 0, 0, 0)
        bottom_grid.setSpacing(4)

        reset_button = QPushButton("Reset")
        reset_button.setFixedSize(115, 30)
        reset_button.setStyleSheet(self._solid_button_style("#3B5323", "#4A6329", "#2A3C18", "#F6F1D8"))
        reset_button.clicked.connect(self._reset_defaults)

        save_btn = QPushButton("Save PNG")
        save_btn.setFixedSize(115, 30)
        save_btn.setStyleSheet(self._solid_button_style("#2C5282", "#3A6DB5", "#1A3A6A", "#FFFFFF"))
        save_btn.clicked.connect(self._save_figure)

        bottom_grid.addWidget(reset_button, 0, 0)
        bottom_grid.addWidget(save_btn, 0, 1)
        lay.addLayout(bottom_grid)
        lay.addStretch(1)
        return panel

    # â”€â”€ Style helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    @staticmethod
    def _group_style() -> str:
        return (
            "QGroupBox { font-weight:700; font-size:11px; color:#2A3C18; "
            "border:1px solid #D0BF83; border-radius:5px; margin-top:6px; background:#FFFCF3; }"
            "QGroupBox::title { subcontrol-origin:margin; left:8px; padding:0px 3px; background:#FFFCF3; }"
        )

    @staticmethod
    def _bg_btn_style(active: bool) -> str:
        if active:
            return (
                "QPushButton { background:#3B5323; color:#F6F1D8; font-weight:700; "
                "border-radius:5px; border:1px solid #2A3C18; padding:0px; font-size:10px; }"
                "QPushButton:pressed { padding:0px; }"
            )
        return (
            "QPushButton { background:#FAFAFA; color:#1E2E4A; font-weight:700; "
            "border-radius:5px; border:1px solid #B4C2D6; padding:0px; font-size:10px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:pressed { padding:0px; background:#DCE5F3; }"
        )

    @staticmethod
    def _command_button_style() -> str:
        return (
            "QPushButton { background:#FFFFFF; color:#1E2E4A; font-weight:700; "
            "border-radius:5px; border:1px solid #B4C2D6; padding:0px; font-size:10px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:pressed { background:#D4DCF0; padding:0px; }"
        )

    @staticmethod
    def _solid_button_style(bg: str, hover: str, pressed: str, fg: str) -> str:
        return (
            f"QPushButton {{ background:{bg}; color:{fg}; font-weight:700; "
            "border-radius:5px; border:1px solid rgba(0,0,0,0.28); padding:0px; font-size:11px; }}"
            f"QPushButton:hover {{ background:{hover}; }}"
            f"QPushButton:pressed {{ background:{pressed}; padding:0px; }}"
        )

    @staticmethod
    def _make_slider(lo, hi, val, callback, grid, row, label):
        lbl = QLabel(label)
        lbl.setStyleSheet("font-size:10px; color:#2A3C18;")
        slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(val)
        slider.setFixedHeight(16)
        slider.setMinimumWidth(145)
        slider.valueChanged.connect(callback)
        grid.addWidget(lbl, row, 0)
        grid.addWidget(slider, row, 1)
        return slider

    @staticmethod
    def _make_toggle_button(text: str, checked: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setFixedSize(75, 25)
        btn.setStyleSheet(
            "QPushButton { background:#A83A2E; color:white; font-weight:700; "
            "border-radius:5px; border:1px solid #76251D; padding:0px; font-size:10px; }"
            "QPushButton:hover { border:1px solid #5F1D17; }"
            "QPushButton:checked { background:#3B5323; color:#F6F1D8; border:1px solid #2A3C18; }"
            "QPushButton:pressed { padding:0px; }"
        )
        return btn

    @staticmethod
    def _make_preset_button(text: str, checked: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setFixedSize(110, 25)
        btn.setStyleSheet(
            "QPushButton { background:#FAFAFA; color:#1E2E4A; font-weight:700; "
            "border-radius:5px; border:1px solid #B4C2D6; padding:0px; font-size:11px; }"
            "QPushButton:hover { background:#E8EEF8; border:1px solid #6A80A8; }"
            "QPushButton:checked { background:#3B5323; color:#F6F1D8; border:1px solid #2A3C18; }"
            "QPushButton:pressed { padding:0px; }"
        )
        return btn

    def _has_scalar_field(self) -> bool:
        field = self._visualization_field
        if field is None:
            return False
        if isinstance(field, np.ndarray):
            finite = field[np.isfinite(field)]
            return finite.size > 0 and float(np.max(finite) - np.min(finite)) > 1e-9
        return False

    @staticmethod
    def _engineering_gradient_cmap() -> list[str]:
        return ["#1F8A3B", "#7CB342", "#D6C445", "#E9862A", "#C62828"]

    @staticmethod
    def _field_view_cmap() -> list[str]:
        return ["#2446A6", "#1AA3A3", "#4CAF50", "#FDD835", "#EF6C00", "#C62828"]

    def _active_scalar_cmap(self) -> list[str]:
        return self._field_view_cmap() if self._field_enabled else self._engineering_gradient_cmap()


    # â”€â”€ Preset definitions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Rendering â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Lighting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Material â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Slots â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Camera â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Reset â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Axes â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Utilities â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
