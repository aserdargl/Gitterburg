"""Compact inspector for imported-solid topology optimization."""
from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLabel, QListWidget,
    QProgressBar, QPushButton, QWidget,
)

from services.topology_models import MAX_RESOLUTION, TOPOLOGY_MODE, TOPOLOGY_MESH_MODES, MESH_ELEMENT_SIZE, TopologySettings
from services.topology_mesh_plan import plan_topology_mesh
from ui_components.collapsible_group_box import CollapsibleGroupBox
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import COMMAND_DESTRUCTIVE, COMMAND_NEUTRAL, COMMAND_PRIMARY
from ui_components.topology_region_dialog import TopologyNumberInput


class TopologyPage(QObject):
    """Keep inputs separate from the controller and numerical services."""

    def __init__(self, app, layout):
        super().__init__(app)
        from modules.topology.workspace import TopologyWorkspace

        self.fields = {}
        self.sections = {}
        self.controller = TopologyWorkspace(app, self)
        self._editable = []
        self._source_group(layout)
        self._mesh_group(layout)
        self._region_group(layout)
        self._optimization_group(layout)
        self._material_group(layout)
        self._solver_group(layout)
        self._result_group(layout)
        self._command_group(app)
        for group in self.sections.values():
            group.sync_collapsed_state()
        self.refresh_mesh_summary()
        self.sync_actions()

    def _group(self, layout, title, collapsed=False, editable=True):
        group = CollapsibleGroupBox(title, collapsed=collapsed)
        self.sections[title] = group
        content = group.layout()
        content.setSpacing(6)
        layout.addWidget(group)
        if editable:
            self._editable.append(group)
        return content

    def reveal_section(self, title):
        """Expose feedback without changing the user's other section choices."""
        self.sections[title].setChecked(True)

    def settings(self):
        """Snapshot controls for mesh preparation and optimization."""
        values = {key: field.value() for key, field in self.fields.items()}
        for key in ("resolution", "iterations", "min_thickness_cells"):
            values[key] = int(values[key])
        return TopologySettings(**values, mesh_mode=self.mesh_mode.currentData())

    def _button(self, text, action):
        button = QPushButton(text)
        button.setFixedHeight(28)
        button.clicked.connect(action)
        return button

    def _source_group(self, layout):
        content = self._group(layout, "Geometry")
        row = QHBoxLayout()
        row.addWidget(self._button("Import...", self.controller.import_model))
        row.addWidget(self._button("Use current model", self.controller.use_current_model))
        content.addLayout(row)
        self.source_label = QLabel("No source selected. STEP / IGES / STL / OBJ / PLY / 3MF")
        self.source_label.setWordWrap(True)
        content.addWidget(self.source_label)

    def _mesh_group(self, layout):
        content = self._group(layout, "Mesh")
        form = QFormLayout()
        content.addLayout(form)
        self.mesh_mode = _NoScrollComboBox()
        self.mesh_mode.setFixedWidth(138)
        self.mesh_mode.setFixedHeight(28)
        for title, value in TOPOLOGY_MESH_MODES:
            self.mesh_mode.addItem(title, value)
        form.addRow("Sizing method", self.mesh_mode)
        self._field(form, "resolution", "Cells / longest axis", 4, MAX_RESOLUTION, 16, 0)
        self._field(form, "element_size", "Element size", 0.000001, 1e6, 1, 6, "mm")
        thickness = self._field(form, "min_thickness_cells", "Min. through thickness", 2, 8, 2, 0)
        thickness.setToolTip("Minimum elements across the smallest source-box dimension. Automatic sizing refines as needed; manual sizing reports values that are too coarse.")
        self.mesh_summary = QLabel()
        self.mesh_summary.setObjectName("TopologyMeshSummary")
        self.mesh_summary.setWordWrap(True)
        content.addWidget(self.mesh_summary)
        self.mesh_button = self._button("Preview mesh", self.controller.preview_mesh)
        content.addWidget(self.mesh_button)
        self.mesh_mode.currentIndexChanged.connect(self.controller.invalidate_mesh)

    def refresh_mesh_summary(self):
        """Show enclosing-grid estimates and keep inactive sizing fields stable."""
        if not hasattr(self, "mesh_summary") or "iterations" not in self.fields:
            return
        by_size = self.mesh_mode.currentData() == MESH_ELEMENT_SIZE
        self.fields["element_size"].setEnabled(by_size)
        self.fields["resolution"].setEnabled(not by_size)
        if self.controller.source is None:
            self.mesh_summary.setText("Cubic HEX8 elements | dimensions in mm")
            return
        result = plan_topology_mesh(self.controller.source.bounds, self.settings())
        self.mesh_summary.setProperty("invalid", not result.is_success)
        if result.is_success:
            plan = result.value
            self.mesh_summary.setText(f"{' x '.join(map(str, plan.shape))} | up to {plan.cell_count:,} elements\nh = {plan.spacing:.6g} mm")
        else:
            self.mesh_summary.setText(result.error)
        self.mesh_summary.setToolTip(self.mesh_summary.text())
        self.mesh_summary.style().unpolish(self.mesh_summary)
        self.mesh_summary.style().polish(self.mesh_summary)

    def _region_group(self, layout):
        content = self._group(layout, "Loads and design regions")
        self.region_list = QListWidget()
        self.region_list.setMinimumWidth(0)
        self.region_list.setFixedHeight(76)
        self.region_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.region_list.itemDoubleClicked.connect(lambda _: self.controller.edit_region(True))
        self.region_list.currentRowChanged.connect(self.controller.highlight_region)
        content.addWidget(self.region_list)
        row = QHBoxLayout()
        row.addWidget(self._button("Add...", lambda: self.controller.edit_region()))
        row.addWidget(self._button("Edit...", lambda: self.controller.edit_region(True)))
        row.addWidget(self._button("Remove", self.controller.remove_region))
        content.addLayout(row)
        label = QLabel("Coordinates / Point / Line / Surface")
        label.setToolTip("Assign Fixed, Force, Preserve or Exclude regions using coordinates or direct model selection.")
        label.setWordWrap(True)
        content.addWidget(label)

    def _field(self, form, key, title, lower, upper, value, decimals=3, suffix=""):
        field = TopologyNumberInput()
        field.setRange(lower, upper)
        field.setDecimals(decimals)
        field.setValue(value)
        field.setFixedWidth(138)
        field.setFixedHeight(28)
        field.setSingleStep(1 if decimals == 0 else 0.01)
        action = self.controller.invalidate_mesh if key in ("resolution", "element_size", "min_thickness_cells") else self.controller.invalidate_output
        field.valueChanged.connect(action)
        form.addRow(f"{title} ({suffix.strip()})" if suffix else title, field)
        self.fields[key] = field
        return field

    def _material_group(self, layout):
        content = self._group(layout, "Material", collapsed=True)
        form = QFormLayout()
        content.addLayout(form)
        self._field(form, "young", "Young's modulus", 0.001, 1e9, 210000, 3, " MPa")
        self._field(form, "poisson", "Poisson ratio", -0.98, 0.48, 0.3)
        self._field(form, "mass_density", "Mass density", 1e-9, 1000, 0.00785, 8, " g/mm3")

    def _optimization_group(self, layout):
        content = self._group(layout, "Optimization")
        form = QFormLayout()
        content.addLayout(form)
        self._field(form, "volume_fraction", "Retained volume (0-1)", 0.02, 0.95, 0.4, 2)
        label = QLabel("Minimum compliance | static load case")
        label.setToolTip("SIMP optimization of an isotropic linear elastic material at the requested retained volume.")
        content.addWidget(label)

    def _solver_group(self, layout):
        content = self._group(layout, "Solver", collapsed=True)
        form = QFormLayout()
        content.addLayout(form)
        self._field(form, "iterations", "Maximum iterations", 1, 300, 60, 0)
        self._field(form, "filter_radius", "Filter radius", 1.01, 4, 1.5, 2, " cells")
        self._field(form, "change_tolerance", "Change tolerance", 0.0001, 0.5, 0.01, 4)

    def _result_group(self, layout):
        content = self._group(layout, "Results", editable=False)
        self.result_label = QLabel("No optimization result.")
        self.result_label.setWordWrap(True)
        content.addWidget(self.result_label)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(18)
        self.progress.setValue(0)
        content.addWidget(self.progress)
        self.status = QLabel("Import a solid and define its supports and loads.")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(40)
        content.addWidget(self.status)
        row = QHBoxLayout()
        self.source_button = self._button("Show source", self.controller.preview_source)
        self.result_button = self._button("Show result", self.controller.preview_result)
        row.addWidget(self.source_button)
        row.addWidget(self.result_button)
        content.addLayout(row)

    def _command_group(self, app):
        self.actions = QWidget()
        row = QHBoxLayout(self.actions)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self.optimize_button = app.sticky_generate_btn
        self.stop_button = self._button("Stop", self.controller.cancel)
        self.export_button = self._button("Export STL", self.controller.export_result)
        for button in (self.stop_button, self.export_button):
            button.setParent(self.actions)
            button.hide()
        command_layout = app.feature_workbench.command_bar.layout()
        self.actions.setParent(app.feature_workbench.command_bar)
        self.actions.setFixedSize(0, 0)
        self.actions.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        app.topology_actions_group = self.actions
        self.actions.setVisible(app.current_mode == TOPOLOGY_MODE)

    def sync_actions(self):
        """Disable mutation while a request is running and prevent stale exports."""
        if not hasattr(self, "optimize_button"):
            return
        controller = self.controller
        for group in self._editable:
            group.setEnabled(not controller.busy and not controller.editing)
        if controller.app.current_mode == TOPOLOGY_MODE:
            self.optimize_button.setEnabled(controller.busy or (not controller.editing and controller.source is not None))
        self.stop_button.setEnabled(controller.busy)
        self.export_button.setEnabled(not controller.busy and not controller.editing and controller.output is not None and controller.output.surface is not None)
        self.source_button.setEnabled(not controller.busy and not controller.editing and controller.source is not None)
        self.result_button.setEnabled(not controller.busy and not controller.editing and controller.output is not None)
        self.mesh_button.setEnabled(not controller.busy and not controller.editing and controller.source is not None)
        if not controller.busy and not controller.editing:
            self.refresh_mesh_summary()


class TopologyPageMixin:
    """Register the independent Topology inspector with the lazy page builder."""

    def _create_topology_page(self):
        scroll, _container, layout = self._make_scroll_page()
        from styles import get_topology_inspector_stylesheet
        _container.setObjectName("TopologyInspector")
        _container.setStyleSheet(get_topology_inspector_stylesheet())
        _, subtitle = self._add_mode_page_header(layout, TOPOLOGY_MODE, "Material distribution under loads and supports")
        self.app.topology_page = TopologyPage(self.app, layout)
        self.app.topology_page.scroll = scroll
        self.app.topology_workspace = self.app.topology_page.controller
        self.app.page_meta[TOPOLOGY_MODE] = {
            "inspector_subtitle": subtitle, "inspector_sections": self.app.topology_page.sections,
        }
        layout.addStretch()
        return scroll
