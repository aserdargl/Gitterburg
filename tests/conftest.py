"""Hermetic diagnostics and native-render requirements for the test suite."""

import os
from pathlib import Path

import pytest
from tests.qt_runtime_isolation import qt_runtime_isolation  # noqa: F401


@pytest.fixture(scope="session", autouse=True)
def qt_application():
    """Keep Qt alive and supply fonts absent from Windows' offscreen plugin."""
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    if os.name == "nt" and not QFontDatabase.families():
        font_path = Path(os.environ["WINDIR"]) / "Fonts" / "segoeui.ttf"
        assert QFontDatabase.addApplicationFont(str(font_path)) >= 0
    yield app


def pytest_sessionstart(session):
    """Set paths before collection imports modules with log-path constants."""
    environment = pytest.MonkeyPatch()
    session.config.add_cleanup(environment.undo)
    factory = session.config._tmp_path_factory
    if os.name == "nt":
        directory = factory.mktemp("diagnostic_logs_x", numbered=False)
        if not os.environ.get("GITTERBURG_WORK_DIR", "").strip():
            work = factory.mktemp("work_x", numbered=False)
            environment.setenv("GITTERBURG_WORK_DIR", str(work))
    else:
        directory = factory.mktemp("diagnostic_logs")
    environment.setenv("GITTERBURG_LOG_DIR", str(directory))


def pytest_collection_modifyitems(items):
    # QVTK binds a native HWND on Windows. Qt's offscreen/minimal plugins
    # cannot supply its pixel format, even with SetOffScreenRendering(1).
    if os.environ.get("QT_QPA_PLATFORM", "").lower() not in {"offscreen", "minimal"}:
        return
    skip = pytest.mark.skip(reason="QVTK requires a native Qt window/OpenGL context; unavailable with QT_QPA_PLATFORM=offscreen/minimal")
    for item in items:
        if item.get_closest_marker("vtk_render"):
            item.add_marker(skip)
