"""Regression coverage for staged Advanced feature controls."""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ui_components.sequential_feature_controls import (
    apply_sequential_feature_language,
    build_sequential_feature_controls,
)

QT_APP = QApplication.instance() or QApplication([])


def test_normal_has_no_sequential_feature_controls() -> None:
    """Removed Normal Advanced actions must not return through a fallback path."""
    owner = SimpleNamespace(current_language="EN")
    host = build_sequential_feature_controls(owner, "Normal")
    assert host is None
    assert not hasattr(owner, "sequential_feature_buttons")


def test_gradient_advanced_exposes_hybrid_and_translates() -> None:
    """Gradient must continue to Hybrid and retain the shared language path."""
    owner = SimpleNamespace(current_language="EN")
    host = build_sequential_feature_controls(owner, "Gradient")
    owner.current_language = "TR"
    apply_sequential_feature_language(owner, "Gradient")
    button = owner.sequential_feature_buttons[("Gradient", "Hybrid")]
    assert host is not None
    assert button.text() == "Hybrid'e Donustur"
