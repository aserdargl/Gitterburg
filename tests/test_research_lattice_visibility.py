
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


def test_every_research_choice_has_an_explicit_generator(monkeypatch):
    import numpy as np
    from types import SimpleNamespace
    from unittest.mock import Mock
    from services import model_field_evaluator as evaluator
    numerical_items = set(RESEARCH_LATTICE_ITEMS) - {CUSTOM_STRUT_ITEM}
    assert numerical_items.issubset(LATTICE_FUNCTIONS)
    coordinates = np.zeros((2, 2, 2))
    edges = object()
    loader = Mock(return_value=edges)
    distance = Mock(return_value=coordinates + 0.25)
    monkeypatch.setattr(evaluator, "load_custom_strut_edges", loader)
    monkeypatch.setattr(evaluator, "periodic_graph_distance", distance)
    input_data = SimpleNamespace(values={"tpms": CUSTOM_STRUT_ITEM}, eval_x_grid=coordinates,
                                 eval_y_grid=coordinates, eval_z_grid=coordinates, mode="Normal", lattice_family="lattice")
    result = evaluator._standard_field(input_data)
    loader.assert_called_once_with()
    assert distance.call_args.args[-1] is edges
    np.testing.assert_array_equal(result.field_values, coordinates + 0.25)
