"""Open the RustMesh desktop workspace with an optional library surface."""

import os
from pathlib import Path
import shutil
from uuid import uuid4

from PySide6.QtCore import QDir, QProcess

from services.workspace_objects import object_surface


def launch_rustmesh(library=None, identifier=None) -> None:
    """Start RustMesh independently of the Gitterburg window."""
    executable = "RustMesh.exe" if os.name == "nt" else "RustMesh"
    configured = os.environ.get("GITTERBURG_RUSTMESH_EXECUTABLE")
    if configured:
        program = Path(configured).expanduser().resolve()
    else:
        sibling = Path(__file__).resolve().parents[2] / "RustMesh" / "target" / "desktop" / executable
        program = sibling if sibling.is_file() else Path(shutil.which(executable) or executable)
    if not program.is_file():
        raise FileNotFoundError("RustMesh executable not found. Set GITTERBURG_RUSTMESH_EXECUTABLE to its full path.")

    arguments = []
    staged = None
    try:
        if identifier is not None:
            from vtkmodules.vtkIOGeometry import vtkOBJWriter

            item = library.get(identifier)
            if item is None:
                raise ValueError("The object is no longer in the library.")
            result = object_surface(item)
            if not result.is_success:
                raise ValueError(result.error)
            surface = result.value.triangulate(pass_verts=False, pass_lines=False)
            if not surface.n_cells:
                raise ValueError("The object has no surface faces.")
            transfer = uuid4().hex
            staged = Path(QDir.tempPath()) / f"gitterburg-rustmesh-{transfer}.obj"
            writer = vtkOBJWriter()
            writer.SetFileName(str(staged))
            writer.SetInputData(surface)
            if not writer.Write() or writer.GetErrorCode() or not staged.is_file():
                raise OSError("Could not prepare the object geometry for RustMesh.")
            arguments = ["--gitterburg-object", transfer, f"--object-name={item.name}"]
        started, _pid = QProcess.startDetached(str(program), arguments, str(program.parent))
        if not started:
            raise OSError(f"Could not open RustMesh ({program}).")
    except Exception:
        if staged is not None:
            staged.unlink(missing_ok=True)
        raise
