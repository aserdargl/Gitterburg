"""Configure headless Qt and disposable storage for Gitterburg's tests."""

import os
from pathlib import Path
import sys
import tempfile

import pytest

from tools.project_test_storage import WINDOWS_TEST_OUTPUT


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    environment = pytest.MonkeyPatch()
    config.add_cleanup(environment.undo)
    if not os.environ.get("QT_QPA_PLATFORM", "").strip():
        environment.setenv("QT_QPA_PLATFORM", "offscreen")
    if os.name != "nt":
        return

    default = WINDOWS_TEST_OUTPUT / "pytest_temp_x"
    pytest_temp = Path(os.environ.get("PYTEST_DEBUG_TEMPROOT") or default)
    pytest_temp.mkdir(parents=True, exist_ok=True)
    environment.setenv("PYTEST_DEBUG_TEMPROOT", str(pytest_temp))
    cache = WINDOWS_TEST_OUTPUT / "pycache_x"
    environment.setattr(sys, "pycache_prefix", str(cache))
    environment.setenv("PYTHONPYCACHEPREFIX", str(cache))
    if config.pluginmanager.hasplugin("cacheprovider"):
        config.inicfg.setdefault("cache_dir", str(WINDOWS_TEST_OUTPUT / "pytest_cache_x"))
    python_temp = pytest_temp / "python_temp_x" if pytest_temp == default else pytest_temp
    python_temp.mkdir(exist_ok=True)
    environment.setattr(tempfile, "tempdir", str(python_temp))
