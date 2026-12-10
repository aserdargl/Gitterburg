"""Physical panel dimensions, axis selection and persistent UI edits."""
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QButtonGroup, QLineEdit, QPushButton

from services.advanced_porous_model_builder import _sandwich_binary
from services.cad_sandwich_geometry import cad_sandwich_panels
from services.cad_geometry_operations import solid_volume
from services.left_panel_state_repository import LeftPanelStateRepository
from services.model_generation_context import build_model_generation_context
from services.model_service import generate_model
from services.model_service_shape_fields import _outward_sandwich_signed_field
from services.sandwich_dimensions import panel_dimension_problem
from ui_components.sandwich_dimension_controls import create_sandwich_dimension_row, restore_sandwich_dimensions


def values(axis="z", size=22.):
    return dict(length=20., width=20., height=20., boundary="Cuboid", sandwich_enabled=True,
                sandwich_thickness=1., sandwich_axis=axis, **{f"sandwich_size_{name}": size for name in "xyz"})


@pytest.mark.parametrize("axis", "xyz")
@pytest.mark.parametrize("size", (18., 22.))
def test_centered_panel_field_and_grid(axis, size):
    request = values(axis, size)
    normal = "xyz".index(axis)
    lateral = (normal + 1) % 3
    context = build_model_generation_context(request, lambda *_: (0.,) * 6)
    assert context.grid_lengths[normal] == 22.
    assert context.grid_lengths[lateral] == max(20., size)
    assert context.object_offset[lateral] == max((size - 20.) / 2., 0.)
    coordinates = [np.array([10., 10., 10.]) for _ in range(3)]
    coordinates[normal] = np.full(3, .5)
    coordinates[lateral] = np.array([10., 10. + size / 2. - .1, 10. + size / 2. + .1])
    field = _outward_sandwich_signed_field(*coordinates, [20.] * 3, "Cuboid", 0., 1., axis, request)
    assert np.all(field[:2] < 0)
    assert field[2] > 0


@pytest.mark.parametrize("axis", "xyz")
@pytest.mark.parametrize("size", (18., 22.))
def test_native_panel_spans(axis, size):
    panels = cad_sandwich_panels(values(axis, size))
    assert len(panels) == 2
    assert all(solid_volume(panel) == pytest.approx(size * size) for panel in panels)


@pytest.mark.parametrize("axis", "xyz")
def test_generated_mesh_has_wide_and_narrow_panels(axis):
    normal = "xyz".index(axis)
    lateral = [index for index in range(3) if index != normal]
    request = values(axis)
    request.update(cell=10., mesh=.5, lattice_family="tpms", tpms="Gyroid", density=30.)
    request[f"sandwich_size_{'xyz'[lateral[1]]}"] = 18.
    model = generate_model("Normal", request, mesh_pts_override=32, point_budget=150000)
    lower = model.vertices[model.vertices[:, normal] < .5]
    upper = model.vertices[model.vertices[:, normal] > 21.5]
    assert len(lower) and len(upper)
    for panel in (lower, upper):
        assert np.ptp(panel[:, lateral[0]]) == pytest.approx(22., abs=.05)
        assert np.ptp(panel[:, lateral[1]]) == pytest.approx(18., abs=.05)


@pytest.mark.parametrize("size", (18., 22.))
def test_binary_panels_resize_without_expanding_core(size):
    core = np.zeros((41, 41, 41), dtype=bool)
    core[18:23, 18:23, :] = True
    binary, lengths, offset = _sandwich_binary(core, values(size=size), (20.,) * 3)
    assert lengths == (max(size, 20.), max(size, 20.), 22.)
    assert offset == (max((size - 20.) / 2., 0.), max((size - 20.) / 2., 0.), 1.)
    step = lengths[0] / (binary.shape[0] - 1)
    occupied = np.flatnonzero(binary[:, binary.shape[1] // 2, 1])
    assert (occupied[-1] - occupied[0]) * step == pytest.approx(size, abs=step)
    assert np.count_nonzero(binary[:, :, binary.shape[2] // 2]) == 25


def ui():
    app = SimpleNamespace(inputs={}, input_meta={})
    for axis in "xyz":
        app.inputs[f"Normal_l{axis}"] = QLineEdit("20")
        app.inputs[f"Normal_sandwich_axis_{axis}"] = QPushButton(axis)
        app.inputs[f"Normal_sandwich_axis_{axis}"].setCheckable(True)
    group = QButtonGroup()
    for axis in "xyz":
        group.addButton(app.inputs[f"Normal_sandwich_axis_{axis}"])
    app.inputs["Normal_sandwich_axis_z"].setChecked(True)
    toggle = QPushButton("Sandwich")
    toggle.setCheckable(True)
    builder = SimpleNamespace(app=app, _numeric_input_width_px=lambda: 46)
    row = create_sandwich_dimension_row(builder, "Normal", toggle)
    app.keepalive = (row, toggle, group)
    return app, toggle


def test_input_state_survives_reopen_and_sample_changes(tmp_path):
    qapp = QApplication.instance() or QApplication([])
    app, toggle = ui()
    toggle.setChecked(True)
    app.inputs["Normal_sandwich_size_x"].setText("22")
    app.inputs["Normal_sandwich_size_y"].setText("18")
    toggle.setChecked(False)
    toggle.setChecked(True)
    assert app.inputs["Normal_sandwich_size_x"].text() == "22"
    saved = {key: widget.text() for key, widget in app.inputs.items() if isinstance(widget, QLineEdit)}
    path = tmp_path / "left_panel_state.json"
    repository = LeftPanelStateRepository()
    assert repository.save(path, {"inputs": saved}).is_success
    reopened, reopened_toggle = ui()
    loaded = repository.load(path).value["inputs"]
    # Even reversed restoration order must retain explicit panel dimensions.
    for key, value in reversed(list(loaded.items())):
        reopened.inputs[key].setText(value)
    restore_sandwich_dimensions(reopened, loaded)
    reopened_toggle.setChecked(True)
    assert reopened.inputs["Normal_sandwich_size_x"].text() == "22"
    assert reopened.inputs["Normal_sandwich_size_y"].text() == "18"
    reopened.inputs["Normal_lx"].setText("25")
    assert reopened.inputs["Normal_sandwich_size_x"].text() == "25"
    assert reopened.inputs["Normal_sandwich_size_y"].text() == "18"
    reopened.inputs["Normal_lx"].setText("")
    assert reopened.inputs["Normal_sandwich_size_x"].text() == "25"
    assert qapp is not None


def test_all_panel_dimensions_share_one_row_and_follow_the_sandwich_toggle():
    app, toggle = ui()
    keys = [f"Normal_sandwich_size_{axis}" for axis in "xyz"]
    fields = [app.inputs[key] for key in keys]
    labels = [app.input_meta[key]["label"] for key in keys]
    row = fields[0].parentWidget()
    assert all(field.parentWidget() is row and not field.isHidden() and not field.isEnabled() for field in fields)
    assert [label.text() for label in labels] == ["X", "Y", "Z"]
    assert [row.layout().indexOf(field) for field in fields] == [1, 3, 5]
    assert len({app.input_meta[key]["unit"] for key in keys}) == 1

    toggle.setChecked(True)
    assert all(field.isEnabled() for field in fields)
    app.inputs["Normal_sandwich_axis_x"].setChecked(True)
    assert all(field.isEnabled() and not field.isHidden() for field in fields)
    toggle.setChecked(False)
    assert all(not field.isHidden() and not field.isEnabled() for field in fields)


@pytest.mark.parametrize("invalid", (0., -1., float("nan"), float("inf")))
def test_invalid_panel_size_is_rejected(invalid):
    assert panel_dimension_problem((20.,) * 3, dict(values(), sandwich_size_x=invalid), "z")
