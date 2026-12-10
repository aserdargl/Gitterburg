"""Portable, independent surface snapshots shared by application workspaces."""

from __future__ import annotations

from contextlib import closing, contextmanager
from copy import deepcopy
from dataclasses import dataclass, replace
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from services.result import Result
from services.sample_naming import unique_name

OBJECTS_STATE_KEY = "workspace_objects"
WORKSPACE_OBJECTS_DB = "workspace_objects.sqlite3"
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
    """Store independent surface snapshots in the user's application data."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def _connect(self, timeout: float = 5.0):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=timeout)) as database, database:
            database.execute(
                """CREATE TABLE IF NOT EXISTS objects (
                    identifier TEXT PRIMARY KEY, name TEXT NOT NULL, source_mode TEXT NOT NULL,
                    surface_xml TEXT, parameters TEXT NOT NULL, unit TEXT NOT NULL
                )"""
            )
            yield database

    def entries(self) -> list[tuple[str, str]]:
        """Read menu labels without loading any geometry."""
        with self._connect(timeout=0.15) as database:
            return database.execute(
                "SELECT identifier, name FROM objects WHERE surface_xml IS NOT NULL ORDER BY rowid"
            ).fetchall()

    def add(self, item: WorkspaceObject) -> WorkspaceObject:
        """Commit a new snapshot and reserve its display name in the same transaction."""
        with self._connect() as database:
            database.execute("BEGIN IMMEDIATE")
            names = database.execute("SELECT name FROM objects WHERE surface_xml IS NOT NULL")
            item = replace(item, name=unique_name(item.name, (name for name, in names)))
            self._insert(database, item)
        return item

    def get(self, identifier: str) -> WorkspaceObject | None:
        """Read one snapshot by its stable identifier."""
        with self._connect() as database:
            row = database.execute(
                "SELECT identifier, name, source_mode, surface_xml, parameters, unit "
                "FROM objects WHERE identifier = ? AND surface_xml IS NOT NULL", (identifier,)
            ).fetchone()
        if row is None:
            return None
        identifier, name, mode, xml, parameters, unit = row
        return WorkspaceObject(identifier, name, mode, xml, json.loads(parameters), unit)

    def rename(self, identifier: str, name: str) -> str | None:
        """Rename a live snapshot while preserving the library's unique labels."""
        with self._connect(timeout=0.15) as database:
            database.execute("BEGIN IMMEDIATE")
            names = database.execute(
                "SELECT name FROM objects WHERE identifier != ? AND surface_xml IS NOT NULL", (identifier,)
            )
            name = unique_name(name, (existing for existing, in names))
            row = database.execute(
                "UPDATE objects SET name = ? WHERE identifier = ? AND surface_xml IS NOT NULL RETURNING name",
                (name, identifier),
            ).fetchone()
            return row[0] if row is not None else None

    def remove(self, identifier: str) -> str | None:
        """Discard geometry but retain its ID so old projects cannot resurrect it."""
        with self._connect() as database:
            row = database.execute(
                "UPDATE objects SET surface_xml = NULL, parameters = '{}' "
                "WHERE identifier = ? AND surface_xml IS NOT NULL RETURNING name", (identifier,)
            ).fetchone()
            return row[0] if row is not None else None

    def contains(self, identifier: str) -> bool:
        with self._connect(timeout=0.15) as database:
            return database.execute(
                "SELECT 1 FROM objects WHERE identifier = ? AND surface_xml IS NOT NULL", (identifier,)
            ).fetchone() is not None

    @staticmethod
    def _insert(database, item: WorkspaceObject, *, legacy: bool = False) -> bool:
        conflict = " ON CONFLICT(identifier) DO NOTHING" if legacy else ""
        cursor = database.execute(
            "INSERT INTO objects (identifier, name, source_mode, surface_xml, parameters, unit) "
            "VALUES (?, ?, ?, ?, ?, ?)" + conflict,
            (item.identifier, item.name, item.source_mode, item.surface_xml,
             json.dumps(item.parameters, ensure_ascii=False), item.unit),
        )
        return cursor.rowcount == 1

    def merge_legacy(self, state: list[dict]) -> Result[None]:
        """Import objects embedded in old projects once, respecting earlier deletions."""
        if not isinstance(state, list):
            return Result.fail("Invalid object library.")
        if not state:
            return Result.ok(None)
        try:
            with self._connect() as database:
                known = {identifier for identifier, in database.execute("SELECT identifier FROM objects")}
            seen = set()
            pending = []
            for data in state:
                item = WorkspaceObject(**data)
                if (not isinstance(item.identifier, str) or not item.identifier or item.identifier in seen
                        or item.unit != "mm" or not isinstance(item.parameters, dict)
                        or not isinstance(item.name, str) or not isinstance(item.source_mode, str)):
                    return Result.fail("Invalid object metadata.")
                seen.add(item.identifier)
                if item.identifier in known:
                    continue
                result = object_surface(item)
                if not result.is_success:
                    return Result.fail(result.error)
                pending.append(item)
            if pending:
                with self._connect() as database:
                    database.execute("BEGIN IMMEDIATE")
                    names = [name for name, in database.execute("SELECT name FROM objects WHERE surface_xml IS NOT NULL")]
                    for item in pending:
                        item = replace(item, name=unique_name(item.name, names))
                        if self._insert(database, item, legacy=True):
                            names.append(item.name)
        except (TypeError, ValueError, OSError, sqlite3.Error) as error:
            return Result.fail(f"Could not import project objects: {error}")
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


def workspace_object_fdm_model(mesh, name: str):
    """Build an FDM target from a decoded millimetre surface."""
    import numpy as np

    from core.analysis import MeshStats
    from services.model_entities import GeneratedModel

    surface = mesh.triangulate(pass_verts=False, pass_lines=False)
    faces = np.asarray(surface.faces, dtype=np.int32).reshape(-1, 4)[:, 1:].copy()
    if not len(faces):
        raise ValueError("The object has no surface faces for FDM.")
    lower = tuple(surface.bounds[::2])
    upper = tuple(surface.bounds[1::2])
    bounds_volume = float(np.prod(np.subtract(upper, lower)))
    volume = float(surface.volume)
    density = volume / bounds_volume if bounds_volume > 0 else 0.0
    return GeneratedModel(
        vertices=np.asarray(surface.points).copy(),
        faces=faces,
        stats=MeshStats(density, 1.0 - density, volume, float(surface.area)),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title=name,
        description=name,
        profile={},
        grid_min=lower,
        grid_max=upper,
        grid_shape=(1, 1, 1),
    )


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
