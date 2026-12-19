"""Independent branches of the same generator reuse the application's single property editor."""

from PySide6.QtCore import QSignalBlocker, Qt
from .truss_modifiers import restore_editors
from services.truss_chain import accepts

ROLE = Qt.UserRole + 1


class LatticeInstances:
    def __init__(self, panel):
        self.panel = panel
        self.app = panel.app

    @staticmethod
    def prefixes(mode):
        extra = {"Stochastic Foam": "Stochastic_", "Voronoi Cell": "Voronoi_"}
        return (mode + "_", extra.get(mode, mode + "_"))

    def capture(self, mode):
        panel = self.panel
        branch = panel.items[mode]
        values = {key: self.app._serialize_widget_value(widget)
                  for key, widget in self.app.inputs.items() if key.startswith(self.prefixes(mode))}
        return {
            "mode": mode,
            "inputs": values,
            "morphology": (self.app.tpms_morphology, self.app.tpms_solid_phase)
                          if panel.main_tab[0] == "tpms" else None,
            "keys": list(panel.features[mode]),
            "names": {k: v for k, v in panel.names.items() if k.startswith(mode + "/")},
            "title": branch.text(0),
            "enabled": [branch.child(i).checkState(0) == Qt.Checked for i in range(branch.childCount())],
            "gradient": panel.gradient_state(),
            "editors": panel.editor_state(mode),
            "system": self.app.page_builder._coordinate_system_for_mode(mode),
        }

    def parked(self, mode=None):
        root = self.panel.root
        return [(index, item) for index in range(root.childCount())
                if (item := root.child(index)).data(0, ROLE) is not None
                and (mode is None or item.data(0, Qt.UserRole)[0] == mode)]

    def snapshot(self):
        return [{"position": index, "state": item.data(0, ROLE)} for index, item in self.parked()]

    def restore(self, branches):
        panel = self.panel
        with QSignalBlocker(panel.tree):
            for saved in branches:
                state = saved["state"]
                mode = state.get("mode", "Normal")
                if mode not in panel.items or not panel.can_duplicate(mode):
                    continue
                item = panel._item(panel.root, mode, "")
                item.setText(0, state["title"])
                item.setData(0, ROLE, state)
                for key, enabled in zip(state["keys"], state["enabled"]):
                    if key not in ("Twist", "Sandwich", "Boundary") and not accepts(mode, key):
                        continue
                    child = panel._item(item, mode, key)
                    child.setText(0, state["names"].get(mode + "/" + key, key))
                    child.setCheckState(0, Qt.Checked if enabled else Qt.Unchecked)
                panel.root.removeChild(item)
                panel.root.insertChild(min(saved["position"], panel.root.childCount()), item)
                item.setExpanded(True)

    def duplicate(self, mode="Normal"):
        panel = self.panel
        with QSignalBlocker(panel.tree):
            original = panel.items[mode]
            state = self.capture(mode)
            original.setData(0, ROLE, state)
            panel.items.pop(mode)
            panel.names[mode + "/"] = f'{panel.label(mode)} {len(self.parked(mode)) + 1}'
            panel._refresh(mode)
            panel.tree.setCurrentItem(panel.items[mode])
        panel._focus(mode, "")

    def activate(self, branch):
        panel = self.panel
        state = branch.data(0, ROLE)
        if state is None:
            return
        mode = branch.data(0, Qt.UserRole)[0]
        panel.busy = True
        try:
            with QSignalBlocker(panel.tree):
                if mode in panel.items:
                    panel.items[mode].setData(0, ROLE, self.capture(mode))
                panel.items[mode] = branch
                branch.setData(0, ROLE, None)
                panel.features[mode] = list(state["keys"])
                panel.names = {k: v for k, v in panel.names.items() if not k.startswith(mode + "/")}
                panel.names.update(state["names"])
                if state.get("morphology"):
                    self.app._set_tpms_morphology(*state["morphology"])
                selector = self.app.coordinate_system_selectors.get(mode)
                if selector is not None:
                    selector.set_current_system(state["system"])
                for key, value in state["inputs"].items():
                    if key.startswith(self.prefixes(mode)) and key in self.app.inputs:
                        self.app._apply_widget_value(self.app.inputs[key], value)
                restore_editors(panel, mode, state["keys"], state.get("editors", {}))
                if mode == "Normal" and "Gradient" in state["keys"]:
                    panel.restore_gradient(state["gradient"])
                if "Twist" in state["keys"] and mode in self.app.twist_controls:
                    active = state["enabled"][state["keys"].index("Twist")]
                    self.app.twist_controls[mode]["group"].setChecked(active)
        finally:
            panel.busy = False
        panel.sync()
        self.app.clear_feature_render()
        self.app.schedule_live_preview(mode)
