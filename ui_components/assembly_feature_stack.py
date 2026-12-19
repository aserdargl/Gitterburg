"""Ordered, optional features for the Advanced Assembly inspector."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QPushButton

from constants import C_BORDER
from ui_components.button_styles import menu_popup_style


ASSEMBLY_FEATURE_ORDER_KEY = "Advanced_feature_order"
ASSEMBLY_FEATURES = ("Gradient", "Hybrid", "Twist")
FEATURE_TITLES = {"Gradient": "Gradient", "Hybrid": "Hybrid Regions", "Twist": "Twist Parameters"}


class AssemblyFeatureStack:
    """Keep the visible feature groups and their saved execution order in sync."""

    def build_steps(self, app, layout, groups, toggles, on_change):
        self.app = app
        self.layout = layout
        self.groups = groups
        self.toggles = toggles
        self.on_change = on_change
        self.order_field = QLineEdit()
        self.order_field.hide()
        app.inputs[ASSEMBLY_FEATURE_ORDER_KEY] = self.order_field

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background: {C_BORDER}; border: none;")
        layout.addWidget(divider)

        add_button = QPushButton("Add Feature")
        add_button.setFixedHeight(28)
        menu = QMenu(add_button)
        menu.setStyleSheet(menu_popup_style())
        for name in ASSEMBLY_FEATURES:
            menu.addAction(name, lambda selected=name: self.add(selected))
        add_button.setMenu(menu)
        row = QHBoxLayout()
        row.addWidget(add_button)
        row.addStretch()
        layout.addLayout(row)
        self.add_button = add_button
        self.button_row = row
        self.first_group_index = layout.count()
        yield

        for name in ASSEMBLY_FEATURES:
            group = groups[name]
            remove_button = QPushButton("Remove")
            remove_button.setFixedSize(72, 25)
            remove_button.clicked.connect(lambda _checked=False, selected=name: self.remove(selected))
            remove_row = QHBoxLayout()
            remove_row.addStretch()
            remove_row.addWidget(remove_button)
            group.layout().insertLayout(0, remove_row)
            group.hide()
            layout.addWidget(group)
            toggles[name].toggled.connect(lambda checked, selected=name: self._on_toggle(selected, checked))
            yield
        self.order_field.textChanged.connect(self._restore_order)

    def order(self) -> list[str]:
        """Return the selected features in execution order."""
        return [name for name in self.order_field.text().split(",") if name in ASSEMBLY_FEATURES]

    def add(self, name: str) -> None:
        if name in ASSEMBLY_FEATURES and name not in self.order():
            self.set_order([*self.order(), name])

    def remove(self, name: str) -> None:
        self.set_order([item for item in self.order() if item != name])

    def _on_toggle(self, name: str, checked: bool) -> None:
        self.add(name) if checked else self.remove(name)

    def _restore_order(self, text: str) -> None:
        self.set_order(text.split(","))

    def set_order(self, requested) -> None:
        """Apply a saved or newly selected sequence without duplicating features."""
        order = list(dict.fromkeys(name for name in requested if name in ASSEMBLY_FEATURES))
        for name in ASSEMBLY_FEATURES:
            toggle = self.toggles[name]
            toggle.blockSignals(True)
            toggle.setChecked(name in order)
            toggle.blockSignals(False)
            self.layout.removeWidget(self.groups[name])
        for index, name in enumerate(order):
            self.groups[name].setTitle(f"{index + 1}. {FEATURE_TITLES[name]}")
            self.layout.insertWidget(self.first_group_index + index, self.groups[name])
        for name in ASSEMBLY_FEATURES:
            if name not in order:
                self.layout.addWidget(self.groups[name])
            self.groups[name].setVisible(name in order)
        text = ",".join(order)
        if self.order_field.text() != text:
            self.order_field.blockSignals(True)
            self.order_field.setText(text)
            self.order_field.blockSignals(False)
        self.on_change()
        tree = getattr(self.app, "family_trees", {}).get(getattr(self.app, "current_main_tab", None))
        if tree is not None:
            tree.assembly_changed(order)
