"""Own the single contextual slider used by Live mode parameters."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QLineEdit, QPushButton, QVBoxLayout

from .bound_slider_row import BoundSliderRow, create_bound_slider_row
from .inline_live_slider_constants import (
    INLINE_LIVE_LABEL_TOOLTIP,
    INLINE_LIVE_POPUP_MARGIN_PX,
    INLINE_LIVE_POPUP_OFFSET_PX,
    INLINE_LIVE_POPUP_WIDTH,
)


@dataclass(frozen=True)
class InlineLiveSliderBinding:
    """Describe one numeric input exposed through the contextual slider."""

    mode: str
    source: QLineEdit
    label_text: str
    minimum: float
    maximum: float
    scale: float
    integer: bool
    font_px: int
    format_value: Callable[[float, bool], str]
    schedule_preview: Callable[[], None]
    is_enabled: Callable[[], bool]


class InlineLiveSliderController(QObject):
    """Show at most one Live slider and close it through popup semantics."""

    def __init__(self) -> None:
        super().__init__()
        self._bindings: dict[QLabel | QPushButton, InlineLiveSliderBinding] = {}
        self._popup: QFrame | None = None
        self._active_row: BoundSliderRow | None = None

    def bind(self, trigger: QLabel | QPushButton, binding: InlineLiveSliderBinding) -> None:
        """Bind a parameter label or mode button to the shared Live slider."""
        self._bindings[trigger] = binding
        trigger.installEventFilter(self)
        trigger.destroyed.connect(lambda _obj=None, item=trigger: self._bindings.pop(item, None))
        if isinstance(trigger, QPushButton):
            trigger.setToolTip("Click to switch between density and thickness. Right-click to adjust with Live enabled.")
        else:
            trigger.setToolTip(INLINE_LIVE_LABEL_TOOLTIP)
            self._set_label_enabled(trigger, binding.is_enabled())

    def set_mode_enabled(self, mode: str, enabled: bool) -> None:
        """Expose click affordance for one mode's registered labels."""
        for trigger, binding in self._bindings.items():
            if binding.mode == mode and isinstance(trigger, QLabel):
                self._set_label_enabled(trigger, enabled)
        if not enabled:
            self.close()

    def _set_label_enabled(self, label: QLabel, enabled: bool) -> None:
        cursor = Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor
        label.setCursor(cursor)

    def eventFilter(self, watched, event) -> bool:
        """Open the slider on a label click or right-click of a mode button."""
        binding = self._bindings.get(watched)
        if binding is None or event.type() != QEvent.Type.MouseButtonPress:
            return False
        if not binding.is_enabled():
            return False
        if isinstance(watched, QPushButton) and event.button() != Qt.MouseButton.RightButton:
            return False
        self._open(watched, binding)
        return True

    def close(self) -> None:
        """Close and release the current contextual slider."""
        if self._popup is not None:
            self._popup.close()
        self._popup = None
        self._active_row = None

    def _open(self, trigger: QLabel | QPushButton, binding: InlineLiveSliderBinding) -> None:
        self.close()
        popup = self._create_popup()
        row = self._create_row(binding)
        popup.layout().addWidget(row.widget)
        self._popup = popup
        self._active_row = row
        self._show_below_trigger(popup, trigger)

    def _create_popup(self) -> QFrame:
        popup = QFrame(None, Qt.WindowType.Popup)
        popup.setObjectName("InlineLiveSliderPopup")
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        popup.setFixedWidth(INLINE_LIVE_POPUP_WIDTH)
        layout = QVBoxLayout(popup)
        layout.setContentsMargins(*(INLINE_LIVE_POPUP_MARGIN_PX,) * 4)
        popup.destroyed.connect(lambda _obj=None, item=popup: self._release_popup(item))
        return popup

    def _release_popup(self, popup: QFrame) -> None:
        if self._popup is popup:
            self._popup = None
            self._active_row = None

    def _create_row(self, binding: InlineLiveSliderBinding) -> BoundSliderRow:
        return create_bound_slider_row(
            binding.source, binding.label_text, binding.minimum, binding.maximum,
            binding.scale, binding.integer, binding.font_px, binding.format_value,
            binding.schedule_preview,
        )

    def _show_below_trigger(self, popup: QFrame, trigger: QLabel | QPushButton) -> None:
        position = trigger.mapToGlobal(QPoint(0, trigger.height() + INLINE_LIVE_POPUP_OFFSET_PX))
        popup.move(self._bounded_position(popup, position))
        popup.show()
        popup.raise_()

    def _bounded_position(self, popup: QFrame, position: QPoint) -> QPoint:
        screen = QApplication.screenAt(position) or QApplication.primaryScreen()
        if screen is None:
            return position
        bounds = screen.availableGeometry()
        x_pos = min(position.x(), bounds.right() - popup.width())
        return QPoint(max(bounds.left(), x_pos), position.y())
