"""Disk repository for Texture Studio geometry history."""

from __future__ import annotations

import logging

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from services.result import Result

from .history_constants import (
    TEXTURE_HISTORY_MESH_SUFFIX,
    TEXTURE_HISTORY_SELECTION_SUFFIX,
    TEXTURE_HISTORY_TEMP_MARKER,
)
from .history_mesh_serializer import TextureHistoryMeshSerializer
from .history_state import TextureGeometryState, TextureHistoryReference


logger = logging.getLogger(__name__)

IdentifierFactory = Callable[[], str]


class DiskTextureHistoryRepository:
    """Persists Texture Studio states in one isolated session directory."""

    def __init__(self, session_path: Path, serializer: TextureHistoryMeshSerializer, identifier_factory: IdentifierFactory) -> None:
        self._session_path = session_path
        self._serializer = serializer
        self._identifier_factory = identifier_factory

    def save(self, mesh: Any, selected_faces: set[int]) -> Result[TextureHistoryReference]:
        """Persist one mesh and its selected face identifiers atomically."""
        paths = self._state_paths(self._identifier_factory())
        mesh_result = self._serializer.save(mesh, paths[2])
        if not mesh_result.is_success:
            return Result.fail(mesh_result.error or "Texture history mesh write failed.")
        metadata_result = _write_selection(paths[3], selected_faces)
        return self._commit(paths) if metadata_result.is_success else _save_failure(paths, metadata_result)

    def load(self, reference: TextureHistoryReference) -> Result[TextureGeometryState]:
        """Restore one mesh and its selected face identifiers."""
        mesh_result = self._serializer.load(reference.mesh_path)
        if not mesh_result.is_success:
            return Result.fail(mesh_result.error or "Texture history mesh read failed.")
        selection_result = _read_selection(reference.selection_path)
        if not selection_result.is_success:
            return Result.fail(selection_result.error or "Texture history selection read failed.")
        return Result.ok(TextureGeometryState(mesh_result.value, selection_result.value or frozenset()))

    def delete(self, reference: TextureHistoryReference) -> Result[None]:
        """Delete both files belonging to a persisted state."""
        try:
            reference.mesh_path.unlink(missing_ok=True)
            reference.selection_path.unlink(missing_ok=True)
        except OSError as error:
            return Result.fail(str(error))
        return Result.ok(None)

    def _state_paths(self, identifier: str) -> tuple[Path, Path, Path, Path]:
        mesh = self._session_path / f"{identifier}{TEXTURE_HISTORY_MESH_SUFFIX}"
        selection = self._session_path / f"{identifier}{TEXTURE_HISTORY_SELECTION_SUFFIX}"
        temporary_mesh = mesh.with_name(f"{identifier}{TEXTURE_HISTORY_TEMP_MARKER}{TEXTURE_HISTORY_MESH_SUFFIX}")
        temporary_selection = selection.with_name(f"{identifier}{TEXTURE_HISTORY_TEMP_MARKER}{TEXTURE_HISTORY_SELECTION_SUFFIX}")
        return mesh, selection, temporary_mesh, temporary_selection

    def _commit(self, paths: tuple[Path, Path, Path, Path]) -> Result[TextureHistoryReference]:
        mesh, selection, temporary_mesh, temporary_selection = paths
        try:
            temporary_mesh.replace(mesh)
            temporary_selection.replace(selection)
            byte_count = mesh.stat().st_size + selection.stat().st_size
        except OSError as error:
            return _save_failure(paths, Result.fail(str(error)))
        return Result.ok(TextureHistoryReference(mesh, selection, byte_count))


def _write_selection(path: Path, selected_faces: set[int]) -> Result[None]:
    try:
        path.write_text(json.dumps(sorted(selected_faces)), encoding="utf-8")
    except OSError as error:
        return Result.fail(str(error))
    return Result.ok(None)


def _read_selection(path: Path) -> Result[frozenset[int]]:
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
        return Result.ok(frozenset(int(value) for value in values))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
        return Result.fail(str(error))


def _save_failure(paths: tuple[Path, Path, Path, Path], result: Result) -> Result:
    for path in paths:
        _delete_if_present(path)
    return Result.fail(result.error or "Texture history state write failed.")


def _delete_if_present(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.debug('Best-effort rollback file cleanup failed', exc_info=True)
