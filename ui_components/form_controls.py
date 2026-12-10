"""Shared dimensions and unit labels for desktop form fields."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QComboBox, QDoubleSpinBox, QFileDialog,
    QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QSpinBox, QWidget,
)

from .native_workbench import apply_native_form_size


FORM_CONTROL_WIDTH = 104
FORM_CONTROL_HEIGHT = 25
FORM_UNIT_SPACING = 1
KEEP_FORM_WIDTH = "keepFormWidth"
OPTIONAL_NUMERIC_TEXT = "optionalNumericText"
_QT_MAX_WIDGET_SIZE = (1 << 24) - 1
_NUMERIC_STEPPERS = (QSpinBox, QDoubleSpinBox)
_FORM_TYPES = (QAbstractSpinBox, QComboBox, QLineEdit)


def _has_own_layout(widget):
    if isinstance(widget, QLineEdit) and isinstance(widget.parentWidget(), (QAbstractSpinBox, QComboBox)):
        return True
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, (QAbstractItemView, QFileDialog)):
            return True
        if parent.isWindow():
            break
        parent = parent.parentWidget()
    return False


def apply_default_form_size(widget):
    """Respect dimensions set by the screen and keep long selectors content-sized."""
    if apply_native_form_size(widget, FORM_CONTROL_WIDTH, FORM_CONTROL_HEIGHT) or _has_own_layout(widget):
        return
    if widget.minimumHeight() == 0 and widget.maximumHeight() == _QT_MAX_WIDGET_SIZE:
        widget.setFixedHeight(FORM_CONTROL_HEIGHT)
    if widget.property(KEEP_FORM_WIDTH) or widget.minimumWidth() or widget.maximumWidth() != _QT_MAX_WIDGET_SIZE:
        return
    if isinstance(widget, QComboBox) and widget.sizeHint().width() > FORM_CONTROL_WIDTH:
        return
    widget.setFixedWidth(FORM_CONTROL_WIDTH)


class _FormControlSizing(QObject):
    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Polish and isinstance(watched, _FORM_TYPES):
            apply_default_form_size(watched)
        return False


def install_form_control_sizing(app):
    """Size controls when Qt polishes them, including lazy pages and dialogs."""
    if getattr(app, "_form_control_sizing", None) is None:
        app._form_control_sizing = _FormControlSizing(app)
        app.installEventFilter(app._form_control_sizing)


def with_stepper_unit(stepper, unit=None, *, unit_column=0):
    """Place the unit against the right edge while keeping the original stepper."""
    if unit is None:
        unit = stepper.suffix() if isinstance(stepper, _NUMERIC_STEPPERS) else ""
    unit = unit.strip()
    if not unit and not unit_column:
        return stepper
    if isinstance(stepper, _NUMERIC_STEPPERS):
        stepper.setSuffix("")
    return _StepperWithUnit(stepper, unit, unit_column)


class _StepperWithUnit(QWidget):
    def __init__(self, stepper, unit, unit_column):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.unit_label = QLabel(unit)
        self.unit_label.setTextFormat(Qt.TextFormat.PlainText)
        self.unit_label.setMinimumWidth(unit_column)
        self.unit_label.setEnabled(stepper.isEnabled())
        if unit and not stepper.accessibleDescription():
            stepper.setAccessibleDescription(unit)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(FORM_UNIT_SPACING)
        row.addWidget(stepper)
        row.addWidget(self.unit_label)
        self.setFocusProxy(stepper)
        stepper.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.EnabledChange:
            self.unit_label.setEnabled(watched.isEnabled())
        elif event.type() in (QEvent.Type.ShowToParent, QEvent.Type.HideToParent):
            self.unit_label.setVisible(not watched.isHidden())
        return False
