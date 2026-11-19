"""Main window composition for the isolated CAD prototype."""

from __future__ import annotations

from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMainWindow, QSplitter, QTabWidget, QVBoxLayout, QWidget
from services.window_size_state import bind_window_size_state

from .cad_boolean_operation import CadBooleanOperation
from .cad_export_service import CadExportService
from .cad_mesh_preparation import CadMeshPreparationService
from .cad_kernel import CadKernel
from .cad_recompute_service import CadRecomputeService
from .cad_viewport import CadViewport
from .command_ribbon import CommandRibbon
from .command_registry import FEATURE_TYPE_COMMANDS, PARAMETER_COMMANDS
from .constants import (
    BOOLEAN_CUT, BOOLEAN_INTERSECT, BOOLEAN_NEW_BODY, BOOLEAN_UNION, COMMAND_BOX,
    COMMAND_CHAMFER, COMMAND_CIRCLE, COMMAND_CUT, COMMAND_EXTRUDE,
    COMMAND_CYLINDER,
    COMMAND_FILLET, COMMAND_FINISH_SKETCH, COMMAND_FIT_VIEW,
    COMMAND_MOVE, COMMAND_RECTANGLE, COMMAND_SPHERE, COMMAND_START_SKETCH, LEFT_PANEL_WIDTH,
    COMMAND_RECOMPUTE, COMMAND_REDO, COMMAND_UNDO,
    COMMAND_LOFT, COMMAND_PATTERN, COMMAND_REVOLVE, COMMAND_SHELL, COMMAND_SWEEP,
    WINDOW_HEIGHT, WINDOW_MIN_HEIGHT, WINDOW_MIN_WIDTH, WINDOW_TITLE, WINDOW_WIDTH,
)
from .document import CadDocument
from .feature_tree_panel import FeatureTreePanel
from .models import ProfileKind
from .properties_panel import PropertiesPanel
from .sketch_controller import SketchInteractionController
from .styles import cad_workspace_stylesheet


class CadMainWindow(QMainWindow):
    """Coordinate the prototype ribbon, feature tree, properties, and viewport."""

    def __init__(
        self, document: CadDocument, cad_kernel: CadKernel,
        mesh_preparer: CadMeshPreparationService, recompute_service: CadRecomputeService,
        export_service: CadExportService,
    ) -> None:
        super().__init__()
        self.document = document
        self.cad_kernel = cad_kernel
        self.recompute_service = recompute_service
        self.export_service = export_service
        self.pending_command: str | None = None
        self.editing_identifier: str | None = None
        self.selected_face_identifier: int | None = None
        self._build_components(mesh_preparer)
        self._build_window()
        self._connect_selection()
        self._refresh_context()

    def closeEvent(self, event) -> None:
        """Release prototype viewport resources before closing."""
        self.viewport.finalize()
        super().closeEvent(event)

    def _build_components(self, mesh_preparer: CadMeshPreparationService) -> None:
        self.viewport = CadViewport(self.cad_kernel, mesh_preparer)
        self.feature_tree = FeatureTreePanel()
        self.properties = PropertiesPanel(self._apply_property_command, self._cancel_property_command)
        self.ribbon = CommandRibbon(self._command_callbacks())
        self.sketch = SketchInteractionController(self.document, self.viewport, self._refresh_context)

    def _build_window(self) -> None:
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.setMinimumSize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)
        self.setStyleSheet(cad_workspace_stylesheet())
        self.setCentralWidget(self._central_widget())
        self._build_menu()
        self.statusBar().showMessage("XY Plane selected. Start a sketch to begin.")
        bind_window_size_state(self, splitter=self.workspace_splitter)

    def _central_widget(self) -> QWidget:
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(6, 4, 6, 5)
        layout.setSpacing(5)
        layout.addWidget(self.ribbon)
        self.workspace_splitter = self._workspace_splitter()
        layout.addWidget(self.workspace_splitter, 1)
        return central

    def _workspace_splitter(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._manager_tabs())
        splitter.addWidget(self.viewport)
        splitter.setSizes([LEFT_PANEL_WIDTH, WINDOW_WIDTH - LEFT_PANEL_WIDTH])
        splitter.setStretchFactor(1, 1)
        return splitter

    def _manager_tabs(self) -> QTabWidget:
        self.manager_tabs = QTabWidget()
        self.manager_tabs.addTab(self.feature_tree, "Model")
        self.manager_tabs.addTab(self.properties, "Properties")
        self.manager_tabs.setMinimumWidth(230)
        self.manager_tabs.setMaximumWidth(390)
        return self.manager_tabs

    def _command_callbacks(self):
        return {
            COMMAND_START_SKETCH: self._start_sketch,
            COMMAND_RECTANGLE: lambda: self._activate_sketch_tool(ProfileKind.RECTANGLE),
            COMMAND_CIRCLE: lambda: self._activate_sketch_tool(ProfileKind.CIRCLE),
            COMMAND_FINISH_SKETCH: self._finish_sketch,
            COMMAND_EXTRUDE: lambda: self._begin_parameter_command(COMMAND_EXTRUDE),
            COMMAND_CUT: lambda: self._begin_parameter_command(COMMAND_CUT),
            COMMAND_FILLET: lambda: self._begin_parameter_command(COMMAND_FILLET),
            COMMAND_CHAMFER: lambda: self._begin_parameter_command(COMMAND_CHAMFER),
            COMMAND_BOX: lambda: self._begin_parameter_command(COMMAND_BOX),
            COMMAND_CYLINDER: lambda: self._begin_parameter_command(COMMAND_CYLINDER),
            COMMAND_SPHERE: lambda: self._begin_parameter_command(COMMAND_SPHERE),
            COMMAND_MOVE: lambda: self._begin_parameter_command(COMMAND_MOVE),
            COMMAND_UNDO: self._undo,
            COMMAND_REDO: self._redo,
            COMMAND_RECOMPUTE: self._recompute,
            COMMAND_REVOLVE: lambda: self._begin_parameter_command(COMMAND_REVOLVE),
            COMMAND_SWEEP: lambda: self._begin_parameter_command(COMMAND_SWEEP),
            COMMAND_LOFT: lambda: self._begin_parameter_command(COMMAND_LOFT),
            COMMAND_SHELL: lambda: self._begin_parameter_command(COMMAND_SHELL),
            COMMAND_PATTERN: lambda: self._begin_parameter_command(COMMAND_PATTERN),
            COMMAND_FIT_VIEW: self.viewport.fit_view,
        }

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction("New Document", self._reset_not_implemented)
        file_menu.addSeparator()
        file_menu.addAction("Export STEP...", self._export_step)
        file_menu.addAction("Export STEP with XDE Metadata...", self._export_xde_step)
        file_menu.addAction("Export 3MF...", self._export_3mf)
        file_menu.addSeparator()
        file_menu.addAction("Exit", self.close)
        view_menu = self.menuBar().addMenu("View")
        view_menu.addAction("Fit", self.viewport.fit_view)

    def _connect_selection(self) -> None:
        self.feature_tree.tree.itemSelectionChanged.connect(self._selection_changed)
        self.viewport.sketch_selected.connect(self._select_active_sketch)
        self.viewport.face_selected.connect(self._select_brep_face)

    def _selection_changed(self) -> None:
        identifier = self.feature_tree.selected_identifier()
        self.document.select_feature(identifier)
        self.viewport.set_sketch_selected(identifier == self.document.active_sketch_identifier())
        self._show_selected_properties(identifier)
        self._refresh_context()

    def _select_active_sketch(self) -> None:
        identifier = self.document.active_sketch_identifier()
        if identifier is not None:
            self.feature_tree.select_feature(identifier)

    def _select_brep_face(self, face_identifier: int) -> None:
        """Expose the exact BRep face mapped from a picked render triangle."""
        self.selected_face_identifier = face_identifier
        self.properties.show_hint(f"Face {face_identifier}", "Exact BRep face selected from viewport.")
        self.manager_tabs.setCurrentWidget(self.properties)
        self.statusBar().showMessage(f"Selected exact CAD Face {face_identifier}.")

    def _show_selected_properties(self, identifier: str | None) -> None:
        if identifier and identifier.startswith("plane:"):
            self.properties.show_hint("XY Plane", "Ready to create a planar sketch.")
            return
        definition = self.document.feature_definitions.get(identifier or "")
        command = FEATURE_TYPE_COMMANDS.get(definition.feature_type) if definition else None
        if definition is not None and command is not None:
            self._show_feature_definition(identifier, command)
            return
        label = identifier or "Nothing selected"
        self.properties.show_hint("Properties", label)

    def _show_feature_definition(self, identifier: str, command: str) -> None:
        definition = self.document.feature_definitions[identifier]
        self.editing_identifier = identifier
        self.properties.show_parameter(PARAMETER_COMMANDS[command])
        self.properties.set_parameter_values(definition.parameters)
        self.properties.set_result_mode(definition.result_mode)

    def _start_sketch(self) -> None:
        result = self.document.start_sketch()
        if not result.is_success:
            self._show_error(result.error)
            return
        self.viewport.enter_sketch_mode()
        name = self.document.active_sketch_name()
        self.properties.show_hint(name, "Choose Rectangle or Circle, then click two points.")
        self._sync_document(f"{name} opened on XY Plane.")

    def _activate_sketch_tool(self, kind: ProfileKind) -> None:
        self.sketch.activate(kind)
        self.statusBar().showMessage(f"{kind.value.title()}: click the first and second points.")

    def _finish_sketch(self) -> None:
        result = self.document.finish_sketch()
        if not result.is_success:
            self._show_error(result.error)
            return
        self.sketch.cancel()
        self._sync_document(f"{self.document.active_sketch_name()} finished. 3D features are available.")
        self._select_active_sketch()

    def _begin_parameter_command(self, identifier: str) -> None:
        self.pending_command = identifier
        self.editing_identifier = None
        profile_commands = (COMMAND_EXTRUDE, COMMAND_CUT, COMMAND_REVOLVE, COMMAND_SWEEP, COMMAND_LOFT)
        sketches = self.document.sketch_options() if identifier in profile_commands else ()
        selected = self.document.selected_identifier or self.document.active_sketch_identifier()
        self.properties.show_parameter(PARAMETER_COMMANDS[identifier], sketches, selected)
        self.manager_tabs.setCurrentWidget(self.properties)
        self.statusBar().showMessage(f"Set {PARAMETER_COMMANDS[identifier].title.lower()} parameters and confirm.")

    def _apply_property_command(self) -> None:
        if self.editing_identifier is not None:
            self._apply_feature_edit()
            return
        handlers = {
            COMMAND_EXTRUDE: self._apply_extrude,
            COMMAND_CUT: self._apply_cut,
            COMMAND_FILLET: self._apply_fillet,
            COMMAND_CHAMFER: self._apply_chamfer,
            COMMAND_BOX: lambda: self._apply_primitive(COMMAND_BOX),
            COMMAND_CYLINDER: lambda: self._apply_primitive(COMMAND_CYLINDER),
            COMMAND_SPHERE: lambda: self._apply_primitive(COMMAND_SPHERE),
            COMMAND_MOVE: self._apply_move,
            COMMAND_REVOLVE: lambda: self._apply_profile_feature(COMMAND_REVOLVE),
            COMMAND_SWEEP: lambda: self._apply_profile_feature(COMMAND_SWEEP),
            COMMAND_LOFT: lambda: self._apply_profile_feature(COMMAND_LOFT),
            COMMAND_SHELL: self._apply_shell,
            COMMAND_PATTERN: self._apply_pattern,
        }
        handler = handlers.get(self.pending_command)
        if handler is not None:
            handler()

    def _apply_feature_edit(self) -> None:
        identifier = self.editing_identifier
        definition = self.document.feature_definitions[identifier]
        mode = self.properties.result_mode() or None
        parameters = {**definition.parameters, **self.properties.parameter_values()}
        updated = self.document.update_feature_parameters(identifier, parameters, mode)
        if not updated.is_success:
            self._show_error(updated.error)
            return
        result = self.recompute_service.recompute(self.document.ordered_definitions())
        if not result.is_success:
            self.document.undo()
            self._show_error(result.error)
            return
        self.document.apply_recomputed_shape(result.value)
        self._render_document_shape()
        self._sync_document(f"{definition.feature_type} parameters recomputed.")

    def _apply_extrude(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            self._show_error("Select a closed sketch profile.")
            return
        value = self.properties.parameter_value()
        built = self.cad_kernel.extrude(profile, value, self.document.solid_shape)
        commit = partial(self.document.commit_extrude, depth_mm=value, profile=profile)
        self._commit_built_solid(built, commit, "Extrude")

    def _apply_cut(self) -> None:
        profile, solid = self._selected_profile(), self.document.solid_shape
        if profile is None or solid is None:
            self._show_error("Cut requires a solid and a selected closed sketch.")
            return
        value = self.properties.parameter_value()
        built = self.cad_kernel.cut(solid, profile, value)
        commit = partial(self.document.commit_cut, depth_mm=value, profile=profile)
        self._commit_built_solid(built, commit, "Cut")

    def _selected_profile(self):
        identifier = self.properties.selected_sketch_identifier()
        return self.document.profile_for_sketch(identifier)

    def _apply_fillet(self) -> None:
        self._apply_edge_feature("Fillet", self.cad_kernel.fillet)

    def _apply_chamfer(self) -> None:
        self._apply_edge_feature("Chamfer", self.cad_kernel.chamfer)

    def _apply_primitive(self, command: str) -> None:
        values = self.properties.parameter_values()
        tool = self._build_primitive(command, values)
        if not tool.is_success or tool.value is None:
            self._show_error(tool.error)
            return
        positioned = self.cad_kernel.translate(tool.value, _offset(values))
        result = self._combine_primitive(positioned)
        label = PARAMETER_COMMANDS[command].title
        mode = self.properties.result_mode()
        commit = partial(
            self.document.commit_primitive, feature_type=label, operation=mode, parameters=values,
        )
        self._commit_built_solid(result, commit, label)

    def _build_primitive(self, command: str, values: dict[str, float]):
        builders = {
            COMMAND_BOX: lambda: self.cad_kernel.create_box(values["width"], values["depth"], values["height"]),
            COMMAND_CYLINDER: lambda: self.cad_kernel.create_cylinder(values["radius"], values["height"]),
            COMMAND_SPHERE: lambda: self.cad_kernel.create_sphere(values["radius"]),
        }
        return builders[command]()

    def _combine_primitive(self, positioned):
        if not positioned.is_success or positioned.value is None:
            return positioned
        mode, base = self.properties.result_mode(), self.document.solid_shape
        if mode == BOOLEAN_NEW_BODY:
            return positioned
        if base is None:
            return type(positioned).fail("Create a base body before applying a Boolean result.")
        return self.cad_kernel.boolean(base, positioned.value, _boolean_operation(mode))

    def _apply_move(self) -> None:
        solid = self.document.solid_shape
        if solid is None:
            self._show_error("Move requires a solid.")
            return
        offset = _offset(self.properties.parameter_values())
        moved = self.cad_kernel.translate(solid, offset)
        self._commit_built_solid(moved, lambda shape: self.document.commit_translation(shape, offset), "Move")

    def _apply_profile_feature(self, command: str) -> None:
        profile = self._selected_profile()
        if profile is None:
            self._show_error("Select a closed sketch profile.")
            return
        values = self.properties.parameter_values()
        built = self._build_profile_feature(command, profile, values)
        label = PARAMETER_COMMANDS[command].title
        commit = partial(self.document.commit_advanced_feature, feature_type=label, parameters=values, profile=profile)
        self._commit_built_solid(built, commit, label)

    def _build_profile_feature(self, command: str, profile, values: dict[str, float]):
        operations = {
            COMMAND_REVOLVE: lambda: self.cad_kernel.revolve(profile, values["angle"]),
            COMMAND_SWEEP: lambda: self.cad_kernel.sweep(profile, values["length"], values["rise"]),
            COMMAND_LOFT: lambda: self.cad_kernel.loft(profile, values["height"], values["scale"]),
        }
        return operations[command]()

    def _apply_shell(self) -> None:
        solid, face = self.document.solid_shape, self.selected_face_identifier
        if solid is None or face is None:
            self._show_error("Select an exact BRep face before applying Shell.")
            return
        values = {**self.properties.parameter_values(), "face": float(face)}
        built = self.cad_kernel.shell(solid, values["thickness"], face)
        commit = partial(self.document.commit_advanced_feature, feature_type="Shell", parameters=values)
        self._commit_built_solid(built, commit, "Shell")

    def _apply_pattern(self) -> None:
        solid = self.document.solid_shape
        if solid is None:
            self._show_error("Pattern requires a solid.")
            return
        values = self.properties.parameter_values()
        built = self.cad_kernel.linear_pattern(solid, int(values["count"]), _offset(values))
        commit = partial(self.document.commit_advanced_feature, feature_type="Pattern", parameters=values)
        self._commit_built_solid(built, commit, "Pattern")

    def _apply_edge_feature(self, feature_type, operation) -> None:
        solid = self.document.solid_shape
        if solid is None:
            self._show_error(f"{feature_type} requires a solid.")
            return
        value = self.properties.parameter_value()
        built = operation(solid, value)
        commit = partial(self.document.commit_edge_feature, feature_type=feature_type, size_mm=value)
        self._commit_built_solid(built, commit, feature_type)

    def _commit_built_solid(self, built, commit, feature_type: str) -> None:
        if not built.is_success or built.value is None:
            self._show_error(built.error)
            return
        committed = commit(built.value)
        if not committed.is_success:
            self._show_error(committed.error)
            return
        rendered = self.viewport.show_solid(built.value)
        if not rendered.is_success:
            self._show_error(rendered.error)
            return
        self.pending_command = None
        self.manager_tabs.setCurrentWidget(self.feature_tree)
        self._sync_document(f"{feature_type} created with exact CAD; render mesh: {rendered.value}.")

    def _cancel_property_command(self) -> None:
        self.pending_command = None
        self.manager_tabs.setCurrentWidget(self.feature_tree)
        self.statusBar().showMessage("Feature command cancelled.")

    def _undo(self) -> None:
        self._restore_history(self.document.undo(), "Undo")

    def _redo(self) -> None:
        self._restore_history(self.document.redo(), "Redo")

    def _restore_history(self, result, label: str) -> None:
        if not result.is_success:
            self._show_error(result.error)
            return
        self._render_document_shape()
        self._sync_document(f"{label} completed.")

    def _recompute(self) -> None:
        result = self.recompute_service.recompute(self.document.ordered_definitions())
        if not result.is_success:
            self._show_error(result.error)
            return
        self.document.apply_recomputed_shape(result.value)
        self._render_document_shape()
        self._sync_document("Feature history recomputed with exact CAD.")

    def _render_document_shape(self) -> None:
        if self.document.solid_shape is None:
            self.viewport.clear_solid()
            return
        rendered = self.viewport.show_solid(self.document.solid_shape)
        if not rendered.is_success:
            self._show_error(rendered.error)

    def _sync_document(self, message: str) -> None:
        self.feature_tree.sync_features(self.document.features)
        self._refresh_context()
        self.statusBar().showMessage(message)

    def _refresh_context(self) -> None:
        self.ribbon.update_context(self.document.command_context())
        active = self.sketch.active_kind.value if self.sketch.active_kind else None
        self.ribbon.set_active_tool(active)

    def _show_error(self, error: str | None) -> None:
        self.statusBar().showMessage(error or "The command failed.")

    def _reset_not_implemented(self) -> None:
        self.statusBar().showMessage("Restart main2.py to create a fresh CadBurg document.")

    def _export_step(self) -> None:
        self._export_with_dialog("Export exact STEP", "STEP CAD (*.step)", self.export_service.export_step)

    def _export_xde_step(self) -> None:
        operation = partial(self.export_service.export_xde_step, name=self._export_name())
        self._export_with_dialog("Export XDE STEP", "STEP CAD (*.step)", operation)

    def _export_3mf(self) -> None:
        operation = partial(self.export_service.export_3mf, name=self._export_name())
        self._export_with_dialog("Export manufacturing 3MF", "3MF Mesh (*.3mf)", operation)

    def _export_with_dialog(self, title: str, file_filter: str, operation) -> None:
        shape = self.document.solid_shape
        if shape is None:
            self._show_error("Create a solid before exporting.")
            return
        filename, _selected = QFileDialog.getSaveFileName(self, title, self._export_name(), file_filter)
        if not filename:
            return
        result = operation(Path(filename), shape)
        message = f"Exported: {result.value}" if result.is_success else result.error
        self.statusBar().showMessage(message or "Export failed.")

    def _export_name(self) -> str:
        return self.document.features[-1].name if self.document.features else "Gitterburg_CAD"


def _offset(values: dict[str, float]) -> tuple[float, float, float]:
    return values.get("x", 0.0), values.get("y", 0.0), values.get("z", 0.0)


def _boolean_operation(mode: str) -> CadBooleanOperation:
    operations = {
        BOOLEAN_UNION: CadBooleanOperation.UNION,
        BOOLEAN_CUT: CadBooleanOperation.DIFFERENCE,
        BOOLEAN_INTERSECT: CadBooleanOperation.INTERSECTION,
    }
    return operations[mode]
