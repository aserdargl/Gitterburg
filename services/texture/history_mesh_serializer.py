"""PyVista mesh serialization for Texture Studio history."""

from pathlib import Path
from typing import Any, Protocol

from services.result import Result
from services.work_directory import disk_write_guard


class TextureHistoryMeshSerializer(Protocol):
    """Serializes mesh objects used by Texture Studio history."""

    def save(self, mesh: Any, path: Path) -> Result[None]:
        """Write a mesh to a binary file."""
        ...

    def load(self, path: Path) -> Result[Any]:
        """Read a mesh from a binary file."""
        ...


class PyVistaTextureHistoryMeshSerializer:
    """Stores PyVista meshes in binary legacy VTK format."""

    def save(self, mesh: Any, path: Path) -> Result[None]:
        """Write a mesh without retaining an in-memory history copy."""
        try:
            estimated_bytes = int(getattr(mesh, "actual_memory_size", 0)) * 1024 + 65536
            with disk_write_guard(path.parent, estimated_bytes):
                mesh.save(str(path), binary=True)
        except Exception as error:
            return Result.fail(str(error))
        return Result.ok(None)

    def load(self, path: Path) -> Result[Any]:
        """Read a persisted history mesh."""
        try:
            import pyvista as pv

            return Result.ok(pv.read(path))
        except Exception as error:
            return Result.fail(str(error))
