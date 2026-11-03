from __future__ import annotations

import logging

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget

from .app_bootstrap_components import is_qt_object_deleted
from .bound_slider_row_constants import (
    BOUND_SLIDER_HEIGHT_PX,
    BOUND_SLIDER_LABEL_WIDTH_PX,
    BOUND_SLIDER_ROW_SPACING_PX,
    BOUND_SLIDER_VALUE_WIDTH_PX,
)
from .custom_widgets import _NoScrollSlider


logger = logging.getLogger(__name__)

SliderValueFormatter = Callable[[float, bool], str]
PreviewScheduler = Callable[[], None]


@dataclass(frozen=True)
class BoundSliderRow:
    """Widgets created for a text-bound slider control row."""

    widget: QWidget
    slider: _NoScrollSlider
    value_label: QLabel


@dataclass(frozen=True)
class _BoundSliderSyncState:
    source: QLineEdit
    slider: _NoScrollSlider
    value_label: QLabel
    minimum: float
    maximum: float
    scale: float
    integer: bool
    format_value: SliderValueFormatter
    schedule_preview: PreviewScheduler


def create_bound_slider_row(
    source: QLineEdit,
    label_text: str,
    minimum: float,
    maximum: float,
    scale: float,
    integer: bool,
    font_px: int,
    format_value: SliderValueFormatter,
    schedule_preview: PreviewScheduler,
) -> BoundSliderRow:
    """Create a slider row synchronized with a text input."""
    row_widget = QWidget()
    row = _create_row_layout(row_widget)
    label = _create_label(label_text, font_px)
    slider = _create_slider(minimum, maximum, scale)
    value_label = _create_value_label(font_px)
    _connect_bound_slider(source, slider, value_label, minimum, maximum, scale, integer, format_value, schedule_preview)
    row.addWidget(label)
    row.addWidget(slider, stretch=1)
    row.addWidget(value_label)
    return BoundSliderRow(row_widget, slider, value_label)


def _create_row_layout(row_widget: QWidget) -> QHBoxLayout:
    row = QHBoxLayout(row_widget)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(BOUND_SLIDER_ROW_SPACING_PX)
    return row


def _create_label(label_text: str, font_px: int) -> QLabel:
    label = QLabel(label_text)
    label.setFixedWidth(BOUND_SLIDER_LABEL_WIDTH_PX)
    label.setStyleSheet(f"font-size: {font_px}px; font-weight: 600;")
    return label


def _create_slider(minimum: float, maximum: float, scale: float) -> _NoScrollSlider:
    slider = _NoScrollSlider(Qt.Orientation.Horizontal)
    slider.setRange(int(round(minimum * scale)), int(round(maximum * scale)))
    slider.setFixedHeight(BOUND_SLIDER_HEIGHT_PX)
    return slider


def _create_value_label(font_px: int) -> QLabel:
    value_label = QLabel()
    value_label.setFixedWidth(BOUND_SLIDER_VALUE_WIDTH_PX)
    value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    value_label.setStyleSheet(f"font-size: {font_px}px;")
    return value_label


def _connect_bound_slider(
    source: QLineEdit,
    slider: _NoScrollSlider,
    value_label: QLabel,
    minimum: float,
    maximum: float,
    scale: float,
    integer: bool,
    format_value: SliderValueFormatter,
    schedule_preview: PreviewScheduler,
) -> None:
    state = _BoundSliderSyncState(source, slider, value_label, minimum, maximum, scale, integer, format_value, schedule_preview)

    def sync_from_edit(_text: str = "") -> None:
        _sync_from_edit(state)

    def sync_from_slider(raw_value: int) -> None:
        _sync_from_slider(state, raw_value)

    source.textChanged.connect(sync_from_edit)
    slider.valueChanged.connect(sync_from_slider)
    slider.destroyed.connect(lambda _obj=None: _disconnect_text_signal(source, sync_from_edit))
    source.destroyed.connect(lambda _obj=None: _disconnect_slider_signal(slider, sync_from_slider))
    sync_from_edit()


def _sync_from_edit(state: _BoundSliderSyncState) -> None:
    if _has_deleted_widgets(state.source, state.slider, state.value_label):
        return
    numeric = _clamp_value(_source_number(state.source, state.minimum), state.minimum, state.maximum)
    slider_value = int(round(numeric * state.scale))
    _set_widget_value(state.slider, slider_value)
    state.value_label.setText(state.format_value(numeric, state.integer))


def _sync_from_slider(state: _BoundSliderSyncState, raw_value: int) -> None:
    if _has_deleted_widgets(state.source, state.slider, state.value_label):
        return
    numeric = _clamp_value(raw_value / state.scale, state.minimum, state.maximum)
    text_value = state.format_value(numeric, state.integer)
    _set_widget_text(state.source, text_value)
    state.value_label.setText(text_value)
    state.schedule_preview()


def _source_number(source: QLineEdit, fallback: float) -> float:
    try:
        return float(source.text())
    except (TypeError, ValueError):
        return fallback


def _clamp_value(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _set_widget_value(slider: _NoScrollSlider, value: int) -> None:
    slider.blockSignals(True)
    slider.setValue(value)
    slider.blockSignals(False)


def _set_widget_text(source: QLineEdit, text: str) -> None:
    source.blockSignals(True)
    source.setText(text)
    source.blockSignals(False)


def _has_deleted_widgets(*widgets: object) -> bool:
    return any(is_qt_object_deleted(widget) for widget in widgets)


def _disconnect_text_signal(source: QLineEdit, slot: Callable[[str], None]) -> None:
    if not is_qt_object_deleted(source):
        _safe_disconnect(source.textChanged, slot)


def _disconnect_slider_signal(slider: _NoScrollSlider, slot: Callable[[int], None]) -> None:
    if not is_qt_object_deleted(slider):
        _safe_disconnect(slider.valueChanged, slot)


def _safe_disconnect(signal: object, slot: object) -> None:
    try:
        signal.disconnect(slot)
    except (RuntimeError, TypeError):
        logger.debug('Slider signal was disconnected or its Qt object was deleted', exc_info=True)
