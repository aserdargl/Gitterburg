"""Region card wall controls and recipe synchronization."""

from PySide6.QtWidgets import QComboBox, QLabel
from source_behavior_fixtures import clean_widgets as _clean_widgets

clean_widgets = _clean_widgets
from source_slice_ui_fixtures import region_card as _region_card

region_card = _region_card


def test_region_cards_keep_wall_control_without_cylindrical_mapping(region_card):
    builder, recipe, control, card = region_card
    assert control["preserve_shell_thickness"].value() == 0.4
    assert not {"mapping", "mapping_axis", "shell_thickness"}.intersection(control)
    assert "Wall" in {label.text() for label in card.findChildren(QLabel)}
    assert all("Cyl Shell" not in [combo.itemText(i) for i in range(combo.count())]
               for combo in card.findChildren(QComboBox))


def test_region_sync_writes_only_preserved_wall_to_recipe(region_card):
    builder, recipe, control, card = region_card
    legacy = {name: getattr(recipe, name, None) for name in ("mapping", "mapping_axis", "shell_thickness")}
    control["preserve_shell_thickness"].setValue(0.75)
    builder._region_studio_sync_region_cards_only()
    assert recipe.preserve_shell_thickness == 0.75
    assert {name: getattr(recipe, name, None) for name in legacy} == legacy
