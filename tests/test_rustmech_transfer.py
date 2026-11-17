"""Transfer exact products through the real shared-pool protocol."""
from pathlib import Path
from unittest.mock import Mock, patch

import pyvista as pv

from services.design_exchange import list_designs, read_design
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin


def host(mesh):
    owner = MainWindowGeometryProjectMixin()
    owner.current_language = "EN"
    owner.current_mode = "Normal"
    owner.current_model = None
    owner.current_mesh = mesh
    owner.current_model_is_visual_preview = False
    owner.current_step_native_source = None
    owner.status = Mock()
    owner._lattice_export_filename = lambda _: "Specimen.stl"
    owner.collect_project_state = lambda: {"inputs": {"Normal_cell": 3}}
    owner._report_error = Mock()
    owner.ensure_product_for_action = Mock()
    owner._export_wall_layer_parts = lambda *_: []
    owner._start_background_task = lambda task, status, work, done, failed, controls: done(work())
    return owner


def test_real_transfer_geometry_metadata_and_repeat_publications(tmp_path, monkeypatch):
    monkeypatch.setenv("RUSTMECH_DESIGN_POOL", str(tmp_path))
    surface = pv.Box(bounds=(0, 4, 0, 3, 0, 6)).triangulate()
    owner = host(surface)
    with patch("ui_components.rustmech_transfer_mixin.QInputDialog.getText", return_value=("Gitter specimen", True)):
        owner.send_to_rustmech()
        owner.send_to_rustmech()
    entries, errors = list_designs()
    assert not errors
    assert len(entries) == 2
    data, path = read_design(entries[0]["id"], verify=True)
    assert data["parameters"]["inputs"]["Normal_cell"] == 3
    assert data["units"] == "mm"
    assert abs(pv.read(path).volume - 72) < 1e-6
    surface.points *= 2
    assert abs(pv.read(path).volume - 72) < 1e-6
    owner.ensure_product_for_action.assert_not_called()


def test_visual_preview_waits_for_exact_generation_before_sending(monkeypatch):
    owner = host(pv.Box().triangulate())
    owner.current_model_is_visual_preview = True
    owner._start_rustmech_transfer = Mock()
    with patch("ui_components.rustmech_transfer_mixin.QInputDialog.getText", return_value=("Exact", True)):
        owner.send_to_rustmech()
    owner._start_rustmech_transfer.assert_not_called()
    owner.ensure_product_for_action.assert_called_once()
    owner.ensure_product_for_action.call_args.args[0]()
    owner._start_rustmech_transfer.assert_called_once_with("Exact")


def test_cancel_does_not_publish_or_generate():
    owner = host(pv.Box().triangulate())
    owner._start_rustmech_transfer = Mock()
    with patch("ui_components.rustmech_transfer_mixin.QInputDialog.getText", return_value=("", False)):
        owner.send_to_rustmech()
    owner._start_rustmech_transfer.assert_not_called()
    owner.ensure_product_for_action.assert_not_called()


def test_both_apps_ship_identical_protocol():
    # Development integration check; the packaged apps remain independent.
    local = Path(__file__).resolve().parents[1] / "services" / "design_exchange.py"
    receiver = local.parents[2] / "RustMech" / "design_exchange.py"
    if receiver.exists():
        assert local.read_bytes() == receiver.read_bytes()
