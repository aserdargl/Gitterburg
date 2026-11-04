"""Explicit widget ownership for built and lazy sequential mode pages."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from mode_catalog import FUSION_METHOD_DEFAULTS
from services.fusion_mode_constants import FUSION_WORKSPACE_MODES
from services.model_service_constants import CORE_LAYERS_MODE

if TYPE_CHECKING:
    from PySide6.QtWidgets import QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget
    from ui_components.numeric_stepper import NumericStepper


@dataclass
class SequentialPageState:
    """A missing container explicitly represents a page awaiting lazy construction."""

    count_input: QLineEdit | NumericStepper | None = None
    apply_button: QPushButton | None = None
    container: QWidget | None = None
    layout: QVBoxLayout | None = None
    scroll: QScrollArea | None = None
    structures: list[dict[str, Any]] = field(default_factory=list)
    merges: list[dict[str, Any]] = field(default_factory=list)


def create_sequential_pages() -> dict[str, SequentialPageState]:
    """Create independent state containers, including supported legacy Fusion modes."""
    modes = ("Hybrid", "Advanced", "Architecture Regions", CORE_LAYERS_MODE,
             *FUSION_WORKSPACE_MODES, *FUSION_METHOD_DEFAULTS)
    return {mode: SequentialPageState() for mode in modes}
