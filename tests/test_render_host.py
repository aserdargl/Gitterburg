"""Render host inventory, real-MRO providers and offscreen-safe contracts."""

import ast
import inspect
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from main_ui import GitterburgApp
from ui_components import main_window_state, render_host
from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
from ui_components.render_scalar_mixin import RenderScalarMixin
from ui_components.render_section_mixin import RenderSectionMixin

CONSUMERS = (RenderCameraSceneMixin, RenderScalarMixin, RenderSectionMixin)


def _accesses(tree):
    names = {node.attr for node in ast.walk(tree)
             if isinstance(node, ast.Attribute)
             and isinstance(node.value, ast.Name) and node.value.id == "self"}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in {"getattr", "hasattr", "setattr"}
                and len(node.args) > 1 and isinstance(node.args[0], ast.Name)
                and node.args[0].id == "self" and isinstance(node.args[1], ast.Constant)):
            names.add(node.args[1].value)
    return names


def _contracts():
    tree = ast.parse(inspect.getsource(render_host))
    return {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}


def _members(contract):
    return {node.target.id: node.annotation for node in contract.body
            if isinstance(node, ast.AnnAssign)} | {
                node.name: node for node in contract.body if isinstance(node, ast.FunctionDef)}


def _optional(annotation):
    return (isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr)
            and isinstance(annotation.right, ast.Constant) and annotation.right.value is None)


def test_contract_covers_all_external_self_accesses():
    """Include direct stores and the constant actor/button reflection loops."""
    trees = [ast.parse(inspect.getsource(cls)) for cls in CONSUMERS]
    methods = {node.name for tree in trees for node in tree.body[0].body
               if isinstance(node, ast.FunctionDef)}
    accesses = set().union(*(_accesses(tree) for tree in trees)) - methods
    # Nonliteral getattr loops are separately bounded by these literal tuples.
    camera = inspect.getsource(RenderCameraSceneMixin)
    for name in ("gradient_button", "csa_button", "field_view_button"):
        assert f'"{name}"' in camera
        accesses.add(name)
    members = [name for contract in _contracts().values() for name in _members(contract)]
    assert len(members) == len(set(members))
    assert set(members) == accesses


def test_real_app_mro_provides_contract_members_without_a_window():
    """Inspect MRO writes/methods and the actual startup state helper."""
    providers = set()
    for cls in GitterburgApp.__mro__:
        providers.update(vars(cls))
        if cls.__module__.startswith(("ui_components.", "main_ui")):
            tree = ast.parse(inspect.getsource(cls))
            providers.update(node.attr for node in ast.walk(tree)
                             if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
                             and isinstance(node.value, ast.Name) and node.value.id == "self")
    state = ast.parse(inspect.getsource(main_window_state))
    providers.update(node.attr for node in ast.walk(state)
                     if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
                     and isinstance(node.value, ast.Name) and node.value.id == "window")
    for contract in _contracts().values():
        for member, annotation in _members(contract).items():
            assert member in providers or _optional(annotation), member
    assert "Optional members may be absent" in render_host.__doc__


@pytest.mark.parametrize("consumer", CONSUMERS)
def test_host_import_is_type_checking_only(consumer):
    tree = ast.parse(Path(inspect.getfile(consumer)).read_text(encoding="utf-8-sig"))
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
               and node.module == "ui_components.render_host"]
    guarded = [node for block in tree.body if isinstance(block, ast.If)
               and isinstance(block.test, ast.Name) and block.test.id == "TYPE_CHECKING"
               for node in ast.walk(block) if isinstance(node, ast.ImportFrom)]
    assert imports and all(node in guarded for node in imports)


def test_absent_viewport_has_clear_error_and_preview_refresh_is_safe():
    host = SimpleNamespace()
    with pytest.raises(RuntimeError, match="3D preview viewport is unavailable"):
        RenderCameraSceneMixin._ensure_render_viewport(host)
    RenderScalarMixin._refresh_embedded_preview(host)
    assert vars(host) == {}


def test_failed_viewport_initialization_keeps_existing_error():
    host = SimpleNamespace(plotter=None, preview_vtk_widget=None)
    host._initialize_preview_viewport = Mock()
    with pytest.raises(RuntimeError, match="3D preview viewport is unavailable"):
        RenderCameraSceneMixin._ensure_render_viewport(host)
    host._initialize_preview_viewport.assert_called_once_with()
    assert host.plotter is None
    RenderScalarMixin._refresh_embedded_preview(host)


def test_raising_initializer_preserves_exception():
    host = SimpleNamespace(_initialize_preview_viewport=Mock(side_effect=ValueError("setup")))
    with pytest.raises(ValueError, match="setup"):
        RenderCameraSceneMixin._ensure_render_viewport(host)


def test_initialized_viewport_is_reused_and_preview_updated():
    host = SimpleNamespace(preview_vtk_widget=Mock())
    plotter = object()
    host._initialize_preview_viewport = Mock(side_effect=lambda: setattr(host, "plotter", plotter))
    RenderCameraSceneMixin._ensure_render_viewport(host)
    RenderCameraSceneMixin._ensure_render_viewport(host)
    RenderScalarMixin._refresh_embedded_preview(host)
    assert host.plotter is plotter
    host._initialize_preview_viewport.assert_called_once_with()
    host.preview_vtk_widget.update.assert_called_once_with()


def test_optional_controllers_none_skip_dependent_operations():
    host = SimpleNamespace(surface_interaction_controller=None, selection_controller=None,
                           current_mode="Texture Studio")
    RenderCameraSceneMixin._sync_surface_interaction_targets(host)
    RenderCameraSceneMixin._sync_texture_selection_target(host)
    assert not hasattr(host, "plotter")


def test_section_without_model_or_mesh_keeps_empty_results():
    host = SimpleNamespace(current_model=None, current_mesh=None)
    assert RenderSectionMixin._section_signed_field(host) is None
    assert RenderSectionMixin._section_bounds(host) is None
    assert RenderScalarMixin._region_overlay_for_display(host) is None
