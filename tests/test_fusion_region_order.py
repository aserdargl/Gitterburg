import inspect
import unittest

from ui_components import fusion_pages


class FusionRegionOrderTests(unittest.TestCase):
    def test_fusion_sequence_adds_structure_before_merge(self):
        source = inspect.getsource(fusion_pages.rebuild_sequential_regions)

        frame_add = source.index("layout.addWidget(frame)")
        merge_add = source.index("layout.addWidget(merge_frame)")
        self.assertLess(frame_add, merge_add)


if __name__ == "__main__":
    unittest.main()
