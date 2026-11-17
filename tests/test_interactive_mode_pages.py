"""Exercise the page construction path used by navigation clicks."""
from time import monotonic
from traceback import format_exception

import pytest

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QScrollArea

from source_behavior_fixtures import behavior_window as window  # noqa: F401


@pytest.mark.parametrize("action", ["generate", "preview", "direct"])
def test_anisotropic_generation_during_lazy_navigation(window, monkeypatch, action):
    errors = []
    requests = []
    monkeypatch.setattr(window, "_handle_generation_start_error", lambda *args: errors.append(args))
    monkeypatch.setattr(window, "_dispatch_generation_request", requests.append)
    monkeypatch.setattr(window, "_direct_generation_supported", lambda request: True)
    window.request_main_tab_switch("lattice")
    window.request_sub_tab_switch("Anisotropic")
    if action == "direct":
        window.run_parametric_generator("Anisotropic")
    else:
        window.run_generator("Anisotropic", preview=action == "preview")
    assert not errors, errors
    assert not requests
    deadline = monotonic() + 15
    while window._navigation_page_building and monotonic() < deadline:
        QTest.qWait(10)
    assert "Anisotropic_lx" in window.inputs
    assert not errors, errors
    assert len(requests) == 1
    assert requests[0].mode == "Anisotropic"
    assert requests[0].values["length"] == window.get_val("Anisotropic_lx")
    assert requests[0].values["cell_x"] == window.get_val("aniso_cx")


def test_generation_queued_for_navigation_is_discarded_after_leaving_mode(window, monkeypatch):
    requests = []
    monkeypatch.setattr(window, "_dispatch_generation_request", requests.append)
    window.request_sub_tab_switch("Anisotropic")
    window.run_generator("Anisotropic")
    window.request_sub_tab_switch("Normal")
    deadline = monotonic() + 15
    while window._navigation_page_building and monotonic() < deadline:
        QTest.qWait(10)
    assert not window._navigation_page_building
    assert not requests
    assert window._pending_navigation_generation is None


def test_interactive_navigation_opens_all_settings_pages(window, monkeypatch):
    from ui_components.topology_viewport import TopologyViewport

    monkeypatch.setattr(TopologyViewport, "enter", lambda self: None)
    errors = []

    def record_error(reason):
        errors.append("".join(format_exception(reason)) if isinstance(reason, BaseException) else str(reason))

    monkeypatch.setattr(window, "_background_error", record_error)
    for family, modes in window.sub_tabs_by_main.items():
        window.request_main_tab_switch(family)
        for mode in modes:
            window.request_sub_tab_switch(mode)
            deadline = monotonic() + 15
            while window._navigation_page_building and monotonic() < deadline and not errors:
                QTest.qWait(10)
            assert not errors, (family, mode, errors)
            assert not window._navigation_page_building, (family, mode, "timed out")
            page = window.stacked_widget.currentWidget()
            assert mode in window._created_mode_pages, (family, mode)
            assert isinstance(page, QScrollArea), (family, mode)
            assert page.isVisible(), (family, mode)
            inspector = window._grouped_inspectors[mode]
            assert inspector.host.isVisible(), (family, mode, "settings hidden")
            sections = window.page_meta[mode].get("section_titles", {})
            for key in ("sample", "parameters", "unit_cell"):
                group = sections.get(key)
                if group is not None and group.layout().count():
                    assert group.isVisible(), (family, mode, key, "settings group hidden")
