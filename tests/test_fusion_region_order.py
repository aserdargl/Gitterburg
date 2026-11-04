from source_behavior_fixtures import select_mode
from source_behavior_fixtures import behavior_window  # noqa: F401


def test_fusion_sequence_adds_structure_before_merge(window):
    select_mode(window, "fusion", "Fusion")
    layout = window.sequential_pages["Fusion"].layout
    regions = window.sequential_pages["Fusion"].structures
    merges = window.sequential_pages["Fusion"].merges
    assert len(regions) >= 2 and len(merges) == len(regions) - 1
    for index, merge in enumerate(merges):
        assert layout.indexOf(regions[index]["frame"]) < layout.indexOf(merge["frame"])
        assert layout.indexOf(merge["frame"]) < layout.indexOf(
            regions[index + 1]["frame"]
        )
