"""Send committed products to RustMech without requiring it to be running."""
from copy import deepcopy

from PySide6.QtWidgets import QInputDialog

from services.design_exchange import publish_design


class RustMechTransferMixin:
    def send_to_rustmech(self):
        is_tr = self.current_language == "TR"
        name, accepted = QInputDialog.getText(
            self, "RustMech", "Tasarim adi:" if is_tr else "Design name:",
            text=self._lattice_export_filename("Gitterburg design").rsplit(".", 1)[0])
        if not accepted or not name.strip():
            return
        action = lambda: self._start_rustmech_transfer(name.strip())
        if self.current_mode == "Topology Optimization":
            output = getattr(self.topology_workspace, "output", None)
            if output is None or output.surface is None or not self.topology_workspace.page.export_button.isEnabled():
                self.status.setText("Generate a valid topology result before sending to RustMech.")
                return
            action()
        elif self._has_independent_step_product():
            action()
        else:
            self.ensure_product_for_action(action)

    def _start_rustmech_transfer(self, name):
        from services.mesh_export_constants import MESH_EXPORT_FORMAT_STL
        model, mesh = self._current_export_sources()
        if self.current_mode == "Topology Optimization":
            model, mesh = None, self.topology_workspace.output.surface
        if model is None and mesh is None:
            self.status.setText("No committed geometry is available to send.")
            return
        # Read widgets on the GUI thread; the export worker only sees snapshots.
        parameters = deepcopy(self.collect_project_state())
        parameters["source_mode"] = self.current_mode
        if mesh is not None:
            mesh = mesh.copy(deep=True)

        def write(path):
            self._export_current_mesh_files(str(path), model, mesh, MESH_EXPORT_FORMAT_STL)

        self._start_background_task(
            "rustmech-transfer", "Sending design to RustMech...",
            lambda: publish_design(name, write, parameters),
            self._rustmech_transfer_finished,
            lambda reason: self._report_error("RustMech transfer failed: {reason}",
                                             "RustMech", "Design could not be sent.", reason),
            (getattr(self, "sticky_output_btn", None),),
        )

    def _rustmech_transfer_finished(self, manifest):
        self.status.setText(
            f"RustMech Tasarim Havuzu'na gonderildi: {manifest['name']}"
            if self.current_language == "TR" else
            f"Sent to RustMech Design Pool: {manifest['name']}")
