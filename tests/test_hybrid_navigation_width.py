import pytest
from ui_components.navigation import NavigationBuilder
from source_behavior_fixtures import clean_widgets  # noqa: F401


@pytest.mark.usefixtures("clean_widgets")
def test_hybrid_does_not_restore_fixed_sub_tab_buttons():
    bar = NavigationBuilder._tab_bar("HybridProbe")
    bar.addTab("Short")
    bar.addTab("Much longer structure title")
    assert not bar.expanding()
    assert bar.usesScrollButtons()
    assert bar.tabSizeHint(1).width() > bar.tabSizeHint(0).width()
