"""Internal streamed stage names are shown to the user in plain wording."""

from services.generation_progress_parser import generation_stage_display_text, generation_stage_percent


def test_block_stages_are_reworded_with_counters_kept():
    assert generation_stage_display_text("stream mesh brick 12/957") == "Meshing block 12/957"
    assert generation_stage_display_text("stream threshold brick 3/8") == "Lattice field, block 3/8"
    assert generation_stage_display_text("stream threshold reduction") == "Merging field ranges"
    assert generation_stage_display_text("streamed generation") == "Block generation"
    assert generation_stage_display_text("stream finalization") == "Assembling blocks"


def test_prefixes_and_other_stages_are_unchanged():
    assert generation_stage_display_text("Region 2: stream mesh brick 1/4") == "Region 2: Meshing block 1/4"
    assert generation_stage_display_text("mesh extraction") == "mesh extraction"
    assert generation_stage_display_text("") == ""


def test_percentages_still_follow_internal_names():
    assert generation_stage_percent("stream mesh brick 957/957") == 90
