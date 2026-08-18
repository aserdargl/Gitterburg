"""Own contextual, non-modal validation feedback for Live inputs."""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QHBoxLayout, QWidget

from .live_input_validation_constants import (
    LIVE_INPUT_ERROR_MARGIN_HORIZONTAL_PX,
    LIVE_INPUT_ERROR_MARGIN_VERTICAL_PX,
    LIVE_INPUT_ERROR_MAX_WIDTH,
    LIVE_INPUT_ERROR_OBJECT_NAME,
    LIVE_INPUT_ERROR_OFFSET_PX,
    LIVE_INPUT_INVALID_PROPERTY,
)


class LiveInputValidationController(QObject):
    """Display one validation message beside the latest edited Live input."""

    def __init__(self) -> None:
        super().__init__()
        self._targets: dict[str, QWidget] = {}
        self._mode: str | None = None
        self._popup: QFrame | None = None

    def track(self, mode: str, widget: QWidget) -> None:
        """Remember the input responsible for the next Live preview request."""
        previous = self._targets.get(mode)
        if previous is not widget:
            self.clear(mode)
            widget.destroyed.connect(lambda _obj=None, name=mode: self._forget(name))
        self._targets[mode] = widget

    def show_error(self, mode: str, message: str) -> bool:
        """Show a non-modal error beside the tracked input when available."""
        target = self._targets.get(mode)
        if target is None or not target.isVisible():
            return False
        if self._mode is not None:
            self.clear(self._mode)
        self._set_invalid(target, True)
        self._mode = mode
        self._popup = self._create_popup(message)
        self._show_beside(self._popup, target)
        return True

    def clear(self, mode: str) -> None:
        """Close a mode's message and restore its input appearance."""
        target = self._targets.get(mode)
        if target is not None:
            self._set_invalid(target, False)
        if self._mode == mode and self._popup is not None:
            self._popup.close()
            self._popup = None
            self._mode = None

    def _forget(self, mode: str) -> None:
        self._targets.pop(mode, None)
        if self._mode == mode and self._popup is not None:
            self._popup.close()
            self._popup = None
            self._mode = None

    def _create_popup(self, message: str) -> QFrame:
        popup = QFrame(None, Qt.WindowType.ToolTip)
        popup.setObjectName(LIVE_INPUT_ERROR_OBJECT_NAME)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        layout = self._popup_layout(popup)
        layout.addWidget(self._message_label(message, popup))
        return popup

    def _popup_layout(self, popup: QFrame) -> QHBoxLayout:
        layout = QHBoxLayout(popup)
        layout.setContentsMargins(
            LIVE_INPUT_ERROR_MARGIN_HORIZONTAL_PX,
            LIVE_INPUT_ERROR_MARGIN_VERTICAL_PX,
            LIVE_INPUT_ERROR_MARGIN_HORIZONTAL_PX,
            LIVE_INPUT_ERROR_MARGIN_VERTICAL_PX,
        )
        return layout

    def _message_label(self, message: str, parent: QWidget) -> QLabel:
        label = QLabel(message, parent)
        label.setWordWrap(True)
        label.setMaximumWidth(LIVE_INPUT_ERROR_MAX_WIDTH)
        return label

    def _show_beside(self, popup: QFrame, target: QWidget) -> None:
        position = target.mapToGlobal(QPoint(target.width() + LIVE_INPUT_ERROR_OFFSET_PX, 0))
        popup.adjustSize()
        popup.move(self._bounded_position(popup, target, position))
        popup.show()
        popup.raise_()

    def _bounded_position(self, popup: QFrame, target: QWidget, position: QPoint) -> QPoint:
        screen = QApplication.screenAt(position) or QApplication.primaryScreen()
        if screen is None:
            return position
        bounds = screen.availableGeometry()
        if position.x() + popup.width() <= bounds.right():
            return position
        left = target.mapToGlobal(QPoint(-popup.width() - LIVE_INPUT_ERROR_OFFSET_PX, 0))
        return QPoint(max(bounds.left(), left.x()), position.y())

    @staticmethod
    def _set_invalid(widget: QWidget, invalid: bool) -> None:
        widget.setProperty(LIVE_INPUT_INVALID_PROPERTY, invalid)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()
