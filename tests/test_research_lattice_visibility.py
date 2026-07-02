from pathlib import Path

from constants import RESEARCH_LATTICE_ITEMS
from core.libraries import LATTICE_FUNCTIONS
from services.research_visibility_settings import (
    load_research_lattices_visible,
    save_research_lattices_visible,
)
from services.structure_item_catalog import lattice_items, structure_items_for_family


def test_research_lattices_default_to_hidden(tmp_path: Path) -> None:
    """A clean installation must not expose research structures."""
    assert not load_research_lattices_visible(tmp_path / "missing.json")


def test_research_setting_round_trips(tmp_path: Path) -> None:
    """The Research checkbox state must persist as one value."""
    state_file = tmp_path / "research.json"
    save_research_lattices_visible(True, state_file)
    assert load_research_lattices_visible(state_file)


def test_research_lattices_are_absent_when_disabled() -> None:
    """No research structure may return through a disabled catalog path."""
    expected = set(RESEARCH_LATTICE_ITEMS)
    assert expected.isdisjoint(lattice_items(False))
    assert expected.isdisjoint(structure_items_for_family("lattice", False))


def test_research_lattices_are_visible_when_enabled() -> None:
    """All research structures must use the shared enabled catalog path."""
    expected = set(RESEARCH_LATTICE_ITEMS)
    assert expected.issubset(lattice_items(True))
    assert expected.issubset(structure_items_for_family("lattice", True))


def test_every_research_choice_has_an_explicit_generator() -> None:
    """A visible research choice must never reach the legacy BCC fallback."""
    assert set(RESEARCH_LATTICE_ITEMS).issubset(LATTICE_FUNCTIONS)
