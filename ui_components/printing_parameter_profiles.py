"""Named printing parameters stored independently for each slicer profile."""

from hashlib import sha256
import json
from uuid import uuid4

from PySide6.QtCore import QSettings, QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QMenu, QMessageBox, QVBoxLayout, QWidget

from constants import C_BTN_BEIGE
from services.app_data_paths import app_data_file
from ui_components.command_button import configure_command_button


_PROFILE_TOOLTIP = "Print settings are saved automatically for the active profile."


class PrintingParameterProfiles(QWidget):
    def __init__(self, builder, mode, apply_values, capture_values):
        super().__init__()
        path = app_data_file(f"{mode.lower()}_printing_parameters.ini")
        self.settings = QSettings(str(path), QSettings.Format.IniFormat)
        self.apply_values = apply_values
        self.capture_values = capture_values
        self.key = None
        self.active = "default"
        self.profiles = {}
        self.restoring = False
        self.selector = builder._make_combo([])
        self.selector.setFixedWidth(190)
        self.selector.setAccessibleName("Print Settings Profile")
        self.selector.setToolTip(_PROFILE_TOOLTIP)
        self.selector.currentIndexChanged.connect(self._select)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        label = QLabel("Print Settings Profile")
        label.setBuddy(self.selector)
        layout.addWidget(label)
        row = QHBoxLayout()
        layout.addLayout(row)
        row.setSpacing(5)
        row.addWidget(self.selector)
        manage = builder._make_action_button("Manage", C_BTN_BEIGE)
        manage.setAccessibleName("Manage print settings profiles")
        menu = QMenu(manage)
        self.save_action = menu.addAction("Save As", self._copy)
        self.rename_action = menu.addAction("Rename", self._rename)
        self.delete_action = menu.addAction("Delete", self._delete)
        self._sync_manage_actions()
        manage.setMenu(menu)
        configure_command_button(manage, width=96)
        row.addWidget(manage)
        row.addStretch()

    def activate(self, context):
        key = sha256(json.dumps(context, ensure_ascii=False).encode("utf-8")).hexdigest()
        if key == self.key:
            return
        self.key = key
        try:
            saved = json.loads(self.settings.value(key, "{}", str))
        except ValueError:
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        profiles = saved.get("profiles")
        self.profiles = {
            key: item for key, item in profiles.items()
            if isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("values"), dict)
        } if isinstance(profiles, dict) else {}
        self.profiles.setdefault("default", {"name": "Default", "values": {}})
        self.active = saved.get("active", "default")
        if not isinstance(self.active, str) or self.active not in self.profiles:
            self.active = "default"
        self._refresh()
        self._restore()

    def record(self, key, value):
        if self.key is None or self.restoring:
            return
        values = self.profiles[self.active]["values"]
        if key not in values or values[key] != value:
            values[key] = value
            self._save()

    def _save(self):
        self.settings.setValue(self.key, json.dumps({"active": self.active, "profiles": self.profiles}, ensure_ascii=False))

    def _refresh(self):
        with QSignalBlocker(self.selector):
            self.selector.clear()
            for identifier, profile in self.profiles.items():
                self.selector.addItem(profile["name"], identifier)
            self.selector.setCurrentIndex(self.selector.findData(self.active))
        self._sync_manage_actions()

    def _sync_manage_actions(self):
        self.save_action.setEnabled(self.key is not None)
        editable = self.key is not None and self.active != "default"
        self.rename_action.setEnabled(editable)
        self.delete_action.setEnabled(editable)

    def _restore(self):
        self.restoring = True
        try:
            self.apply_values(self.profiles[self.active]["values"])
        finally:
            self.restoring = False

    def _select(self, _index):
        identifier = self.selector.currentData()
        if identifier in self.profiles:
            self.active = identifier
            self._sync_manage_actions()
            self._restore()
            self._save()

    def _copy(self):
        self._name_profile("Save Print Settings", copy=True)

    def _rename(self):
        self._name_profile("Rename Print Settings", copy=False)

    def _delete(self):
        key, identifier = self.key, self.active
        if key is None or identifier == "default" or identifier not in self.profiles:
            return
        name = self.profiles[identifier]["name"]
        answer = QMessageBox.question(
            self, "Delete Print Settings", f"Delete the print settings profile '{name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes or (self.key, self.active) != (key, identifier):
            return
        del self.profiles[identifier]
        self.active = "default"
        self._refresh()
        self._restore()
        self._save()

    def _name_profile(self, title, *, copy):
        if self.key is None:
            return
        profile = self.profiles[self.active]
        name, accepted = QInputDialog.getText(self, title, "Profile name", text="" if copy else profile["name"])
        name = name.strip()
        if not accepted or not name:
            return
        if any(item["name"].casefold() == name.casefold() for identifier, item in self.profiles.items()
               if copy or identifier != self.active):
            self.selector.setToolTip("That profile name is already in use.")
            return
        if copy:
            self.active = uuid4().hex
            self.profiles[self.active] = {"name": name, "values": {**profile["values"], **self.capture_values()}}
        else:
            profile["name"] = name
        self.selector.setToolTip(_PROFILE_TOOLTIP)
        self._refresh()
        self._save()
