"""Lightweight access to advanced porous modes and generators."""

from __future__ import annotations

from typing import TYPE_CHECKING

from services.advanced_porous_mode_constants import ADVANCED_POROUS_MODES as ADVANCED_POROUS_MODES

if TYPE_CHECKING:
    from services.advanced_porous_generators import AdvancedPorousGenerator


def get_advanced_porous_generator(mode: str) -> "AdvancedPorousGenerator":
    """Return a generator without loading numerical engines during startup."""
    from services.advanced_porous_generators import get_advanced_porous_generator as resolve

    return resolve(mode)

