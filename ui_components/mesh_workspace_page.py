from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from constants import (
    ACTION_BUTTON_HEIGHT,
    C_BTN_BEIGE,
    C_BTN_BLUE,
    C_BTN_GREEN,
    MESH_REGION_AXIS_ITEMS,
    MESH_REGION_AXIS_LABEL,
    MESH_REGION_BUTTON_TEXT,
    MESH_REGION_CENTER_DEFAULT_PERCENT,
    MESH_REGION_CENTER_LABEL,
    MESH_REGION_CONTROL_WIDTH,
    MESH_REGION_GRID_HORIZONTAL_SPACING,
    MESH_REGION_GRID_VERTICAL_SPACING,
    MESH_REGION_LABEL_WIDTH,
    MESH_REGION_MESH_APPLY_TEXT,
    MESH_REGION_MESH_OPTION_LABEL,
    MESH_REGION_PERCENT_MAX,
    MESH_REGION_PERCENT_MIN,
    MESH_REGION_PERCENT_STEP,
    MESH_REGION_PASSES_LABEL,
    MESH_REGION_REFINEMENT_DEFAULT,
    MESH_REGION_REFINEMENT_MAX,
    MESH_REGION_REFINEMENT_MIN,
    MESH_REGION_WIDTH_LABEL,
    MESH_REGION_WIDTH_DEFAULT_PERCENT,
    STICKY_ACTION_BUTTON_WIDTH,
)
from services.mesh_workspace import (
    MeshWorkspaceStats,
    SolidMeshStats,
    mesh_workspace_stats,
    prepare_fast_hex_mesh,
    prepare_solid_mesh,
    solid_mesh_stats,
)
from services.mesh_workspace_options import (
    MESH_WORKSPACE_MESH_OPTIONS,
    MESH_WORKSPACE_OPTION_FAST_HEX,
    MESH_WORKSPACE_OPTION_SOLID_TET,
)
from services.regional_surface_mesh import RegionalSurfaceMeshSettings, apply_regional_surface_density
from services.responsiveness_constants import (
    FEM_EXPORT_STATUS,
    FEM_EXPORT_TASK_ID,
    FEM_HEXA_STATUS,
    FEM_HEXA_TASK_ID,
    FEM_REFINEMENT_STATUS,
    FEM_REFINEMENT_TASK_ID,
    FEM_TETRA_STATUS,
    FEM_TETRA_TASK_ID,
)
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.collapsible_group_box import create_collapsible_group_box
from ui_components.numeric_stepper import NumericStepper
from ui_components.solid_mesh_export_dialog import select_solid_mesh_export_path, write_solid_mesh
from ui_components.solid_mesh_export_constants import SOLID_MESH_EXPORT_DEFAULT_FILENAME


MESH_WORKSPACE_MODE = "FEM Mesh"
MESH_WORKSPACE_ACTION_SPACING = 5
MESH_WORKSPACE_BUTTON_WIDTH = STICKY_ACTION_BUTTON_WIDTH
MESH_WORKSPACE_BUTTON_HEIGHT = ACTION_BUTTON_HEIGHT
MESH_WORKSPACE_SELECTOR_WIDTH = 116
MESH_WORKSPACE_DIALOG_LABEL_ATTRS = (
    "mesh_workspace_summary_label",
    "solid_mesh_summary_label",
    "mesh_workspace_readiness_label",
)
MESH_PREPARATION_GROUP_TITLE = "Mesh Preparation"
MESH_LOCAL_REFINEMENT_TITLE = "Advanced · Local Refinement"
MESH_LOCAL_REFINEMENT_NOTE = "Refine only a selected band of the surface for local FEM detail."
MESH_REGION_AXIS_TOOLTIP = "Choose the axis used to position the local refinement band."
MESH_REGION_CENTER_TOOLTIP = "Set the band centre as a percentage along the selected axis."
MESH_REGION_WIDTH_TOOLTIP = "Set the total band width as a percentage of the selected axis."
MESH_REGION_PASSES_TOOLTIP = "Each pass subdivides triangles in the selected band once."


class MeshWorkspacePageMixin:
    """Builds mesh preparation controls used by the shared export dialog."""

    def open_fem_mesh_dialog(self) -> None:
        """Show mesh preparation and export controls for the active unit."""
        dialog = QDialog(self.app)
        dialog.setWindowTitle(MESH_WORKSPACE_MODE)
        dialog.setMinimumSize(460, 620)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self._create_mesh_workspace_page())
        try:
            dialog.exec()
        finally:
            self._clear_mesh_export_dialog_state()

    def _clear_mesh_export_dialog_state(self) -> None:
        for attribute in MESH_WORKSPACE_DIALOG_LABEL_ATTRS:
            setattr(self.app, attribute, None)
        self.app.page_meta.pop(MESH_WORKSPACE_MODE, None)

    def _create_mesh_workspace_page(self):
        scroll, _container, layout = self._make_scroll_page()
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._add_mesh_workspace_header(layout)
        layout.addWidget(self._create_mesh_summary_group())
        layout.addWidget(self._create_mesh_preparation_group())
        layout.addWidget(self._create_local_refinement_group())
        layout.addWidget(self._create_solid_mesh_summary_group())
        layout.addWidget(self._create_mesh_readiness_group())
        layout.addStretch()
        layout.addWidget(self._create_mesh_workspace_actions())
        return scroll

    def _add_mesh_workspace_header(self, layout) -> None:
        title, subtitle = self._add_mode_page_header(
            layout,
            MESH_WORKSPACE_MODE,
            self._subtitle_for_mode(MESH_WORKSPACE_MODE),
        )
        self.app.page_meta[MESH_WORKSPACE_MODE] = {"title": title, "subtitle": subtitle, "groups": []}

    def _create_mesh_summary_group(self):
        group = self._make_group("Mesh Summary")
        label = QLabel("")
        label.setWordWrap(True)
        label.setProperty("role", "subtle")
        group.layout().addWidget(label)
        self.app.mesh_workspace_summary_label = label
        return self._register_mesh_workspace_group(group)

    def _create_mesh_preparation_group(self):
        group = self._make_group(MESH_PREPARATION_GROUP_TITLE)
        grid = self._region_density_grid()
        self._add_mesh_workspace_options(grid, grid.rowCount())
        group.layout().addLayout(grid)
        return self._register_mesh_workspace_group(group)

    def _create_local_refinement_group(self):
        group = create_collapsible_group_box(MESH_LOCAL_REFINEMENT_TITLE, collapsed=True)
        group.setToolTip(MESH_LOCAL_REFINEMENT_NOTE)
        group.layout().addWidget(QLabel(MESH_LOCAL_REFINEMENT_NOTE))
        grid = self._region_density_grid()
        next_row = self._add_region_density_controls(grid, grid.rowCount())
        self._add_region_density_action(grid, next_row)
        group.layout().addLayout(grid)
        group.sync_collapsed_state()
        return self._register_mesh_workspace_group(group)

    @staticmethod
    def _region_density_grid() -> QGridLayout:
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(MESH_REGION_GRID_HORIZONTAL_SPACING)
        grid.setVerticalSpacing(MESH_REGION_GRID_VERTICAL_SPACING)
        grid.setColumnStretch(2, 1)
        return grid

    def _add_mesh_workspace_options(self, grid: QGridLayout, row: int) -> None:
        selector = self._mesh_workspace_type_combo()
        apply = self._make_mesh_workspace_button(MESH_REGION_MESH_APPLY_TEXT, C_BTN_GREEN)
        apply.clicked.connect(self._apply_selected_mesh_workspace_operation)
        self._add_labeled_control(grid, row, MESH_REGION_MESH_OPTION_LABEL, selector)
        grid.addWidget(apply, row, 2, alignment=Qt.AlignmentFlag.AlignLeft)

    def _add_region_density_controls(self, grid: QGridLayout, start_row: int) -> int:
        self.app.mesh_region_axis_combo = self._region_axis_combo()
        self.app.mesh_region_center_spin = self._region_percent_spin(MESH_REGION_CENTER_DEFAULT_PERCENT)
        self.app.mesh_region_width_spin = self._region_percent_spin(MESH_REGION_WIDTH_DEFAULT_PERCENT)
        self.app.mesh_region_pass_spin = self._region_pass_spin()
        rows = self._region_density_control_rows()
        for offset, (label, control) in enumerate(rows):
            self._add_labeled_control(grid, start_row + offset, label, control)
        return start_row + len(rows)

    def _region_density_control_rows(self):
        return (
            (MESH_REGION_AXIS_LABEL, self.app.mesh_region_axis_combo),
            (MESH_REGION_CENTER_LABEL, self.app.mesh_region_center_spin),
            (MESH_REGION_WIDTH_LABEL, self.app.mesh_region_width_spin),
            (MESH_REGION_PASSES_LABEL, self.app.mesh_region_pass_spin),
        )

    def _add_labeled_control(self, grid: QGridLayout, row: int, label: str, control) -> None:
        title = QLabel(label)
        title.setFixedWidth(MESH_REGION_LABEL_WIDTH)
        grid.addWidget(title, row, 0, alignment=Qt.AlignmentFlag.AlignLeft)
        grid.addWidget(control, row, 1, alignment=Qt.AlignmentFlag.AlignLeft)

    def _add_region_density_action(self, grid: QGridLayout, row: int) -> None:
        button = self._make_mesh_workspace_button(MESH_REGION_BUTTON_TEXT, C_BTN_GREEN)
        button.clicked.connect(self._apply_region_density_to_current_mesh)
        grid.addWidget(button, row, 1, alignment=Qt.AlignmentFlag.AlignLeft)

    def _create_solid_mesh_summary_group(self):
        group = self._make_group("Solid Mesh")
        label = QLabel("")
        label.setWordWrap(True)
        label.setProperty("role", "subtle")
        group.layout().addWidget(label)
        self.app.solid_mesh_summary_label = label
        return self._register_mesh_workspace_group(group)

    def _create_mesh_readiness_group(self):
        group = self._make_group("FEM Readiness")
        label = QLabel("")
        label.setWordWrap(True)
        label.setProperty("role", "subtle")
        group.layout().addWidget(label)
        self.app.mesh_workspace_readiness_label = label
        self._refresh_mesh_workspace_summary()
        return self._register_mesh_workspace_group(group)

    def _create_mesh_workspace_actions(self):
        group = QWidget()
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(MESH_WORKSPACE_ACTION_SPACING)
        for button in self._mesh_workspace_buttons():
            layout.addWidget(button)
        layout.addStretch()
        return self._register_mesh_workspace_group(group)

    def _mesh_workspace_buttons(self):
        refresh = self._make_mesh_workspace_button("Refresh", C_BTN_BLUE)
        export = self._make_mesh_workspace_button("Solver Export", C_BTN_BEIGE)
        refresh.clicked.connect(self._refresh_mesh_workspace_summary)
        export.clicked.connect(self._export_current_solid_mesh)
        return refresh, export

    def _mesh_workspace_type_combo(self):
        combo = _NoScrollComboBox()
        for option in MESH_WORKSPACE_MESH_OPTIONS:
            combo.addItem(option.label, option.value)
        combo.setFixedWidth(MESH_WORKSPACE_SELECTOR_WIDTH)
        self.app.mesh_workspace_type_combo = combo
        return combo

    def _region_axis_combo(self):
        combo = _NoScrollComboBox()
        combo.addItems(MESH_REGION_AXIS_ITEMS)
        combo.setFixedWidth(MESH_REGION_CONTROL_WIDTH)
        combo.setToolTip(MESH_REGION_AXIS_TOOLTIP)
        return combo

    def _region_percent_spin(self, value: float):
        spin = NumericStepper(
            MESH_REGION_PERCENT_MIN,
            MESH_REGION_PERCENT_MAX,
            1,
            MESH_REGION_PERCENT_STEP,
        )
        spin.setValue(value)
        spin.setFixedWidth(MESH_REGION_CONTROL_WIDTH)
        spin.setToolTip(self._region_percent_tooltip(value))
        return spin

    @staticmethod
    def _region_percent_tooltip(value: float) -> str:
        return MESH_REGION_CENTER_TOOLTIP if value == MESH_REGION_CENTER_DEFAULT_PERCENT else MESH_REGION_WIDTH_TOOLTIP

    def _region_pass_spin(self):
        spin = NumericStepper(
            MESH_REGION_REFINEMENT_MIN,
            MESH_REGION_REFINEMENT_MAX,
            0,
            1.0,
        )
        spin.setValue(MESH_REGION_REFINEMENT_DEFAULT)
        spin.setFixedWidth(MESH_REGION_CONTROL_WIDTH)
        spin.setToolTip(MESH_REGION_PASSES_TOOLTIP)
        return spin

    def _make_mesh_workspace_button(self, text: str, color: str):
        button = self._make_action_button(text, color)
        button.setFixedSize(MESH_WORKSPACE_BUTTON_WIDTH, MESH_WORKSPACE_BUTTON_HEIGHT)
        return button

    def _apply_region_density_to_current_mesh(self) -> None:
        mesh = getattr(self.app, "current_mesh", None)
        settings = self._region_density_settings()
        self.app._start_background_task(
            FEM_REFINEMENT_TASK_ID,
            FEM_REFINEMENT_STATUS,
            lambda: apply_regional_surface_density(mesh, settings),
            self._commit_region_density,
            self._handle_mesh_workspace_failure,
        )

    def _commit_region_density(self, result) -> None:
        """Commit local surface refinement from the UI thread."""
        if result.ok:
            self.app.current_mesh = result.mesh
            self.app.current_solid_mesh = None
            self.app.apply_render_settings(reset_camera=False)
        self._refresh_mesh_workspace_summary(result.stats)
        self.app.status.setText(self._region_density_status(result))

    def _region_density_settings(self) -> RegionalSurfaceMeshSettings:
        return RegionalSurfaceMeshSettings(
            self.app.mesh_region_axis_combo.currentText(),
            self.app.mesh_region_center_spin.value(),
            self.app.mesh_region_width_spin.value(),
            int(round(self.app.mesh_region_pass_spin.value())),
        )

    @staticmethod
    def _region_density_status(result) -> str:
        if not result.ok:
            return result.message
        return f"{result.message} Selected cells: {result.selected_cells}."

    def _apply_selected_mesh_workspace_operation(self) -> None:
        selected = self._selected_mesh_workspace_option()
        if selected == MESH_WORKSPACE_OPTION_FAST_HEX:
            self._fast_hex_mesh_current_object()
        else:
            self._solid_mesh_current_object()

    def _selected_mesh_workspace_option(self) -> str:
        combo = getattr(self.app, "mesh_workspace_type_combo", None)
        if combo is None:
            return MESH_WORKSPACE_OPTION_SOLID_TET
        return combo.currentData() or MESH_WORKSPACE_OPTION_SOLID_TET

    def _solid_mesh_current_object(self) -> None:
        self._start_solid_mesh_task(
            FEM_TETRA_TASK_ID,
            FEM_TETRA_STATUS,
            prepare_solid_mesh,
        )

    def _fast_hex_mesh_current_object(self) -> None:
        self._start_solid_mesh_task(
            FEM_HEXA_TASK_ID,
            FEM_HEXA_STATUS,
            prepare_fast_hex_mesh,
        )

    def _start_solid_mesh_task(self, task_id: str, status: str, operation) -> None:
        """Start tetrahedral or hexahedral mesh preparation in a worker."""
        mesh = getattr(self.app, "current_mesh", None)
        model = getattr(self.app, "current_model", None)
        self.app._start_background_task(
            task_id,
            status,
            lambda: operation(mesh, model),
            self._commit_solid_mesh,
            self._handle_mesh_workspace_failure,
        )

    def _commit_solid_mesh(self, result) -> None:
        """Commit completed FEM mesh preparation from the UI thread."""
        if not result.ok:
            self.app.status.setText(result.message)
            self._refresh_mesh_workspace_summary()
            return
        self.app.current_solid_mesh = result.solid_mesh
        self._refresh_mesh_workspace_summary(solid_stats=result.stats)
        self.app.status.setText(result.message)
        self.app.apply_render_settings(reset_camera=False)

    def _export_current_solid_mesh(self) -> None:
        solid = getattr(self.app, "current_solid_mesh", None)
        if solid is None:
            self.app.status.setText("Create a Tetra or Hexa FEM mesh before solver export.")
            return
        fallback = Path(SOLID_MESH_EXPORT_DEFAULT_FILENAME).stem
        default_name = self.app._lattice_export_filename(fallback)
        selection = select_solid_mesh_export_path(self.app, default_name)
        if selection is None:
            return
        output, selected_filter = selection
        self._start_solid_mesh_export(solid, output, selected_filter)

    def _start_solid_mesh_export(self, solid, output: str, selected_filter: str) -> None:
        """Dispatch one solver-mesh export to the shared worker."""
        self.app._start_background_task(
            FEM_EXPORT_TASK_ID,
            FEM_EXPORT_STATUS,
            lambda: self._write_solid_mesh(solid, output, selected_filter),
            self._handle_solid_mesh_exported,
            self._handle_mesh_workspace_failure,
        )

    @staticmethod
    def _write_solid_mesh(solid, output: str, selected_filter: str) -> str:
        """Write one FEM solver mesh in a worker."""
        write_solid_mesh(solid, output, selected_filter)
        return output

    def _handle_solid_mesh_exported(self, output: str) -> None:
        """Report a completed FEM solver export."""
        self.app.status.setText(f"Solid mesh saved: {output}")

    def _handle_mesh_workspace_failure(self, reason: str) -> None:
        """Report an unexpected FEM background-task failure."""
        self.app.status.setText(f"FEM operation failed: {reason}")

    def _refresh_mesh_workspace_summary(
        self,
        stats: MeshWorkspaceStats | None = None,
        solid_stats: SolidMeshStats | None = None,
    ) -> None:
        if not isinstance(stats, MeshWorkspaceStats):
            stats = None
        if not isinstance(solid_stats, SolidMeshStats):
            solid_stats = None
        if stats is None:
            stats = mesh_workspace_stats(getattr(self.app, "current_mesh", None))
        if solid_stats is None:
            solid_stats = solid_mesh_stats(getattr(self.app, "current_solid_mesh", None))
        self._set_mesh_summary_text(stats)
        self._set_solid_mesh_summary_text(solid_stats)
        self._set_mesh_readiness_text(stats)

    def _set_mesh_summary_text(self, stats: MeshWorkspaceStats) -> None:
        label = getattr(self.app, "mesh_workspace_summary_label", None)
        if label is not None:
            label.setText(f"Points: {stats.points}\nCells: {stats.cells}\nBounds: {stats.bounds_text}")

    def _set_solid_mesh_summary_text(self, stats: SolidMeshStats) -> None:
        label = getattr(self.app, "solid_mesh_summary_label", None)
        if label is not None:
            label.setText(f"Points: {stats.points}\nCells: {stats.cells}\nTetra: {stats.tetrahedra}\nHex: {stats.hexahedra}\nBounds: {stats.bounds_text}")

    def _set_mesh_readiness_text(self, stats: MeshWorkspaceStats) -> None:
        label = getattr(self.app, "mesh_workspace_readiness_label", None)
        if label is not None:
            label.setText(self._mesh_readiness_text(stats))

    @staticmethod
    def _mesh_readiness_text(stats: MeshWorkspaceStats) -> str:
        triangle = "Triangle surface: Yes" if stats.is_all_triangles else "Triangle surface: No"
        manifold = "Manifold: Unknown" if stats.is_manifold is None else f"Manifold: {'Yes' if stats.is_manifold else 'No'}"
        return f"{triangle}\n{manifold}\nVolume FEM mesh: Experimental"

    def _register_mesh_workspace_group(self, group):
        self.app.page_meta[MESH_WORKSPACE_MODE]["groups"].append(group)
        group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        return group
