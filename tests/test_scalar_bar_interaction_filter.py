from __future__ import annotations

import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from PySide6.QtCore import QPoint

from ui_components.scalar_bar_interaction_filter import (
    move_scalar_bar,
    scalar_bar_hit,
    scalar_bar_label_format,
    set_scalar_bar_precision,
    show_scalar_bar_menu,
)


class ScalarBarInteractionFilterTest(unittest.TestCase):
    """Regression tests for centralized scalar-ruler interactions."""

    def test_precision_updates_current_actor_and_future_format(self) -> None:
        """Precision changes must not fall back to the old fixed format."""
        actor = _FakeScalarBarActor()
        owner = SimpleNamespace(current_scalarbar_actor=actor, plotter=None)

        self.assertEqual(4, set_scalar_bar_precision(owner, 4))
        self.assertEqual("%.4f", actor.label_format)
        self.assertEqual("%.4f", scalar_bar_label_format(owner.scalar_bar_precision))

    def test_drag_moves_and_clamps_the_actor_inside_viewport(self) -> None:
        """Dragging must persist a bounded normalized actor position."""
        actor = _FakeScalarBarActor()
        owner = SimpleNamespace(current_scalarbar_actor=actor, plotter=None)

        move_scalar_bar(owner, _FakeWidget(), QPoint(900, 500), QPoint(1200, 900), (0.86, 0.17))

        self.assertEqual((0.88, 0.0), owner.scalar_bar_position)
        self.assertEqual(owner.scalar_bar_position, actor.position)

    def test_hitbox_covers_the_complete_ruler(self) -> None:
        """Context menu and dragging must work over labels, bar, and title."""
        actor = _FakeScalarBarActor()

        self.assertTrue(scalar_bar_hit(_FakeWidget(), QPoint(900, 500), actor))
        self.assertFalse(scalar_bar_hit(_FakeWidget(), QPoint(500, 500), actor))

    @patch("ui_components.scalar_bar_interaction_filter.add_scalar_bar_typography_actions")
    @patch("ui_components.scalar_bar_interaction_filter._precision_menu")
    @patch("ui_components.scalar_bar_interaction_filter._rename_action")
    @patch("ui_components.scalar_bar_interaction_filter.QMenu")
    def test_right_click_uses_shared_typography_actions(
        self, menu_type: Mock, rename_action: Mock, precision_menu: Mock, add_typography: Mock
    ) -> None:
        """The ruler menu must not fall back to rename-and-precision only."""
        owner = SimpleNamespace(preview_vtk_widget=None)
        menu = menu_type.return_value

        show_scalar_bar_menu(owner, QPoint(10, 20))

        add_typography.assert_called_once_with(owner, menu)
        menu.exec.assert_called_once_with(QPoint(10, 20))


class _FakeScalarBarActor:
    def __init__(self) -> None:
        self.position = (0.86, 0.17)
        self.label_format = ""

    def GetPosition(self) -> tuple[float, float]:
        return self.position

    def SetPosition(self, x_value: float, y_value: float) -> None:
        self.position = (x_value, y_value)

    def GetWidth(self) -> float:
        return 0.12

    def GetHeight(self) -> float:
        return 0.60

    def SetLabelFormat(self, value: str) -> None:
        self.label_format = value


class _FakeWidget:
    def width(self) -> int:
        return 1000

    def height(self) -> int:
        return 1000


if __name__ == "__main__":
    unittest.main()
