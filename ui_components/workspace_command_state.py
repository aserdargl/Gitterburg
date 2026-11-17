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
        from .texture_actions_dock import apply_workspace, preview_workspace
        self.preview_shortcut = QShortcut(QKeySequence("F5"), owner)
        self.preview_shortcut.setAutoRepeat(False)
        self.preview_shortcut.activated.connect(lambda: preview_workspace(owner) if not self.busy() and owner.sticky_preview_btn.isVisible() else None)
        self.generate_shortcut = QShortcut(QKeySequence("Ctrl+Return"), owner)
        self.generate_shortcut.setAutoRepeat(False)
        self.generate_shortcut.activated.connect(lambda: apply_workspace(owner) if owner.sticky_generate_btn.isEnabled() else None)

    def busy(self):
        owner = self.owner
        lifecycle = getattr(owner, "generation_lifecycle", None)
        topology = getattr(owner, "topology_workspace", None)
        return bool((lifecycle and lifecycle.has_active_thread())
                    or (topology and topology.busy)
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
        if busy:
            text = ("Durduruluyor..." if is_tr else "Stopping...") if self.cancelling else UI_LABELS[owner.current_language]["stop_operation"]
        elif owner.current_mode == "Topology Optimization":
            text = "Optimize"
        elif owner.current_mode in ("Texture Studio", "Pattern"):
            text = "Uygula" if is_tr else "Apply"
        else:
            text = UI_LABELS[owner.current_language]["generate"]
        if button.text() != text:
            button.setText(text)
        role = "stop" if busy else "primary"
        if button.property(COMMAND_ROLE_PROPERTY) != role:
            button.setProperty(COMMAND_ROLE_PROPERTY, role)
            refresh_command_button(button)
        if busy:
            button.setEnabled(not self.cancelling)
        elif getattr(self, "_was_busy", False):
            button.setEnabled(True)
            page = getattr(owner, "topology_page", None)
            if page is not None and owner.current_mode == "Topology Optimization":
                page.sync_actions()
        self._was_busy = busy
