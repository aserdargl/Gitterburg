from __future__ import annotations

from pathlib import Path

from ui_components.main_window_project_restore_mixin import _material_opacity_from_project
from ui_components.render_mixin import RenderMixin
from ui_components.render_style_constants import MATERIAL_OPACITY_DEFAULT


ROOT = Path(__file__).resolve().parents[1]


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


def test_display_dialog_reuses_mesh_settings_path() -> None:
    """Opacity UI must reuse the existing mesh toggle and edge setters."""
    source = (ROOT / "ui_components" / "appearance_section_mixin.py").read_text(encoding="utf-8")
    assert "self._make_display_mesh_edges_button(False)" in source
    assert "self.on_material_opacity_changed" in source
    assert "self._set_surface_mesh_edge_opacity" in source
    assert "self._set_surface_mesh_edge_color" in source


def test_legacy_opacity_overrides_do_not_return() -> None:
    """Scalar and regional render paths must not overwrite object opacity."""
    source = (ROOT / "ui_components" / "render_scalar_mixin.py").read_text(encoding="utf-8")
    assert "prop.SetOpacity(1.0)" not in source
    assert "prop.SetOpacity(opacity)" not in source
    assert "self._style_main_mesh_actor(region_mesh.actor, opacity)" in source


def test_project_opacity_falls_back_for_old_or_invalid_projects() -> None:
    """Projects without opacity settings must restore the opaque default."""
    assert _material_opacity_from_project(None) == MATERIAL_OPACITY_DEFAULT
    assert _material_opacity_from_project("invalid") == MATERIAL_OPACITY_DEFAULT
    assert _material_opacity_from_project(-20) == 0
    assert _material_opacity_from_project(140) == 100


def test_project_payload_persists_opacity_and_mesh_visibility() -> None:
    """Project save must retain both object opacity and the mesh toggle."""
    source = (ROOT / "ui_components" / "main_window_project_state_mixin.py").read_text(encoding="utf-8")
    assert '"material_opacity": self.material_opacity' in source
    assert '"surface_mesh_edges_enabled": self.surface_mesh_edges_enabled' in source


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

