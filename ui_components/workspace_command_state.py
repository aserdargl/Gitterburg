"""Keep cancellation in the primary command's fixed slot across workspaces."""

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QKeySequence, QShortcut

from localization import UI_LABELS
from .command_button import refresh_command_button
from .command_bar_constants import COMMAND_ROLE_PROPERTY


class WorkspaceCommandState(QObject):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.cancelling = False
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.sync)
        self.timer.start()
        from .texture_actions_dock import apply_workspace
        self.generate_shortcut = QShortcut(QKeySequence("Ctrl+Return"), owner)
        self.generate_shortcut.setAutoRepeat(False)
        self.generate_shortcut.activated.connect(lambda: apply_workspace(owner) if owner.sticky_generate_btn.isEnabled() else None)

    def busy(self):
        owner = self.owner
        lifecycle = getattr(owner, "generation_lifecycle", None)
        return bool((lifecycle and lifecycle.has_active_thread())
                    or (hasattr(owner, "spinner") and not owner.spinner.isHidden()))

    def stop(self):
        if not self.busy() or self.cancelling:
            return
        self.cancelling = True
        self.owner.stop_active_operations()
        self.sync()

    def sync(self):
        owner = self.owner
        button = owner.sticky_generate_btn
        busy = self.busy()
        if not busy:
            self.cancelling = False
        is_tr = owner.current_language == "TR"
        fdm = getattr(owner, "orca_slicer_controls", None) if owner.current_mode == "FDM" else None
        gcode = fdm is not None and fdm.gcode_workflow
        if busy:
            text = ("Durduruluyor..." if is_tr else "Stopping...") if self.cancelling else UI_LABELS[owner.current_language]["stop_operation"]
        elif owner.current_mode == "SLA":
            text = "Dilimle" if is_tr else "Slice"
        elif owner.current_mode == "FDM":
            text = ("Dilimle" if is_tr else "Slice") if gcode else ("FDM Modeli" if is_tr else "FDM Model")
        elif owner.current_mode in ("Texture Studio", "Pattern"):
            text = "Uygula" if is_tr else "Apply"
        else:
            text = UI_LABELS[owner.current_language]["generate"]
        if button.text() != text:
            button.setText(text)
        tooltip = ""
        if gcode and not busy:
            tooltip = fdm.slice_button.toolTip()
        elif owner.current_mode == "FDM" and not busy:
            tooltip = (
                "STL olarak dışa aktarılabilen katmanlı bir FDM modeli üret."
                if is_tr else "Generate layered FDM geometry for STL export."
            )
        if button.toolTip() != tooltip:
            button.setToolTip(tooltip)
        if fdm is not None:
            owner.fdm_actions_group.setVisible(not gcode)
        output = getattr(owner, "sticky_output_btn", None)
        if output is not None and output.isHidden() != gcode:
            output.setVisible(not gcode)
        role = "stop" if busy else "primary"
        if button.property(COMMAND_ROLE_PROPERTY) != role:
            button.setProperty(COMMAND_ROLE_PROPERTY, role)
            refresh_command_button(button)
        if busy:
            button.setEnabled(not self.cancelling)
        elif owner.current_mode == "SLA":
            controls = getattr(owner, "sla_slicer_controls", None)
            button.setEnabled(controls is not None and controls.ready())
        elif fdm is not None:
            button.setEnabled(not gcode or fdm.slice_button.isEnabled())
        elif getattr(self, "_was_busy", False):
            button.setEnabled(True)
        self._was_busy = busy
