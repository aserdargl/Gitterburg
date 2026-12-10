"""Exercise the page construction path used by navigation clicks."""
from time import monotonic, sleep
from traceback import format_exception

import pytest

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

from source_behavior_fixtures import behavior_window  # noqa: F401


@pytest.mark.parametrize("action", ["generate", "preview"])
def test_anisotropic_generation_during_lazy_navigation(window, monkeypatch, action):
    errors = []
    requests = []
    monkeypatch.setattr(window, "_handle_generation_start_error", lambda *args: errors.append(args))
    monkeypatch.setattr(window, "_dispatch_generation_request", requests.append)
    window.request_main_tab_switch("lattice")
    window.request_sub_tab_switch("Anisotropic")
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


def test_navigation_skips_unstarted_form_after_switching_away(window):
    was_busy = window.workspace_commands.busy()
    other_background_work = bool(window._background_tasks or window._background_pending)
    window.request_main_tab_switch("advanced")
    placeholder = window.stacked_widget.currentWidget()
    assert placeholder._settings_loading_label.isVisible()
    assert window.workspace_commands.busy() == was_busy
    if not other_background_work:
        assert not window.cancel_active_background_tasks()

    # Leave before catalog preparation can hand the page back to the GUI.
    window.request_main_tab_switch("lattice")
    deadline = monotonic() + 10
    while window._navigation_page_building and monotonic() < deadline:
        QApplication.processEvents()
        sleep(.005)

    assert not window._navigation_page_building
    assert "Equation" not in window._created_mode_pages
    assert window.stacked_widget.currentWidget() is window.stacked_widget.widget(window.page_index_by_mode["Normal"])


def test_navigation_reuses_lattice_controls_on_return_from_tpms(window):
    from services.unit_cell_metric import UNIT_CELL_CUBIC, UNIT_CELL_ORTHORHOMBIC
    from ui_components.unit_cell_geometry_controls import unit_cell_metric_input_keys

    def wait_for_settings():
        deadline = monotonic() + 10
        while window._navigation_page_building and monotonic() < deadline:
            QTest.qWait(10)
        assert not window._navigation_page_building

    window.request_main_tab_switch("lattice")
    window.request_sub_tab_switch("Normal")
    wait_for_settings()
    geometry = window.page_meta["Normal"]["unit_cell_geometry"]
    group = geometry["group"]
    system_key, ratio_key, _ = unit_cell_metric_input_keys("Normal")
    selector = window.inputs[system_key]
    selector.setCurrentText(UNIT_CELL_ORTHORHOMBIC)
    window.inputs[ratio_key].setText("1.5")

    window.request_main_tab_switch("tpms")
    wait_for_settings()
    assert geometry["group"] is None
    assert system_key not in window.inputs

    window.request_main_tab_switch("lattice")
    window.request_main_tab_switch("tpms")
    window.request_main_tab_switch("lattice")
    wait_for_settings()
    assert window.current_main_tab == "lattice"
    assert geometry["group"] is group
    assert group.isVisible()
    assert window.inputs[system_key] is selector
    assert selector.currentText() == UNIT_CELL_CUBIC
    assert window.get_val(ratio_key) == 1.0
    selector.setCurrentText(UNIT_CELL_ORTHORHOMBIC)
    assert window.input_meta[ratio_key]["row"].isVisible()


def test_interactive_navigation_opens_all_settings_pages(window, monkeypatch):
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
                # Yield Python execution to the catalog worker between Qt events.
                QApplication.processEvents()
                sleep(.005)
            assert not errors, (family, mode, errors)
            assert not window._navigation_page_building, (
                family, mode, "timed out", window._pending_navigation_mode, tuple(window._background_tasks),
                [task[0] for task in window._background_pending], len(window._gui_slice_tasks), window.status.text(),
            )
            QApplication.processEvents()
            page = window.stacked_widget.currentWidget()
            assert mode in window._created_mode_pages, (family, mode)
            assert isinstance(page, QScrollArea), (family, mode)
            assert page.isVisible(), (family, mode)
            assert window.view_group.isVisible(), (family, mode)
            assert window.status_message_button.isVisible(), (family, mode)
            assert window.sound_button.isVisible(), (family, mode)
            if family == "sla":
                assert not window.display_group.isEnabled(), (family, mode)
            inspector = window._grouped_inspectors[mode]
            assert inspector.host.isVisible(), (family, mode, "settings hidden")
            sections = window.page_meta.get(mode, {}).get("section_titles", {})
            for key in ("sample", "parameters", "unit_cell"):
                group = sections.get(key)
                if group is not None and group.layout().count():
                    assert group.isVisible(), (family, mode, key, "settings group hidden")
