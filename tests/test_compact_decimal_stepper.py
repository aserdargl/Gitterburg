"""Regression coverage for dense Texture numeric controls."""

from ui_components.compact_decimal_stepper import compact_decimal_stepper_style


def test_compact_decimal_stepper_has_no_inner_padding() -> None:
    """Texture steppers must not reserve inner padding around their value."""
    assert "padding: 0px;" in compact_decimal_stepper_style()
    assert "padding: 0px 14px 0px 0px;" not in compact_decimal_stepper_style()
