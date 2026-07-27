from pathlib import Path

from constants import CUSTOM_STRUT_ITEM, RESEARCH_LATTICE_ITEMS
from core.libraries import LATTICE_FUNCTIONS
from services.structure_item_catalog import lattice_items, structure_items_for_family


def test_research_lattices_are_always_visible() -> None:
    """Research structures must be directly available without a Research setting."""
    expected = set(RESEARCH_LATTICE_ITEMS)

    assert expected.issubset(lattice_items())
    assert expected.issubset(structure_items_for_family("lattice"))


def test_lattice_catalog_has_no_disabled_research_path() -> None:
    """The old disabled research argument must not return through the catalog."""
    assert lattice_items.__defaults__ is None
    assert structure_items_for_family.__defaults__ is None


def test_every_research_choice_has_an_explicit_generator() -> None:
    """A visible research choice must never reach the legacy BCC fallback."""
    numerical_items = set(RESEARCH_LATTICE_ITEMS) - {CUSTOM_STRUT_ITEM}
    evaluator = Path("services/model_field_evaluator.py").read_text(encoding="utf-8")
    assert numerical_items.issubset(LATTICE_FUNCTIONS)
    assert "input_data.values[\"tpms\"] == CUSTOM_STRUT_ITEM" in evaluator
    assert "load_custom_strut_edges()" in evaluator
