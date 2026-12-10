"""Name the current experiment matrix from ordered fixed and variable factors."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFormLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout,
)

from services.sample_naming import sample_name
from services.window_size_state import bind_window_size_state
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.sample_naming_styles import doe_stylesheet


class DoeRenameDialog(QDialog):
    def __init__(self, parent, batch):
        super().__init__(parent)
        self.setObjectName("DoeRename")
        self.setWindowTitle(batch.t("Numuneleri yeniden adland\u0131r", "Rename samples"))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(500, 345)
        self.setStyleSheet(doe_stylesheet())
        self.batch = batch
        self.plan = batch.plan
        self.original_rule = batch.rule
        self.pickers = []
        self.labels = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        form = QFormLayout()
        form.setVerticalSpacing(3)
        layout.addLayout(form)
        for variable, title in ((False, batch.t("Sabit parametreler", "Fixed parameters")),
                                (True, batch.t("De\u011fi\u015fken parametreler", "Variable parameters"))):
            combo = _NoScrollComboBox()
            combo.setFixedSize(150, 25)
            for axis in self.plan.axes:
                factor = batch.parameter_editor.factors.get(axis.key)
                varies = len(axis.values) > 1 or (factor is not None and factor.variable.isChecked())
                if varies != variable:
                    continue
                value = str(axis.values[0])
                caption = axis.label if variable else f"{axis.label} - {value[:24]}"
                self.labels[axis.key] = caption
                combo.addItem(caption, axis.key)
            combo.setPlaceholderText(batch.t("Parametre se\xe7in", "Select parameter"))
            combo.setCurrentIndex(-1)
            label = QLabel(title)
            label.setBuddy(combo)
            combo.setAccessibleName(title)
            add = self._button(batch.t("Ekle", "Add"), lambda combo=combo: self.add_part(combo.currentData()))
            combo.currentIndexChanged.connect(self.refresh)
            self.pickers.append((combo, add))
            actions = QHBoxLayout()
            actions.addWidget(combo)
            actions.addWidget(add)
            actions.addStretch()
            form.addRow(label, actions)

        layout.addWidget(QLabel(batch.t("Adland\u0131rma s\u0131ras\u0131", "Naming order")))
        self.order = QListWidget()
        self.order.setFlow(QListWidget.Flow.LeftToRight)
        self.order.setWrapping(False)
        self.order.setFixedHeight(36)
        self.order.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.order.setDragDropOverwriteMode(False)
        layout.addWidget(self.order)
        edits = QHBoxLayout()
        edits.addWidget(self._button(batch.t("Sola ta\u015f\u0131", "Move left"), lambda: self.move_part(-1)))
        edits.addWidget(self._button(batch.t("Sa\u011fa ta\u015f\u0131", "Move right"), lambda: self.move_part(1)))
        edits.addWidget(self._button(batch.t("Kald\u0131r", "Remove"), self.remove_part))
        edits.addStretch()
        layout.addLayout(edits)
        layout.addWidget(QLabel(batch.t("\xd6nizleme", "Preview")))
        self.preview = QListWidget()
        self.preview.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.preview, 1)
        self.warning = QLabel(batch.t("Baz\u0131 numune adlar\u0131 tekrarlan\u0131yor.", "Some sample names repeat."))
        layout.addWidget(self.warning)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = self._button(batch.t("Vazge\xe7", "Cancel"), self.reject)
        self.apply = self._button(batch.t("Uygula", "Apply"), self.accept)
        self.apply.setObjectName("DoePrimary")
        width = max(cancel.sizeHint().width(), self.apply.sizeHint().width())
        for button in (cancel, self.apply):
            button.setFixedWidth(width)
            actions.addWidget(button)
        layout.addLayout(actions)
        self.order.model().rowsMoved.connect(self.refresh)
        for field in self.original_rule.get("fields", []):
            self.add_part(field["key"])
        self.refresh()
        bind_window_size_state(self)

    @staticmethod
    def _button(label, callback):
        button = QPushButton(label)
        button.setFixedHeight(25)
        button.setAutoDefault(False)
        button.clicked.connect(lambda: callback())
        return button

    def rule(self):
        saved_labels = {field["key"]: field.get("label") for field in self.original_rule.get("fields", [])}
        factor_labels = {axis.key: axis.label for axis in self.plan.axes}
        keys = [self.order.item(row).data(Qt.ItemDataRole.UserRole) for row in range(self.order.count())]
        return {**self.original_rule, "fields": [{"key": key, "label": saved_labels.get(key) or factor_labels[key]}
                                                for key in keys]}

    def refresh(self, *_):
        rule = self.rule()
        used = {field["key"] for field in rule["fields"]}
        for combo, add in self.pickers:
            add.setEnabled(combo.currentData() is not None and combo.currentData() not in used)
        self.preview.clear()
        names = [
            sample_name(rule, self.plan.values(row)) if used else f"EXP-{row + 1:04d}"
            for row in range(min(self.plan.count, 5))
        ]
        self.preview.addItems(names)
        self.warning.setVisible(len(set(names)) != len(names))

    def add_part(self, key):
        if key not in self.labels:
            return
        item = QListWidgetItem(self.labels[key])
        item.setData(Qt.ItemDataRole.UserRole, key)
        self.order.addItem(item)
        self.order.setCurrentItem(item)
        self.refresh()

    def move_part(self, delta):
        row = self.order.currentRow()
        target = row + delta
        if row >= 0 and 0 <= target < self.order.count():
            self.order.insertItem(target, self.order.takeItem(row))
            self.order.setCurrentRow(target)
            self.refresh()

    def remove_part(self):
        row = self.order.currentRow()
        if row >= 0:
            self.order.takeItem(row)
            self.refresh()
