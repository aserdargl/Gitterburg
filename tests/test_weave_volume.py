"""Body volume, variable ring counts and local solver exchange."""

import json
import os
import numpy as np
import pytest
from core.weave import network
from core.weave_design import defaults, topology, preset
from core.weave_density import default_density
from core.weave_shape import default_profile
from core.weave_wrap import checked
from core.weave_volume import reference
from core.weave_surfaces import SHAPES
from services.weave_fem import voxel_mesh, export_tets, solve, solver_path
from services.weave_solid import build_weave_solid, SolidSettings


@pytest.mark.parametrize("shape", SHAPES)
def test_deformed_body_and_rings(shape):
    config = dict(shape=shape, size=(20.0, 18.0, 25.0), levels=[-4.0, 0.0, 5.0], wrap=checked({}))
    a, b = reference(**config)
    cage = ((np.full(3, -50.0), np.full(3, 50.0)), np.zeros((2, 2, 2, 3)))
    cage[1][0, :, :, 0] = -10.0
    cage[1][1, :, :, 0] = 10.0
    c, d = reference(**config, cage=cage)
    assert c == pytest.approx(1.2 * a, rel=0.0005)
    np.testing.assert_allclose(d, 1.2 * b, rtol=0.001)
    density = dict(default_density(), curves={"Z": preset(3)})
    div, extra = topology(
        shape, (12, 6, 4), dict(defaults(), adaptive=True), density, shape == "Cylinder", True, []
    )
    assert len(set(extra["rings"])) > 1
    pts, edges, spans = network(
        shape,
        config["size"],
        div,
        "Woven",
        density=density,
        volume=shape == "Cylinder",
        wrap=dict(cut=True, rails=True, straps=True),
        **extra,
    )
    assert {i for pair in edges for i in pair} == set(range(len(pts)))
    for key, path in spans.items():
        assert key in edges
        np.testing.assert_allclose(path[[0, -1]], pts[list(key)], atol=1e-8)


def test_nominal_volume():
    def measure(name, **kw):
        return reference(name, (20.0, 12.0, 30.0), [0.0], **kw)[0]

    assert measure("Sphere") == pytest.approx(4000 * np.pi / 3)
    assert measure("Sphere", polar=(60, 60)) == pytest.approx(np.pi * (1000 - 250 / 3))
    assert measure("Cylinder") == pytest.approx(3000 * np.pi)
    assert measure("Torus") == pytest.approx(2 * np.pi**2 * 16 * 36)
    assert measure("Cone") == pytest.approx(1000 * np.pi)
    assert measure("Box") == pytest.approx(7200)
    assert measure("Wrap", wrap=checked(dict(sweep=180, upper=180))) == pytest.approx(900 * np.pi)
    profile = dict(default_profile(), sections=[[0, 100, 100, 0], [100, 200, 200, 45]])
    assert measure("Cylinder", profile=profile) == pytest.approx(7000 * np.pi)
    assert measure("Box", axis="X", profile=profile) == pytest.approx(16800, rel=0.001)


def test_fem_and_nominal_density(tmp_path):
    import pyvista as pv

    body = dict(shape="Cylinder", size=(12.0, 12.0, 16.0))
    pts, edges, _ = network("Cylinder", body["size"], (8, 4, 2), "Grid")
    model = build_weave_solid([pts[list(i)] for i in edges], SolidSettings(width=2.4), reference_body=body)
    assert model.stats.relative_density == pytest.approx(model.stats.solid_volume / (576 * np.pi))
    np.testing.assert_allclose(model.profile["reference_areas"], 36 * np.pi)
    vertices, cells = voxel_mesh(model.vertices, model.faces, 0.8)
    export_tets(tmp_path / "mesh.vtu", vertices, cells)
    grid = pv.read(tmp_path / "mesh.vtu")
    assert grid.n_cells == 6 * len(cells)
    assert grid.volume == pytest.approx(0.8**3 * len(cells))
    tets = grid.points[grid.cells_dict[10]]
    assert np.all(np.linalg.det(tets[:, 1:] - tets[:, :1]) > 0)
    if os.getenv("WEAVE_TEST_SOLVER"):
        output = tmp_path / "solution.json"
        result = solve(solver_path(), output, vertices, cells, 2, 0.3, 0.1)
        assert json.loads(output.read_text()) == result and result["reaction_n"] > 0
