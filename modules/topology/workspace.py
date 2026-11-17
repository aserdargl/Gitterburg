"""General topology workspace controller with independent source/result state."""
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QTimer
from services.file_dialog_history import get_open_file_name, get_save_file_name

from services.import_geometry import load_imported_geometry
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.result import Result
from services.topology_models import COORDINATE_SELECTION, TOPOLOGY_MODE, TopologyOutput
from services.topology_domain import prepare_topology_mesh
from services.topology_optimizer import TopologyOptimizer, load_topology_backend
from ui_components.topology_region_dialog import TopologyRegionDialog
from ui_components.topology_viewport import TopologyViewport
from ui_components.topology_worker import TopologyWorker
from ui_components.topology_picker import TopologyPicker


class TopologyWorkspace(QObject):
    """Own source selection, parameters, lifecycle and export independently."""

    def __init__(self, app, page, optimizer_factory=None, importer=load_imported_geometry):
        super().__init__(app)
        self.app, self.page = app, page
        self.viewport = TopologyViewport(app)
        self.picker = TopologyPicker(app, self.viewport, self._selection_picked)
        self.viewport.selection = self.picker
        self.viewport.on_leave = self.cancel_region_edit
        self.source = None
        self.output = None
        self.mesh_preview = None
        self.worker = None
        self._closing = False
        self._preparing = False
        self._optimizer_factory = optimizer_factory or (lambda: TopologyOptimizer(load_topology_backend()))
        self._importer = importer
        self.regions = []
        self._region_dialog = None
        self._region_index = None

    @property
    def busy(self):
        return self.worker is not None or self._preparing

    @property
    def editing(self):
        """Return whether a modeless region editor owns source-entity selection."""
        return self._region_dialog is not None

    def import_model(self):
        """Import CAD/mesh files through the application's existing reader."""
        path = get_open_file_name(self.app, "Import topology solid", "", IMPORT_GEOMETRY_FILTER)
        if path:
            self.import_path(path)

    def import_path(self, path):
        """Run the potentially expensive import in the workspace worker."""
        if self.busy or self.editing:
            return
        def operation(progress, cancelled):
            progress(0, "Importing geometry...", None)
            model = self._importer(path)
            return Result.ok((model.mesh, model.name))
        self._start(operation, self._import_completed)

    def use_current_model(self):
        """Copy the current generated mesh without replacing the generated product."""
        if self.busy or self.editing:
            return
        mesh = getattr(self.app, "current_mesh", None)
        if mesh is None:
            self.page.status.setText("Generate a model in another tab first, or import a solid.")
            return
        self.set_source(mesh, "Current model")

    def set_source(self, mesh, name):
        """Replace only topology-owned state after a successful import."""
        if not mesh.n_cells:
            self.page.status.setText("The imported model is empty.")
            return
        self.cancel_region_edit()
        snapshot = mesh.copy(deep=True)
        self._preparing = True

        def prepare():
            return snapshot.extract_surface(algorithm="dataset_surface").triangulate().clean()

        def commit(surface):
            self._preparing = False
            self._commit_source(surface, name)

        def failed(reason):
            self._preparing = False
            self.page.status.setText(f"Source preparation failed: {reason}")
            self.page.sync_actions()

        self.app.submit_background("topology-source", prepare, commit, failed, status="Preparing topology source...")

    def _commit_source(self, mesh, name):
        self.source = mesh
        self.picker.set_source(self.source)
        self.output = None
        self.mesh_preview = None
        self.regions = []
        self.page.source_label.setText(f"{name}\n{mesh.n_cells:,} surface cells | geometry units: mm")
        self.page.source_label.setToolTip(str(mesh.bounds))
        self.page.result_label.setText("Define fixed and force regions, then optimize.")
        self.page.progress.setValue(0)
        self.page.status.setText("Source loaded. Region bounds use percentages of the source XYZ box.")
        if self.app.current_mode == TOPOLOGY_MODE:
            self.app.status.setText("Source loaded. Assign regions by coordinates or model selection.")
        self._refresh_regions()
        self.viewport.show(self.source, reset_camera=True)
        self.page.sync_actions()
        self.page.refresh_mesh_summary()

    def _import_completed(self, result):
        if result.is_success:
            self.set_source(*result.value)
        else:
            self.page.status.setText(result.error)

    def edit_region(self, existing=False):
        """Add or edit a spatial boundary/keep-out selection."""
        if self.busy:
            return
        if self.editing:
            self._region_dialog.raise_()
            return
        index = self.page.region_list.currentRow()
        if existing and index < 0:
            return
        dialog = TopologyRegionDialog(self.app, self.regions[index] if existing else None)
        self._region_dialog = dialog
        self._region_index = index if existing else None
        dialog.accepted.connect(self._accept_region)
        dialog.finished.connect(self._finish_region_edit)
        dialog.selection_mode_changed.connect(self._edit_selection_method)
        dialog.picking_changed.connect(self._set_picking)
        dialog.selection_cleared.connect(self._clear_picked_selection)
        dialog.selection_method.setEnabled(self.source is not None)
        if self.source is not None:
            self.viewport.show(self.source)
        dialog.show()
        dialog.move(self.app.left_panel.mapToGlobal(QPoint(8, 12)))
        self.page.sync_actions()
        self._edit_selection_method(dialog.selection_method.currentText())

    def _accept_region(self):
        region = self._region_dialog.region()
        if self._region_index is not None:
            self.regions[self._region_index] = region
        else:
            self.regions.append(region)
            self._region_index = len(self.regions) - 1
        self.invalidate_output()
        self._refresh_regions()
        self.page.region_list.setCurrentRow(self._region_index)

    def _finish_region_edit(self, _result):
        dialog, self._region_dialog = self._region_dialog, None
        self._region_index = None
        self.picker.stop()
        if dialog is not None:
            dialog.deleteLater()
        self.viewport.show(self.source)
        self.highlight_region(self.page.region_list.currentRow())
        self.page.sync_actions()

    def cancel_region_edit(self):
        """Cancel a draft and release picking before leaving/changing the source."""
        if self._region_dialog is not None:
            self._region_dialog.reject()

    def _edit_selection_method(self, method):
        if not self.editing:
            return
        enabled = method != COORDINATE_SELECTION
        if self._region_dialog.pick_button.isChecked() != enabled:
            self._region_dialog.pick_button.setChecked(enabled)
        else:
            self._set_picking(enabled)

    def _set_picking(self, enabled):
        if not self.editing:
            return
        if enabled and self.source is not None:
            self.picker.start(self._region_dialog.region())
        else:
            self.picker.stop()
            self.picker.set_region(self._region_dialog.region())

    def _clear_picked_selection(self):
        if self.editing:
            self.picker.set_region(self._region_dialog.region())

    def _selection_picked(self, region):
        if self.editing:
            self._region_dialog.set_selection(region)

    def highlight_region(self, index):
        """Show exactly the source entities used by a saved assignment."""
        if not self.editing:
            self.picker.set_region(self.regions[index] if 0 <= index < len(self.regions) else None)

    def remove_region(self):
        """Remove the selected boundary condition and invalidate old results."""
        if self.busy or self.editing:
            return
        index = self.page.region_list.currentRow()
        if index >= 0:
            self.regions.pop(index)
            self.invalidate_output()
            self._refresh_regions()

    def _refresh_regions(self):
        self.page.region_list.clear()
        for region in self.regions:
            box = "  ".join(f"{axis}:{region.bounds[2*i]*100:g}-{region.bounds[2*i+1]*100:g}%" for i, axis in enumerate("XYZ"))
            description = box if region.selection == COORDINATE_SELECTION else f"{region.selection} | {len(region.point_ids) or len(region.edges) or len(region.face_ids)} selected"
            self.page.region_list.addItem(f"{region.kind} | {description}")
            self.page.region_list.item(self.page.region_list.count()-1).setToolTip(f"{region.selection}\n{box}\nTotal force: {region.force} N")

    def invalidate_output(self):
        """Prevent stale exports after editing settings or constraints."""
        if self.output is not None:
            self.output = None
            self.page.result_label.setText("Settings changed. Run optimization again.")
        if hasattr(self.page, "export_button"):
            self.page.sync_actions()

    def optimize(self):
        """Snapshot the source, settings and regions for an asynchronous run."""
        if self.busy or self.editing or self.source is None:
            return
        settings = self.page.settings()
        source, regions = self.source.copy(deep=False), tuple(self.regions)
        self.output = None
        self.page.result_label.setText("Optimization in progress...")
        def operation(progress, cancelled):
            return self._optimizer_factory().run(source.copy(deep=True), settings, regions, progress, cancelled)
        self._start(operation, self._optimization_completed)

    def invalidate_mesh(self):
        """Discard a preview when sizing changes, preserving source assignments."""
        self.mesh_preview = None
        self.invalidate_output()
        if self.viewport.mesh is not None and "TopologyMeshPreview" in self.viewport.mesh.field_data:
            self.viewport.show(self.source)
        self.page.refresh_mesh_summary()

    def preview_mesh(self):
        """Prepare the exact solver grid asynchronously, without requiring loads."""
        if self.busy or self.editing or self.source is None:
            return
        source, settings = self.source.copy(deep=False), self.page.settings()
        self._preparing = True
        self.page.progress.setValue(0)
        self.page.progress.setFormat("%p%")
        self.page.reveal_section("Results")
        self.page.sync_actions()

        def operation(cancelled, report):
            def progress(percent, text, _preview):
                report(f"{percent}|{text}")
            result = prepare_topology_mesh(source.copy(deep=True), settings, progress=progress, cancelled=cancelled)
            if not result.is_success:
                return result, None
            surface = result.value.mesh.extract_surface(algorithm="dataset_surface")
            surface.field_data["TopologyMeshPreview"] = [1]
            return result, surface

        def progress(message):
            percent, text = message.split("|", 1)
            self._progress(int(percent), text, None)

        def commit(result):
            self._preparing = False
            self._mesh_completed(result)
            self.page.sync_actions()

        def failed(reason):
            self._preparing = False
            self._mesh_completed((Result.fail(reason), None))
            self.page.sync_actions()

        self.app.submit_background("topology-prepare", operation, commit, failed, progress,
                                   reports_progress=True, status="Preparing topology mesh...")

    def _mesh_completed(self, prepared):
        result, surface = prepared
        self.page.reveal_section("Results")
        if not result.is_success:
            self._progress(self.page.progress.value(), result.error, None)
            self.page.progress.setFormat("Cancelled" if "cancelled" in result.error.lower() else "Failed")
            return
        self.mesh_preview = result.value
        self.viewport.show(surface)
        message = f"Mesh ready: {result.value.mesh.n_cells:,} HEX8 elements | {result.value.mesh.n_points:,} nodes."
        self._progress(100, message, None)
        self.page.refresh_mesh_summary()

    def _start(self, operation, handler):
        if self.busy:
            return
        self.worker = TopologyWorker(operation, self)
        self.worker.progress.connect(self._progress)
        self.worker.completed.connect(handler)
        self.worker.finished.connect(self._finished)
        self.page.progress.setValue(0)
        self.page.progress.setFormat("%p%")
        self.page.reveal_section("Results")
        self.page.sync_actions()
        self.worker.start()

    def _progress(self, percent, text, preview):
        self.page.progress.setValue(percent)
        self.page.status.setText(text)
        if self.app.current_mode == TOPOLOGY_MODE:
            self.app.status.setText(text)
        if preview is not None:
            self.viewport.show(preview)

    def _optimization_completed(self, result):
        if not result.is_success:
            self.output = None
            self.page.status.setText(result.error)
            self.page.result_label.setText("No completed result.")
            self.page.progress.setFormat("Cancelled" if "cancelled" in result.error.lower() else "Failed")
            if self.app.current_mode == TOPOLOGY_MODE:
                self.app.status.setText(result.error)
                QTimer.singleShot(0, lambda: self.page.scroll.ensureWidgetVisible(self.page.status))
            return
        self.output: TopologyOutput = result.value
        self.page.progress.setValue(100)
        output = self.output
        text = f"Retained solid: {output.retained_fraction:.1%} | mass: {output.mass_grams:.4g} g\nIterations: {len(output.history)}"
        if output.final_compliance is not None:
            text += f"\nMax displacement: {output.max_displacement:.5g} mm\nCompliance: {output.initial_compliance:.5g} -> {output.final_compliance:.5g} N mm"
        self.page.result_label.setText(text)
        self.page.status.setText(output.message)
        if self.app.current_mode == TOPOLOGY_MODE:
            self.app.status.setText(output.message)
            QTimer.singleShot(0, lambda: self.page.scroll.ensureWidgetVisible(self.page.result_label))
        self.viewport.show(output.surface if output.surface is not None else output.density_mesh)

    def _finished(self):
        worker, self.worker = self.worker, None
        worker.deleteLater()
        self.page.sync_actions()
        if self._closing:
            QTimer.singleShot(0, self.app.close)

    def cancel(self):
        """Cancel safely at the next solver/geometry boundary."""
        if self._preparing:
            self.app.cancel_background_key("topology-prepare")
            self.app.cancel_background_key("topology-source")
            self._preparing = False
            self.page.status.setText("Topology operation cancelled.")
            self.page.sync_actions()
        if self.worker is not None:
            self.worker.cancel()
            self.page.status.setText("Cancelling after the current calculation...")
            if self.app.current_mode == TOPOLOGY_MODE:
                self.app.status.setText(self.page.status.text())

    def prepare_close(self):
        """Delay window destruction until the worker has released native resources."""
        self.cancel_region_edit()
        if not self.busy:
            self.picker.stop()
            return True
        if self._preparing and self.worker is None:
            self.cancel()
            return True
        self._closing = True
        self.cancel()
        return False

    def preview_source(self):
        self.viewport.show(self.source, reset_camera=True)

    def preview_result(self):
        if self.output is not None:
            self.viewport.show(self.output.surface if self.output.surface is not None else self.output.density_mesh, reset_camera=True)

    def export_result(self):
        """Export only the current, connected and reanalyzed topology solid."""
        if self.busy or self.output is None or self.output.surface is None:
            return
        path = get_save_file_name(self.app, "Export topology solid", "topology.stl", "STL (*.stl)")
        if not path:
            return
        if Path(path).suffix.lower() != ".stl":
            path += ".stl"
        surface = self.output.surface.copy(deep=True)
        self.app.submit_background(
            "topology-export", lambda: surface.save(path),
            lambda _result: self.page.status.setText(f"Exported {Path(path).name}"),
            lambda reason: self.page.status.setText(f"Export failed: {reason}"),
            status="Exporting topology solid...",
        )
