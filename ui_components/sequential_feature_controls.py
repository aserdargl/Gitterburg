"""Build compact controls that continue a generated feature chain."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QWidget

from constants import C_BTN_BLUE

from .button_factory import make_action_button
from .compact_button_tooltips import set_button_purpose
from .sequential_feature_constants import (
    SEQUENTIAL_FEATURE_LABELS,
    SEQUENTIAL_FEATURE_TARGETS,
    SEQUENTIAL_FEATURE_TOOLTIPS,
)


def build_sequential_feature_controls(app, mode: str) -> QWidget | None:
    """Build conversion actions for the requested source mode."""
    targets = SEQUENTIAL_FEATURE_TARGETS.get(mode, ())
    if not targets:
        return None
    host = QWidget()
    layout = QHBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    for target in targets:
        layout.addWidget(_build_button(app, mode, target))
    return host


def apply_sequential_feature_language(app, mode: str | None) -> None:
    """Refresh staged conversion labels without recreating controls."""
    language = _language(app)
    for target in SEQUENTIAL_FEATURE_TARGETS.get(str(mode), ()):
        button = getattr(app, "sequential_feature_buttons", {}).get((mode, target))
        if button is not None:
            _apply_button_text(button, language, target)


def _build_button(app, mode: str, target: str):
    language = _language(app)
    button = make_action_button(SEQUENTIAL_FEATURE_LABELS[language][target], C_BTN_BLUE)
    button.clicked.connect(lambda _checked=False, value=target: _continue_feature(app, value))
    app.sequential_feature_buttons = getattr(app, "sequential_feature_buttons", {})
    app.sequential_feature_buttons[(mode, target)] = button
    _apply_button_text(button, language, target)
    return button


def _continue_feature(app, target: str) -> None:
    workbench = getattr(app, "feature_workbench", None)
    if workbench is not None:
        workbench.add_feature_from_current(target)


def _apply_button_text(button, language: str, target: str) -> None:
    button.setText(SEQUENTIAL_FEATURE_LABELS[language][target])
    set_button_purpose(button, SEQUENTIAL_FEATURE_TOOLTIPS[language][target])


def _language(app) -> str:
    language = str(getattr(app, "current_language", "EN"))
    return language if language in SEQUENTIAL_FEATURE_LABELS else "EN"

