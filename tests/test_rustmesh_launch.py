"""Exercise the RustMesh handoff without opening a visible process."""

from pathlib import Path

import numpy as np
import pyvista as pv
import pytest

from services.rustmesh_launch import launch_rustmesh
from services.workspace_objects import WorkspaceObjectLibrary, snapshot_surface


@pytest.mark.parametrize("started", [True, False])
def test_transfer_preserves_object_name_coordinates_and_faces(tmp_path, monkeypatch, started):
    executable = tmp_path / "RustMesh.exe"
    executable.touch()
    monkeypatch.setenv("GITTERBURG_RUSTMESH_EXECUTABLE", str(executable))
    monkeypatch.setattr("services.rustmesh_launch.QDir", type("Temp", (), {"tempPath": lambda: str(tmp_path)}))
    library = WorkspaceObjectLibrary(tmp_path / "objects.sqlite3")
    surface = pv.Cube().triangulate()
    surface.points = surface.points.astype(np.float64) + [12.1234567890123, -1.25, 5.0]
    record = library.add(snapshot_surface(surface, "K\u00fc\u00e7\u00fck / 01", "Normal", {}).value)
    paths = []

    def launch(program, arguments, directory):
        option, token, name = arguments
        assert (program, directory) == (str(executable), str(tmp_path))
        assert option == "--gitterburg-object"
        assert name == f"--object-name={record.name}"
        path = Path(directory) / f"gitterburg-rustmesh-{token}.obj"
        paths.append(path)
        lines = path.read_text().splitlines()
        vertices = [line.split()[1:] for line in lines if line.startswith("v ")]
        faces = [[index.split("/")[0] for index in line.split()[1:]]
                 for line in lines if line.startswith("f ")]
        np.testing.assert_allclose(np.asarray(vertices, dtype=float), surface.points, rtol=0, atol=1e-13)
        np.testing.assert_array_equal(np.asarray(faces, dtype=int) - 1, surface.regular_faces)
        return started, 123

    monkeypatch.setattr("services.rustmesh_launch.QProcess", type("Process", (), {"startDetached": launch}))
    if started:
        launch_rustmesh(library, record.identifier)
    else:
        with pytest.raises(OSError, match="Could not open RustMesh"):
            launch_rustmesh(library, record.identifier)
    assert len(paths) == 1
    assert paths[0].exists() == started
    assert library.get(record.identifier) == record
