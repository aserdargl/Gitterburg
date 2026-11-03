from __future__ import annotations

from source_behavior_fixtures import behavior_window  # noqa: F401


from ui_components.main_window_project_restore_mixin import _material_opacity_from_project
from ui_components.render_mixin import RenderMixin
from ui_components.render_style_constants import MATERIAL_OPACITY_DEFAULT




def test_material_opacity_styles_the_active_actor() -> None:
    """Object opacity must be applied through the shared actor style path."""
    owner = _render_owner(35)
    prop = _FakeActorProperty()
    owner._style_main_mesh_actor(_FakeActor(prop))
    assert prop.opacity == 0.35


def test_region_opacity_is_multiplied_by_object_opacity() -> None:
    """Regional transparency must survive later object-opacity updates."""
    owner = _render_owner(50)
    prop = _FakeActorProperty()
    actor = _FakeActor(prop)
    owner._style_main_mesh_actor(actor, 0.4)
    assert prop.opacity == 0.2
    owner.material_opacity = 25
    owner._style_main_mesh_actor(actor)
    assert prop.opacity == 0.1






def test_project_opacity_falls_back_for_old_or_invalid_projects() -> None:
    """Projects without opacity settings must restore the opaque default."""
    assert _material_opacity_from_project(None) == MATERIAL_OPACITY_DEFAULT
    assert _material_opacity_from_project("invalid") == MATERIAL_OPACITY_DEFAULT
    assert _material_opacity_from_project(-20) == 0
    assert _material_opacity_from_project(140) == 100




def _render_owner(opacity: int):
    return type(
        "OpacityRenderOwner",
        (RenderMixin,),
        {
            "material_opacity": opacity,
            "designer_render_enabled": False,
            "surface_mesh_edges_enabled": False,
        },
    )()


class _FakeActor:
    def __init__(self, prop: "_FakeActorProperty") -> None:
        self._prop = prop

    def GetProperty(self) -> "_FakeActorProperty":
        return self._prop


class _FakeActorProperty:
    def __init__(self) -> None:
        self.opacity = None

    def SetOpacity(self, opacity: float) -> None:
        self.opacity = opacity

    def EdgeVisibilityOff(self) -> None:
        return

    def SetInterpolationToFlat(self) -> None:
        return

    def SetAmbient(self, _value: float) -> None:
        return

    def SetDiffuse(self, _value: float) -> None:
        return

    def SetSpecular(self, _value: float) -> None:
        return

    def SetSpecularPower(self, _value: float) -> None:
        return



def test_display_dialog_reuses_mesh_settings_path(window):
    window._build_appearance_dialog()
    window.material_opacity_slider.setValue(35)
    assert window.material_opacity == 35
    window.appearance_mesh_opacity_slider.setValue(45)
    assert window.surface_mesh_edge_opacity == 45
    window.appearance_mesh_edges_button.click()
    assert window.surface_mesh_edges_enabled == window.appearance_mesh_edges_button.isChecked()
    color, button = next(iter(window.mesh_color_swatch_buttons.items()))
    button.click()
    assert window.surface_mesh_edge_color.upper() == color.upper()


def test_project_payload_persists_opacity_and_mesh_visibility(window):
    window.material_opacity = 37
    window.surface_mesh_edges_enabled = True
    payload = window.collect_project_state()
    assert payload["appearance"]["material_opacity"] == 37
    assert payload["appearance"]["surface_mesh_edges_enabled"] is True


def test_legacy_opacity_overrides_do_not_return(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import pyvista as pv
    import ui_components.render_scalar_mixin as module
    owner = _render_owner(50)
    owner.designer_render_enabled = True
    owner.plotter = Mock()
    owner._region_overlay_for_display = lambda: {"regions": [{"start": 0, "end": 2, "invisibility": 60, "color": "#123456"}]}
    owner._scalar_overlay_enabled = lambda: False
    prop = _FakeActorProperty()
    actor = _FakeActor(prop)
    monkeypatch.setattr(module, "create_render_mesh", lambda *args: SimpleNamespace(actor=actor))
    assert owner._add_region_actor_meshes(pv.Plane(i_resolution=1, j_resolution=1).triangulate())
    assert prop.opacity == 0.2
    assert owner.current_region_mesh_actors == [actor]
