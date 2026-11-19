"""Keep the grouped inspector's single-line controls at one height."""

from weakref import WeakSet

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import (
    QAbstractSpinBox, QComboBox, QLabel, QLineEdit, QPushButton, QToolButton, QWidget,
)

from .collapsible_group_box import CollapsibleGroupBox
from .inspector_typography import enforce_inspector_font

INSPECTOR_CONTROL_HEIGHT = 25
FORM_LABEL_MIN_WIDTH = "inspectorFormLabelMinimumWidth"
CONTROL_TYPES = (QAbstractSpinBox, QComboBox, QLineEdit, QPushButton, QToolButton)
UPDATE_EVENTS = (QEvent.Type.ChildAdded, QEvent.Type.ChildPolished, QEvent.Type.LayoutRequest, QEvent.Type.StyleChange, QEvent.Type.FontChange)


class InspectorControlHeights(QObject):
    """Size controls on a grouped inspector page."""

    def __init__(self, root: QWidget, grouped_content: QWidget) -> None:
        super().__init__(root)
        self.root = root
        self.grouped_content = grouped_content
        self._syncing = False
        self._watched_widgets = WeakSet()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.sync)
        root.installEventFilter(self)
        self._watched_widgets.add(root)
        self.sync()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.root:
            if event.type() == QEvent.Type.Show:
                self.timer.start(0)
            elif event.type() == QEvent.Type.Hide:
                self.timer.stop()
        if not self._syncing and event.type() in UPDATE_EVENTS and isinstance(watched, QWidget):
            if not self.timer.isActive() and self.root.isVisible() and (watched is self.root or self.root.isAncestorOf(watched)):
                self.timer.start(0)
        return False

    def sync(self) -> None:
        """Size controls already present and those inserted by form actions."""
        self._syncing = True
        try:
            self._sync_controls()
        finally:
            self._syncing = False

    def _sync_controls(self) -> None:
        enforce_inspector_font(self.root)
        for widget in self.root.findChildren(QWidget):
            # Observe this inspector only. An application-wide filter also
            # inspected every event while unrelated lazy pages were built.
            if widget not in self._watched_widgets:
                widget.installEventFilter(self)
                self._watched_widgets.add(widget)
            enforce_inspector_font(widget)
            if not isinstance(widget, CONTROL_TYPES) or self._is_internal_editor(widget):
                continue
            bounds = (widget.minimumHeight(), widget.maximumHeight())
            if bounds != (INSPECTOR_CONTROL_HEIGHT, INSPECTOR_CONTROL_HEIGHT):
                widget.setFixedHeight(INSPECTOR_CONTROL_HEIGHT)
        for group in self.grouped_content.findChildren(CollapsibleGroupBox):
            group.use_compact_header()
            self._align_form_labels(group.layout())
        panels = self.grouped_content.layout()
        for index in range(panels.count()):
            self._align_form_labels(panels.itemAt(index).widget().layout())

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
