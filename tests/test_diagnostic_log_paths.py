"""Protect test-session isolation of all persistent diagnostics."""

import os
from pathlib import Path

import pytest


@pytest.mark.parametrize("frozen", [False, True])
def test_diagnostics_use_session_directory(monkeypatch, frozen):
    from services.advanced_brick_apply_log import ADVANCED_BRICK_APPLY_LOG_PATH
    from services.generation_performance_constants import GENERATION_PERFORMANCE_LOG_PATH
    from services.mesh_diagnostic_constants import MESH_DIAGNOSTIC_DIRECTORY
    from services.startup_performance_log import _startup_log_path
    from services.ui_performance_constants import UI_PERFORMANCE_LOG_PATH

    directory = Path(os.environ["GITTERBURG_LOG_DIR"])
    monkeypatch.setattr("sys.frozen", frozen, raising=False)
    paths = (
        ADVANCED_BRICK_APPLY_LOG_PATH, GENERATION_PERFORMANCE_LOG_PATH,
        MESH_DIAGNOSTIC_DIRECTORY, UI_PERFORMANCE_LOG_PATH, _startup_log_path(),
    )
    assert directory.is_dir()
    assert all(path.parent == directory for path in paths)
    assert directory != Path(__file__).resolve().parents[1] / "logs"
