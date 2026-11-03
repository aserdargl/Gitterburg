
from source_behavior_fixtures import behavior_window  # noqa: F401
import unittest

import numpy as np

from services.merge_methods import get_merge_method, merge_method_options
from services.merge_methods.base_merge_method import MergeContext, MergeFieldState
from services.merge_methods.cosine_merge_constants import COSINE_MERGE_DISPLAY_NAME, COSINE_MERGE_KEY
from services.merge_method_labels import short_merge_method_label


class CosineMergeMethodTests(unittest.TestCase):
    """Regression tests for the raised-cosine merge method."""

    def test_registry_exposes_cosine_method(self) -> None:
        """Hybrid and Fusion selectors must receive the method from the shared registry."""
        self.assertIn(COSINE_MERGE_DISPLAY_NAME, merge_method_options())

    def test_cosine_is_listed_below_iq_min(self) -> None:
        """Hybrid merge selectors must keep Cosine directly under IQ Min."""
        options = merge_method_options()
        iq_min = "Polynomial Smooth Boolean / IQ Smooth Min"
        self.assertLess(options.index(iq_min), options.index(COSINE_MERGE_DISPLAY_NAME))
        self.assertEqual(COSINE_MERGE_DISPLAY_NAME, options[options.index(iq_min) + 1])

    def test_cosine_method_has_expected_endpoints_and_midpoint(self) -> None:
        """Raised-cosine interpolation must be monotonic across its corridor."""
        result = get_merge_method(COSINE_MERGE_KEY).apply(_state(0.0), _state(10.0), _context(), {})
        np.testing.assert_allclose(result.raw_field, np.asarray([0.0, 5.0, 10.0]), atol=1e-6)

    def test_unknown_method_still_uses_smoothstep_fallback(self) -> None:
        """Adding cosine must not change the legacy missing-method fallback."""
        self.assertEqual("smoothstep", get_merge_method("missing_cosine_legacy_key").key)



def _state(value: float) -> MergeFieldState:
    values = np.full(3, value, dtype=np.float32)
    return MergeFieldState(str(value), "tpms", values, np.zeros(3, dtype=np.float32))


def _context() -> MergeContext:
    coordinate = np.asarray([0.0, 0.5, 1.0], dtype=np.float32)
    return MergeContext("X", coordinate, coordinate, coordinate, coordinate, (1.0, 1.0, 1.0), 0.5, 0, 1)




if __name__ == "__main__":
    unittest.main()


def test_merge_screens_use_shared_short_label_source(window):
    from services.merge_methods import MERGE_METHODS
    from ui_components.region_designer_table_mixin import RegionDesignerTableMixin
    for method in MERGE_METHODS.values():
        assert RegionDesignerTableMixin._short_method_name(method.display_name) == short_merge_method_label(method.display_name)
    window.switch_main_tab("fusion")
    state = window._sequential_mode_state(window.current_mode)
    for merge in getattr(window, state["merge_widgets_attr"]):
        combo = merge["method"]
        for method in MERGE_METHODS.values():
            index = combo.findData(method.display_name)
            assert index >= 0
            assert combo.itemText(index) == short_merge_method_label(method.display_name)
