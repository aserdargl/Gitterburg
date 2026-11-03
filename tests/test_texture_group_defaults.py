from source_behavior_fixtures import texture_page_factory as texture_page_factory
"""Texture page groups retain their expanded default."""
from PySide6.QtWidgets import QGroupBox

def test_texture_input_groups_do_not_start_collapsed(texture_page_factory):
    owner, page = texture_page_factory()
    groups = page.findChildren(QGroupBox)
    assert groups
    for group in groups:
        assert not group.isCheckable() or group.isChecked(), group.title()
