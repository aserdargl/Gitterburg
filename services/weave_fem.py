"""Local RustFEM axial check and RustMech TET4 exchange on a uniform voxel grid."""

import json
import os
from pathlib import Path
import shutil

import subprocess
from tempfile import TemporaryDirectory
from core.weave_units import MIN_SIZE_MM
import numpy as np


def solver_path():
    override = os.getenv("RUSTMECH_RUSTFEM_EXEC")
    if override:
        return override
    installed = shutil.which("rustfem", path=os.environ.get("PATH", ""))
    if installed:
        return installed
    cache = Path.home() / ".local/share/RustMech/rustfem-build"
    binary = "rustfem.exe" if os.name == "nt" else "rustfem"
    return max(cache.glob("*/release/" + binary), key=lambda p: p.stat().st_mtime, default=None)


def voxel_mesh(vertices, faces, pitch):
    import pyvista as pv
    from scipy.ndimage import label
    from vtkmodules.vtkImagingStencil import vtkPolyDataToImageStencil, vtkImageStencilToImage
    from vtkmodules.util.numpy_support import vtk_to_numpy

    if not np.isfinite(pitch) or pitch < MIN_SIZE_MM:
        raise ValueError("Invalid FEM spacing")
    lo, hi = vertices.min(0), vertices.max(0)
    shape = np.ceil((hi - lo) / pitch).astype(int)
    if np.prod(shape.astype(float)) > 50_000_000 or min(shape) < 2:
        raise ValueError("Check FEM spacing. Use 2 or more cells per dimension and at most 50M grid cells.")
    origin = (hi + lo - shape * pitch) / 2
    source = vtkPolyDataToImageStencil()
    source.SetInputData(pv.PolyData.from_regular_faces(vertices, faces))
    source.SetOutputSpacing(pitch, pitch, pitch)
    source.SetOutputOrigin(*(origin + pitch / 2))
    source.SetOutputWholeExtent(0, shape[0] - 1, 0, shape[1] - 1, 0, shape[2] - 1)
    convert = vtkImageStencilToImage()
    convert.SetInputConnection(source.GetOutputPort())
    convert.SetInsideValue(1)
    convert.SetOutsideValue(0)
    convert.SetOutputScalarTypeToUnsignedChar()
    convert.Update()
    mask = vtk_to_numpy(convert.GetOutput().GetPointData().GetScalars()).reshape(shape, order="F")
    count = np.count_nonzero(mask)
    if not 0 < count <= 800_000:
        raise ValueError("Empty mesh or over 800000 HEX8 cells. Adjust FEM spacing.")
    if label(mask)[1] != 1:
        raise ValueError("Disconnected FEM mesh. Check joints and spacing.")
    offsets = np.array(
        [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]
    )
    strides = np.array([(shape[1] + 1) * (shape[2] + 1), shape[2] + 1, 1])
    indices = (np.argwhere(mask) @ strides)[:, None] + offsets @ strides
    ids, cells = np.unique(indices, return_inverse=True)
    points = origin + np.column_stack(np.unravel_index(ids, shape + 1)) * pitch
    return points, cells.reshape(-1, 8)


def export_tets(path, points, cells):
    import pyvista as pv

    ring = [1, 2, 3, 7, 4, 5, 1]
    tet = cells[:, [[0, a, b, 6] for a, b in zip(ring, ring[1:])]].reshape(-1, 4)
    pv.UnstructuredGrid({pv.CellType.TETRA: tet}, points).save(path)


def solve(exe, path, points, cells, young, nu, strain):
    if not exe or not Path(exe).is_file():
        raise ValueError("RustFEM executable missing. Set RUSTMECH_RUSTFEM_EXEC.")
    if not (0 < young and -1 < nu < 0.5 and 0 < strain <= 1):
        raise ValueError("Invalid linear compression settings")
    with TemporaryDirectory(suffix="_x") as tmp:
        folder = Path(tmp)
        mesh = folder / "weave.txt"
        with mesh.open("w", encoding="ascii") as f:
            print(len(points), len(cells), 0, file=f)
            np.savetxt(f, points / 1000, fmt="%.17g")
            np.savetxt(f, cells, fmt="%d")
        command = [
            str(exe),
            "--mode",
            "linear",
            "--test",
            "compression",
            "--geom",
            "active_mesh",
            "--mesh-file",
            mesh.name,
            "--material",
            "custom",
            "--E",
            str(young),
            "--nu",
            str(nu),
            "--height",
            str(np.ptp(points[:, 2])),
            "--clamped",
            "--steps",
            "1",
            "--travel-mm",
            str(np.ptp(points[:, 2]) * strain / 100),
            "--json-out",
            "result.json",
            "--vtk",
            "result.vtk",
        ]
        job = subprocess.run(
            command,
            cwd=tmp,
            capture_output=True,
            timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if job.returncode:
            raise ValueError((job.stderr or job.stdout).decode(errors="replace")[-500:] or "RustFEM failed")
        data = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        travel = np.ptp(points[:, 2]) * strain / 100
        if (
            data["status"] != "completed"
            or data["mode"] != "linear"
            or not np.isclose(data["axial_displacement_mm"], -travel, rtol=0.001)
            or not np.isclose(data["bottom_force_n"], -data["top_force_n"], rtol=0.001)
            or not data["bottom_force_n"] > 0
        ):
            raise ValueError("RustFEM displacement or force check failed")
        result = dict(
            mesh="HEX8",
            young_gpa=young,
            poisson=nu,
            strain_percent=strain,
            pitch_mm=float(np.min(np.ptp(points[cells[0]], axis=0))),
            travel_mm=travel,
            reaction_n=data["bottom_force_n"],
            max_von_mises_mpa=data["max_von_mises_mpa"],
            nodes=data["nodes"],
            elements=data["elements"],
            support="clamped",
            axis="Z",
            mode="linear compression",
        )
        Path(path).write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        return result
