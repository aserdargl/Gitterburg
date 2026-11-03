"""Lifecycle management for Texture Studio history session folders."""

from __future__ import annotations

import logging

import json
import shutil
from collections.abc import Callable
from pathlib import Path

from services.result import Result

from .history_constants import TEXTURE_HISTORY_OWNER_FILENAME


logger = logging.getLogger(__name__)

ProcessChecker = Callable[[int], bool]


class TextureHistorySession:
    """Creates one session directory and removes abandoned peer sessions."""

    def __init__(self, root: Path, session_path: Path, process_id: int, process_checker: ProcessChecker) -> None:
        self.root = root
        self.session_path = session_path
        self._process_id = process_id
        self._process_checker = process_checker

    def start(self) -> Result[None]:
        """Clean abandoned sessions and create the current session directory."""
        cleanup = self._cleanup_abandoned_sessions()
        created = self._create_current_session()
        return created if not created.is_success else cleanup

    def close(self) -> Result[None]:
        """Remove the current session and the empty shared root."""
        result = _remove_directory(self.session_path)
        if result.is_success:
            _remove_empty_directory(self.root)
        return result

    def _cleanup_abandoned_sessions(self) -> Result[None]:
        if not self.root.exists():
            return Result.ok(None)
        paths = _directory_entries(self.root)
        if not paths.is_success:
            return Result.fail(paths.error or "Texture history root could not be read.")
        first_error = None
        for path in paths.value or []:
            result = self._remove_if_abandoned(path)
            first_error = first_error or result.error
        return Result.fail(first_error) if first_error else Result.ok(None)

    def _remove_if_abandoned(self, path: Path) -> Result[None]:
        if not path.is_dir() or path == self.session_path:
            return Result.ok(None)
        owner_id = _read_owner_process_id(path)
        if owner_id is not None and self._process_checker(owner_id):
            return Result.ok(None)
        return _remove_directory(path)

    def _create_current_session(self) -> Result[None]:
        try:
            self.session_path.mkdir(parents=True, exist_ok=False)
            _owner_path(self.session_path).write_text(_owner_document(self._process_id), encoding="utf-8")
        except OSError as error:
            _remove_directory(self.session_path)
            return Result.fail(str(error))
        return Result.ok(None)


def _read_owner_process_id(session_path: Path) -> int | None:
    try:
        document = json.loads(_owner_path(session_path).read_text(encoding="utf-8"))
        return int(document["process_id"])
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def _owner_path(session_path: Path) -> Path:
    return session_path / TEXTURE_HISTORY_OWNER_FILENAME


def _owner_document(process_id: int) -> str:
    return json.dumps({"process_id": process_id})


def _remove_directory(path: Path) -> Result[None]:
    if not path.exists():
        return Result.ok(None)
    try:
        shutil.rmtree(path, ignore_errors=False)
    except OSError as error:
        return Result.fail(str(error))
    return Result.ok(None)


def _remove_empty_directory(path: Path) -> None:
    try:
        path.rmdir()
    except OSError:
        logger.debug('History directory is absent or still contains files', exc_info=True)


def _directory_entries(path: Path) -> Result[list[Path]]:
    try:
        return Result.ok(list(path.iterdir()))
    except OSError as error:
        return Result.fail(str(error))
