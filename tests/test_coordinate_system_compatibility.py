from types import SimpleNamespace

import numpy as np

from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_mesh_parts import materialize_model_mesh
from services.workspace_objects import WorkspaceObjectLibrary
from services.model_service import generate_model
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from ui_components.main_window_project_restore_mixin import MainWindowProjectRestoreMixin
from ui_components.main_window_project_state_mixin import MainWindowProjectStateMixin
from ui_components.mode_pages import ModePageBuilder


class TestCoordinateSystemCompatibility:
    """Protect coordinate-system behavior across UI and project state."""

    def test_project_payload_persists_gradient_coordinate_system(self) -> None:
        host = _ProjectStateHost()
        payload = host._project_state_payload({}, _empty_hybrid_state(), {})

        assert payload["gradient_coord_system"] == "spherical"

    def test_project_restore_applies_gradient_coordinate_system(self) -> None:
        host = _ProjectRestoreHost()
        host._restore_coordinate_systems({"gradient_coord_system": "cylindrical"})

        assert host._gradient_coord_system == "cylindrical"
        assert host.page_builder.restored == "cylindrical"

    def test_legacy_gradient_coordinate_moves_out_of_general_map(self) -> None:
        host = _ProjectRestoreHost()
        host._restore_coordinate_systems({"coordinate_systems": {"Gradient": "spherical"}})

        assert host.coordinate_systems == {}
        assert host._gradient_coord_system == "spherical"

    def test_spherical_gradient_exposes_all_native_directions(self) -> None:
        builder = _gradient_builder()
        builder._set_gradient_coordinate_system("spherical")

        assert all(row.visible for row in builder.app._gradient_axis_rows.values())
        assert [label.text for label in builder.app._gradient_axis_labels.values()] == [
            "Radial", "Polar", "Azimuth",
        ]

    def test_native_coordinate_note_keeps_viewport_axes_truthful(self) -> None:
        builder = _gradient_builder()
        text = builder._coordinate_note_text("spherical", "Spherical", mismatch=False)

        assert "viewport and export axes remain Cartesian XYZ" in text

    def test_native_gradient_directions_match_streamed_generation(self) -> None:
        for system, boundary in _native_coordinate_cases():
            full, streamed = _native_gradient_models(system, boundary)
            materialize_model_mesh(full)
            materialize_model_mesh(streamed)
            assert full.vertices.shape == streamed.vertices.shape
            assert full.faces.shape == streamed.faces.shape
            assert abs(full.stats.relative_density - streamed.stats.relative_density) < 1.0e-9
            assert _watertight(full.faces)
            assert _watertight(streamed.faces)


class _ProjectStateHost(MainWindowProjectStateMixin):
    def __init__(self) -> None:
        self.current_language = "EN"
        self.current_main_tab = "lattice"
        self.current_mode = "Gradient"
        self.all_modes = []
        self.coordinate_systems = {}
        self._gradient_coord_system = "spherical"
        self.imported_geometry = None
        self.workspace_objects = WorkspaceObjectLibrary()

    def _collect_mesh_unit_state(self) -> dict:
        return {}

    def _project_appearance_state(self) -> dict:
        return {}


class _ProjectRestoreHost(MainWindowProjectRestoreMixin):
    def __init__(self) -> None:
        self.page_builder = _RestoreBuilder()


class _RestoreBuilder:
    restored = ""

    def _set_gradient_coordinate_system(self, system: str) -> None:
        self.restored = system


class _Probe:
    def __init__(self, checked: bool = False) -> None:
        self.checked = checked
        self.visible = False
        self.text = ""

    def isChecked(self) -> bool:
        return self.checked

    def setChecked(self, checked: bool) -> None:
        self.checked = checked

    def show(self) -> None:
        self.visible = True

    def setText(self, text: str) -> None:
        self.text = text


class _ButtonProbe:
    def setEnabled(self, _enabled: bool) -> None:
        pass

    def setStyleSheet(self, _style: str) -> None:
        pass


def _gradient_builder() -> ModePageBuilder:
    builder = ModePageBuilder.__new__(ModePageBuilder)
    builder._input_button_font_px = lambda: 11
    builder.app = _gradient_app()
    return builder


def _gradient_app() -> SimpleNamespace:
    axes = {"x": _Probe(True), "y": _Probe(), "z": _Probe()}
    return SimpleNamespace(
        _gradient_coord_system="cartesian",
        _gradient_axis_rows={key: _Probe() for key in axes},
        _gradient_axis_checks=axes,
        _gradient_axis_labels={key: _Probe() for key in axes},
        _gradient_btn_cell=_ButtonProbe(),
        _gradient_mode="density",
        _set_gradient_mode=lambda _mode: None,
    )


def _empty_hybrid_state() -> dict:
    return {"region_count": 0, "regions": [], "merge_regions": []}


def _native_gradient_models(system: str, boundary: str):
    values = {**_gradient_values(), "gradient_coord_system": system, "boundary": boundary}
    full = generate_model("Gradient", dict(values))
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    streamed = generate_model_streamed(
        "Gradient", dict(values), context, resolution, None, False, slab_target_voxels=400,
    )
    return full, streamed


def _gradient_values() -> dict:
    return {
        "length": 6.0, "width": 6.0, "height": 6.0, "mesh": 0.5,
        "radius": 3.0, "cell": 2.0, "tpms": "Gyroid", "lattice_family": "tpms",
        "gradient_mode": "density", "grad_x": True, "grad_y": True, "grad_z": True,
        "x_start": 20.0, "x_end": 80.0, "y_start": 25.0, "y_end": 75.0,
        "z_start": 30.0, "z_end": 70.0,
    }


def _native_coordinate_cases() -> tuple[tuple[str, str], ...]:
    return (("cylindrical", "Cylindrical"), ("spherical", "Spherical"))


def _watertight(faces: np.ndarray) -> bool:
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    return bool(len(counts) and np.all(counts == 2))
