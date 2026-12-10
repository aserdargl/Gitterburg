"""Contracts for modular desktop families and unchanged workbench integration."""

from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest


FAMILIES = ("truss", "tpms", "porous", "cad", "texture", "printing")
COMPATIBILITY_MODULES = (
    ("region_studio_mixin", "cad.pages"),
    ("region_studio_generation_mixin", "cad.generation"),
    ("region_studio_controls_mixin", "cad.controls"),
    ("region_studio_contacts_mixin", "cad.contacts"),
    ("texture_studio_mixin", "texture.pages"),
    ("fdm_printing_page", "printing.pages"),
)


def test_navigation_and_state_policy_match_desktop_contract():
    import mode_catalog

    expected = json.loads((Path(__file__).parent / "fixtures/feature_modules/navigation.json").read_text(encoding="utf-8"))
    for name, value in expected.items():
        actual = getattr(mode_catalog, name)
        normalized = sorted(actual) if isinstance(actual, set) else actual
        assert json.loads(json.dumps(normalized)) == value, name
    from modules.printing import TAB_BY_MODE

    for mode, tab in TAB_BY_MODE.items():
        assert (tab, mode) in mode_catalog.MAIN_TABS
        assert mode_catalog.SUB_TABS[tab] == [mode]
    for family in FAMILIES:
        if family == "printing":
            continue
        catalog = import_module(f"modules.{family}.catalog")
        assert catalog.MAIN_TAB in mode_catalog.MAIN_TABS
        assert mode_catalog.SUB_TABS[catalog.MAIN_TAB[0]] == list(catalog.MODES)


def test_family_metadata_stays_free_of_ui_and_numerical_imports():
    code = (
        "import importlib, sys; "
        f"[importlib.import_module('modules.' + name) for name in {FAMILIES!r}]; "
        "import mode_catalog; "
        "assert not any(name in sys.modules for name in "
        "('PySide6', 'numpy', 'scipy', 'vtkmodules', 'services.advanced_porous_generators'))"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("legacy,owner", COMPATIBILITY_MODULES)
def test_legacy_imports_share_implementation_and_patch_targets(legacy, owner, monkeypatch):
    old = import_module(f"ui_components.{legacy}")
    new = import_module(f"modules.{owner}")
    assert old is new
    token = object()
    monkeypatch.setattr(old, "_compatibility_probe", token, raising=False)
    assert new._compatibility_probe is token


@pytest.mark.parametrize("family,module", [("lattice", "truss"), ("tpms", "tpms")])
def test_shared_mode_ids_dispatch_through_the_selected_family(family, module, monkeypatch):
    from ui_components import mode_pages

    marker = object()
    calls = []
    prepared = {"structure_items": ["Gyroid"]}

    def page_steps(owner, mode, data):
        calls.append((owner.app.current_main_tab, mode, data))
        yield
        return marker

    for name in ("truss", "tpms"):
        pages = import_module(f"modules.{name}.pages")
        if name == module:
            monkeypatch.setattr(pages, "page_steps", page_steps)
        else:
            monkeypatch.setattr(pages, "page_steps", lambda *_: pytest.fail("Dispatched to the other workspace"))
    builder = mode_pages.ModePageBuilder(SimpleNamespace(current_main_tab=family))
    from ui_components.gui_slices import drain_slices
    assert drain_slices(builder.mode_page_steps("Normal", prepared)) is marker
    assert calls == [(family, "Normal", prepared)]


@pytest.mark.parametrize("family", ["lattice", "tpms"])
def test_custom_page_registry_keeps_precedence_over_family_entry_points(family, monkeypatch):
    from ui_components import mode_pages
    from ui_components.mode_page_registry import ModePageRegistry, ModePageRoute

    marker = object()
    registry = ModePageRegistry((ModePageRoute(lambda _owner, mode: mode == "Normal", lambda _owner, _mode: marker),))
    builder = mode_pages.ModePageBuilder(SimpleNamespace(current_main_tab=family), registry)
    assert builder.create_mode_page("Normal") is marker


@pytest.mark.parametrize("mode,method", [
    ("Region Studio", "_create_region_studio_page"),
    ("Contacts", "_create_region_contacts_page"),
    ("Texture Studio", "_create_texture_studio_page"),
    ("Pattern", "_create_pattern_page"),
    ("FDM", "_create_fdm_printing_page"),
    ("SLA", "_create_sla_printing_page"),
    ("Custom Field", "_create_custom_field_page"),
])
def test_family_route_keeps_existing_specialized_factory(mode, method):
    from ui_components.mode_page_registry import DEFAULT_MODE_PAGE_REGISTRY

    marker = object()
    owner = SimpleNamespace(app=SimpleNamespace(placeholder_modes=set()), _is_fusion_mode=lambda _: False)
    setattr(owner, method, lambda: marker)
    result = DEFAULT_MODE_PAGE_REGISTRY.resolve(owner, mode)
    assert result.matched
    assert result.page is marker
