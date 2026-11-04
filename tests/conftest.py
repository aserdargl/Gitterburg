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
    session.config._gitterburg_log_environment = os.environ.get("GITTERBURG_LOG_DIR")
    directory = session.config._tmp_path_factory.mktemp("diagnostic_logs")
    os.environ["GITTERBURG_LOG_DIR"] = str(directory)


@pytest.fixture(scope="session", autouse=True)
def isolated_diagnostic_logs(request):
    """Keep collection and test diagnostics outside the checkout."""
    yield
    original = request.config._gitterburg_log_environment
    if original is None:
        os.environ.pop("GITTERBURG_LOG_DIR", None)
    else:
        os.environ["GITTERBURG_LOG_DIR"] = original


def pytest_collection_modifyitems(items):
    # QVTK binds a native HWND on Windows. Qt's offscreen/minimal plugins
    # cannot supply its pixel format, even with SetOffScreenRendering(1).
    if os.environ.get("QT_QPA_PLATFORM", "").lower() not in {"offscreen", "minimal"}:
        return
    skip = pytest.mark.skip(reason="QVTK requires a native Qt window/OpenGL context; unavailable with QT_QPA_PLATFORM=offscreen/minimal")
    for item in items:
        if item.get_closest_marker("vtk_render"):
            item.add_marker(skip)
