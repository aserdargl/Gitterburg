"""Portable, independent surface snapshots shared by application workspaces."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
from uuid import uuid4

from services.result import Result

OBJECTS_STATE_KEY = "workspace_objects"
TEXTURE_TARGET = "Texture Studio"


@dataclass(frozen=True)
class WorkspaceObject:
    """A named surface in millimetres, retaining its original coordinates."""

    identifier: str
    name: str
    source_mode: str
    surface_xml: str
    parameters: dict
    unit: str = "mm"


class WorkspaceObjectLibrary:
    """Own snapshots without exposing mutable source geometry."""

    def __init__(self) -> None:
        self._objects: dict[str, WorkspaceObject] = {}
        self.generation = 0

    def objects(self) -> tuple[WorkspaceObject, ...]:
        """Return detached records in insertion order."""
        return tuple(deepcopy(item) for item in self._objects.values())

    def add(self, item: WorkspaceObject) -> None:
        """Store an independent snapshot."""
        self._objects[item.identifier] = deepcopy(item)

    def state(self) -> list[dict]:
        """Return JSON-compatible project data."""
        return [asdict(item) for item in self._objects.values()]

    def apply_prepared_restore(self, prepared: WorkspaceObjectLibrary) -> None:
        """Commit a worker-validated library while retaining injected ownership."""
        self._objects = dict(prepared._objects)
        self.generation += 1

    def restore(self, state: list[dict]) -> Result[None]:
        """Validate the whole library before replacing the current one."""
        if not isinstance(state, list):
            return Result.fail("Invalid object library.")
        restored = {}
        for data in state:
            try:
                item = WorkspaceObject(**data)
            except (TypeError, ValueError):
                return Result.fail("Invalid object record.")
            if (not isinstance(item.identifier, str) or not item.identifier
                    or item.identifier in restored or item.unit != "mm"
                    or not isinstance(item.parameters, dict) or not isinstance(item.name, str)):
                return Result.fail("Invalid object metadata.")
            result = object_surface(item)
            if not result.is_success:
                return Result.fail(result.error)
            restored[item.identifier] = deepcopy(item)
        self._objects = restored
        self.generation += 1
        return Result.ok(None)


def snapshot_surface(mesh, name: str, mode: str, parameters: dict) -> Result[WorkspaceObject]:
    """Serialize full surface geometry and data arrays without changing the source."""
    from vtkmodules.vtkIOXML import vtkXMLPolyDataWriter

    if mesh is None or mesh.n_cells == 0 or not name.strip():
        return Result.fail("Generate or import a surface before adding an object.")
    writer = vtkXMLPolyDataWriter()
    writer.SetInputData(mesh)
    writer.SetDataModeToBinary()
    writer.WriteToOutputStringOn()
    if not writer.Write():
        return Result.fail("Object geometry could not be stored.")
    xml = writer.GetOutputString()
    if isinstance(xml, bytes):
        xml = xml.decode("utf-8")
    return Result.ok(WorkspaceObject(uuid4().hex, name.strip(), mode, xml, deepcopy(parameters)))


def object_surface(item: WorkspaceObject, target: str = TEXTURE_TARGET) -> Result:
    """Decode a fresh surface for a compatible destination."""
    import pyvista as pv
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader

    if target != TEXTURE_TARGET:
        return Result.fail(f"Unsupported object destination: {target}")
    if not isinstance(item.surface_xml, str) or "<VTKFile" not in item.surface_xml:
        return Result.fail("Invalid object geometry.")
    reader = vtkXMLPolyDataReader()
    reader.ReadFromInputStringOn()
    reader.SetInputString(item.surface_xml)
    reader.Update()
    mesh = pv.wrap(reader.GetOutput()).copy(deep=True)
    if reader.GetErrorCode() or mesh.n_cells == 0:
        return Result.fail("Object surface could not be restored.")
    return Result.ok(mesh)


def capture_product_surface(model, mesh):
    """Materialize all product chunks on a detached model, never a display proxy."""
    from copy import copy

    import numpy as np
    import pyvista as pv

    from services.model_mesh_parts import materialize_model_mesh

    if model is None:
        return mesh.copy(deep=True) if mesh is not None else None
    vertices, faces = materialize_model_mesh(copy(model))
    cells = np.column_stack((np.full(len(faces), 3), faces)).ravel()
    return pv.PolyData(vertices.copy(), cells)


def freeze_product_source(model, mesh) -> tuple:
    """Copy only mesh inputs; native CAD handles and field caches stay on their owner."""
    from types import SimpleNamespace

    from services.mesh_chunk import MeshChunk

    if model is None:
        return None, mesh.copy(deep=True) if mesh is not None else None
    return SimpleNamespace(
        vertices=model.vertices.copy(), faces=model.faces.copy(),
        mesh_chunks=tuple(MeshChunk(part.vertices.copy(), part.faces.copy())
                          for part in (getattr(model, "mesh_chunks", ()) or ())),
        profile=deepcopy(getattr(model, "profile", {})),
    ), None
