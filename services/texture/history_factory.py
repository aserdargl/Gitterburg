"""Composition root for disk-backed Texture Studio history."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from uuid import uuid4

from .disk_history_repository import DiskTextureHistoryRepository
from .history import TextureGeometryHistory
from .history_constants import (
    TEXTURE_HISTORY_DIRECTORY_NAME,
    TEXTURE_HISTORY_MAX_BYTES,
    TEXTURE_HISTORY_MAX_STATES,
    TEXTURE_HISTORY_SESSION_PREFIX,
)
from .history_mesh_serializer import PyVistaTextureHistoryMeshSerializer
from .history_session import TextureHistorySession
from .process_status import is_process_running


def build_texture_geometry_history() -> TextureGeometryHistory:
    """Build an isolated disk-backed Texture Studio history service."""
    root = Path(tempfile.gettempdir()) / TEXTURE_HISTORY_DIRECTORY_NAME
    session_path = root / f"{TEXTURE_HISTORY_SESSION_PREFIX}{uuid4().hex}"
    session = TextureHistorySession(root, session_path, os.getpid(), is_process_running)
    session.start()
    repository = DiskTextureHistoryRepository(session_path, PyVistaTextureHistoryMeshSerializer(), _new_identifier)
    return TextureGeometryHistory(repository, session, TEXTURE_HISTORY_MAX_STATES, TEXTURE_HISTORY_MAX_BYTES)


def _new_identifier() -> str:
    return uuid4().hex

