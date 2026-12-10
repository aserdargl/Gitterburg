"""Keep the grouped inspector's single-line controls at one height."""

from weakref import WeakSet

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import (
    QAbstractSpinBox, QComboBox, QLabel, QLineEdit, QPushButton, QToolButton, QWidget,
)
from shiboken6 import isValid

from .collapsible_group_box import CollapsibleGroupBox, StaticSectionGroupBox
from .gui_slices import drain_slices
from .form_controls import FORM_CONTROL_HEIGHT
from .inspector_typography import enforce_inspector_font

INSPECTOR_CONTROL_HEIGHT = FORM_CONTROL_HEIGHT
FORM_LABEL_MIN_WIDTH = "inspectorFormLabelMinimumWidth"
KEEP_CONTROL_HEIGHT = "inspectorKeepControlHeight"
CONTROL_TYPES = (QAbstractSpinBox, QComboBox, QLineEdit, QPushButton, QToolButton)
STRUCTURE_EVENTS = (QEvent.Type.ChildAdded, QEvent.Type.ChildPolished)
STYLE_EVENTS = (QEvent.Type.StyleChange, QEvent.Type.FontChange)


class InspectorControlHeights(QObject):
    """Size controls on a grouped inspector page."""

    def __init__(self, root: QWidget, grouped_content: QWidget, *, defer_sync: bool = False) -> None:
        super().__init__(root)
        self.root = root
        self.grouped_content = grouped_content
        self._syncing = False
        self._watched_widgets = WeakSet()
        self._form_hosts = WeakSet()
        self._pending_branches = WeakSet()
        self._pending_widgets = WeakSet()
        self._pending_forms = WeakSet()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._sync_pending)
        if not defer_sync:
            self.sync()

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if self._syncing:
            return False
        if kind == QEvent.Type.ParentChange and not self._owns_widget(watched):
            for widget in (watched, *watched.findChildren(QWidget)):
                widget.removeEventFilter(self)
                self._watched_widgets.discard(widget)
                self._form_hosts.discard(widget)
            return False
        if watched is self.root and kind == QEvent.Type.Hide:
            self.timer.stop()
            return False
        if kind in STRUCTURE_EVENTS:
            self._pending_branches.add(watched)
        elif kind in STYLE_EVENTS:
            self._pending_widgets.add(watched)
        elif kind == QEvent.Type.LayoutRequest and watched in self._form_hosts:
            self._pending_forms.add(watched)
        elif watched is not self.root or kind != QEvent.Type.Show:
            return False
        if (not self.timer.isActive() and self.root.isVisible()
                and (self._pending_branches or self._pending_widgets or self._pending_forms)):
            self.timer.start(0)
        return False

    def sync(self) -> None:
        """Size controls already present and those inserted by form actions."""
        if not self._syncing:
            drain_slices(self.sync_steps())

    def sync_steps(self):
        self._syncing = True
        try:
            yield from self._sync_control_steps()
        finally:
            self._syncing = False

    def _sync_control_steps(self):
        for widget in (self.root, *self.root.findChildren(QWidget)):
            self._sync_widget(widget)
            yield
        panels = self.grouped_content.layout()
        for index in range(panels.count()):
            panel = panels.itemAt(index).widget()
            self._form_hosts.add(panel)
            self._align_form_labels(panel.layout())
            yield

    def _sync_pending(self):
        branches = list(self._pending_branches)
        widgets = dict.fromkeys(self._pending_widgets)
        forms = list(self._pending_forms)
        self._pending_branches.clear()
        self._pending_widgets.clear()
        self._pending_forms.clear()
        self._syncing = True
        try:
            for branch in branches:
                if self._owns_widget(branch):
                    widgets.update(dict.fromkeys(branch.findChildren(QWidget)))
            for widget in widgets:
                if self._owns_widget(widget):
                    self._sync_widget(widget)
            for form in forms:
                if self._owns_widget(form):
                    self._align_form_labels(self._form_layout(form))
        finally:
            self._syncing = False

    def _owns_widget(self, widget):
        return isValid(widget) and (widget is self.root or self.root.isAncestorOf(widget))

    def _sync_widget(self, widget):
        new_widget = widget not in self._watched_widgets
        if new_widget:
            widget.installEventFilter(self)
            self._watched_widgets.add(widget)
        enforce_inspector_font(widget)
        if (isinstance(widget, CONTROL_TYPES) and not widget.property(KEEP_CONTROL_HEIGHT)
                and not self._is_internal_editor(widget)):
            bounds = (widget.minimumHeight(), widget.maximumHeight())
            if bounds != (INSPECTOR_CONTROL_HEIGHT, INSPECTOR_CONTROL_HEIGHT):
                widget.setFixedHeight(INSPECTOR_CONTROL_HEIGHT)
        if isinstance(widget, (CollapsibleGroupBox, StaticSectionGroupBox)) and self.grouped_content.isAncestorOf(widget):
            self._form_hosts.add(widget)
            widget.use_compact_header()
            self._align_form_labels(self._form_layout(widget))

    @staticmethod
    def _form_layout(widget):
        return widget.content_layout() if isinstance(widget, CollapsibleGroupBox) else widget.layout()

    def _align_form_labels(self, layout) -> None:
        labels = []
        for index in range(layout.count()):
            row = layout.itemAt(index).widget()
            if row is None:
                continue
            labels.extend(
                label for label in row.children()
                if isinstance(label, QLabel) and label.property(FORM_LABEL_MIN_WIDTH) is not None
            )
        width = max((max(label.sizeHint().width(), label.property(FORM_LABEL_MIN_WIDTH)) for label in labels), default=0)
        for label in labels:
            if label.minimumWidth() != width:
                label.setMinimumWidth(width)

    @staticmethod
    def _is_internal_editor(widget: QWidget) -> bool:
        return isinstance(widget, QLineEdit) and isinstance(widget.parentWidget(), (QAbstractSpinBox, QComboBox))
