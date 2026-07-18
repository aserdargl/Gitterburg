from __future__ import annotations

import unittest
from types import SimpleNamespace

from PySide6.QtCore import QPoint

from ui_components.scalar_bar_title_editor import (
    scalar_bar_title,
    scalar_bar_title_hit,
    set_scalar_bar_title,
)


class ScalarBarTitleEditorTest(unittest.TestCase):
    """Regression tests for editable scalar-bar titles."""

    def test_default_title_is_density(self) -> None:
        """Missing or blank titles must display Density."""
        self.assertEqual("Density", scalar_bar_title(SimpleNamespace()))
        self.assertEqual("Density", scalar_bar_title(SimpleNamespace(scalar_bar_title="")))

    def test_set_title_updates_active_actor(self) -> None:
        """Renaming the scalar bar must update the current VTK actor."""
        actor = _FakeScalarBarActor()
        owner = SimpleNamespace(current_scalarbar_actor=actor, plotter=None)

        self.assertEqual("My Density", set_scalar_bar_title(owner, "My Density"))

        self.assertEqual("My Density", owner.scalar_bar_title)
        self.assertEqual("My Density", actor.title)

    def test_blank_rename_falls_back_to_density(self) -> None:
        """Blank rename text must not create an empty scalar-bar title."""
        owner = SimpleNamespace(current_scalarbar_actor=_FakeScalarBarActor(), plotter=None)

        self.assertEqual("Density", set_scalar_bar_title(owner, "  "))

    def test_hitbox_accepts_title_area_only(self) -> None:
        """Double-click rename must be limited to the scalar-bar title area."""
        widget = _FakeWidget(1000, 1000)
        actor = _FakeScalarBarActor()

        self.assertTrue(scalar_bar_title_hit(widget, QPoint(900, 220), actor))
        self.assertFalse(scalar_bar_title_hit(widget, QPoint(500, 500), actor))


class _FakeScalarBarActor:
    def __init__(self) -> None:
        self.title = ""

    def SetTitle(self, title: str) -> None:
        self.title = title

    def GetPosition(self) -> tuple[float, float]:
        return 0.86, 0.17

    def GetWidth(self) -> float:
        return 0.12

    def GetHeight(self) -> float:
        return 0.60


class _FakeWidget:
    def __init__(self, width: int, height: int) -> None:
        self._width = width
        self._height = height

    def width(self) -> int:
        return self._width

    def height(self) -> int:
        return self._height


if __name__ == "__main__":
    unittest.main()
