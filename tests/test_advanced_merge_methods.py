
from source_behavior_fixtures import behavior_window  # noqa: F401
import unittest

import numpy as np

from services.merge_methods import MERGE_METHODS, get_merge_method, merge_method_by_display_name
from services.merge_methods.advanced_blend_constants import DISTANCE_BLEND_KEY, WENDLAND_BLEND_KEY
from services.merge_methods.base_merge_method import MergeContext, MergeFieldState
from services.merge_method_labels import short_merge_method_label
from ui_components.mode_page_core_mixin import ModePageCoreMixin


class AdvancedMergeMethodTests(unittest.TestCase):
    """Regression tests for distance-normalized and compact RBF blends."""

    def test_new_methods_are_last_in_registry(self) -> None:
        """Requested advanced methods must remain at the bottom of merge selectors."""
        self.assertEqual([DISTANCE_BLEND_KEY, WENDLAND_BLEND_KEY], list(MERGE_METHODS)[-2:])

    def test_wendland_blend_preserves_endpoints_and_midpoint(self) -> None:
        """Normalized Wendland bases must form a symmetric partition of unity."""
        result = get_merge_method(WENDLAND_BLEND_KEY).apply(_state(0.0), _state(10.0), _context(), {})
        np.testing.assert_allclose(result.raw_field, np.asarray([0.0, 5.0, 10.0]), atol=1e-6)

    def test_distance_blend_normalizes_field_gradient(self) -> None:
        """Pseudo-distance blending must reduce dependence on algebraic field scale."""
        left = _array_state(np.asarray([-2.0, 0.0, 2.0], dtype=np.float32))
        right = _array_state(np.asarray([-20.0, 0.0, 20.0], dtype=np.float32))
        result = get_merge_method(DISTANCE_BLEND_KEY).apply(left, right, _context(), {})
        np.testing.assert_allclose(result.signed_field, np.asarray([-1.0, 0.0, 1.0]), atol=1e-5)


    def test_every_short_label_resolves_its_registry_method(self) -> None:
        """Every compact selector label must resolve through its full combo data."""
        for key, method in MERGE_METHODS.items():
            combo = _MergeMethodCombo(method.display_name)
            display_name = ModePageCoreMixin._selected_merge_display_name(None, combo)
            self.assertEqual(key, merge_method_by_display_name(display_name).key)


def _state(value: float) -> MergeFieldState:
    return _array_state(np.full(3, value, dtype=np.float32))


def _array_state(values: np.ndarray) -> MergeFieldState:
    return MergeFieldState("Structure", "tpms", values, np.zeros_like(values), values)


def _context() -> MergeContext:
    coordinate = np.asarray([0.0, 0.5, 1.0], dtype=np.float32)
    return MergeContext("X", coordinate, coordinate, coordinate, coordinate, (2.0, 1.0, 1.0), 0.5, 0, 1)


class _MergeMethodCombo:
    def __init__(self, display_name: str) -> None:
        self._display_name = display_name

    def currentData(self) -> str:
        return self._display_name

    def currentText(self) -> str:
        return short_merge_method_label(self._display_name)


if __name__ == "__main__":
    unittest.main()



def test_fusion_sliders_resolve_method_from_combo_data(window):
    from services.merge_methods import get_merge_method
    window.switch_main_tab("fusion")
    mode = window.current_mode
    state = window._sequential_mode_state(mode)
    merges = getattr(window, state["merge_widgets_attr"])
    assert merges
    for merge in merges:
        combo = merge["method"]
        for key in ("iq_smin", DISTANCE_BLEND_KEY, "r_function"):
            method = get_merge_method(key)
            index = combo.findData(method.display_name)
            assert index >= 0, method.display_name
            combo.setCurrentIndex(index)
            assert window.page_builder._selected_merge_display_name(combo) == method.display_name
            assert set(merge["param_widgets"]) == {spec.key for spec in method.parameter_definitions()}
