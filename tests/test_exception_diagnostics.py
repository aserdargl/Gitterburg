"""Prevent silent exception handlers and verify persistent module diagnostics."""

import ast
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from services import application_logging

PACKAGE_NAMES = ("core", "services", "ui_components", "cad_workspace")
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _silent_handlers(source: str) -> list[int]:
    return [
        node.lineno for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ExceptHandler) and isinstance(node.body[0], ast.Pass)
    ]


def test_packages_have_no_silent_exception_handlers():
    violations = [
        f"{path.relative_to(REPOSITORY_ROOT)}:{line}"
        for package in PACKAGE_NAMES
        for path in (REPOSITORY_ROOT / package).rglob("*.py")
        for line in _silent_handlers(path.read_text(encoding="utf-8-sig"))
    ]
    assert not violations, "Silent exception handlers:\n" + "\n".join(violations)


@pytest.mark.parametrize("clause", ["except:", "except Exception:", "except (ValueError, OSError):"])
def test_ast_guard_detects_handler_with_comments(clause):
    assert _silent_handlers(f"try:\n    work()\n{clause}\n    # ignored\n    pass\n") == [3]


def test_ast_guard_accepts_logged_handler():
    assert not _silent_handlers(
        "try:\n    work()\nexcept ValueError:\n    logger.debug('failed', exc_info=True)\n",
    )


@pytest.fixture
def isolated_root_logger():
    root = logging.getLogger()
    original_handlers, original_level = root.handlers[:], root.level
    root.handlers = []
    yield root
    for handler in root.handlers:
        if isinstance(handler, (application_logging._DiagnosticFileHandler, logging.NullHandler)):
            handler.close()
    root.handlers = original_handlers
    root.setLevel(original_level)


def test_module_tracebacks_reach_rotating_file_once(monkeypatch, tmp_path, isolated_root_logger, capsys):
    monkeypatch.setenv("GITTERBURG_LOG_DIR", str(tmp_path))
    application_logging.configure_application_logging()
    application_logging.configure_application_logging()
    handlers = [handler for handler in isolated_root_logger.handlers
                if isinstance(handler, application_logging._DiagnosticFileHandler)]
    assert len(handlers) == 1
    handler = handlers[0]
    assert isinstance(handler, logging.handlers.RotatingFileHandler)
    assert handler.maxBytes == application_logging.LOG_MAX_BYTES
    assert handler.backupCount == application_logging.LOG_BACKUP_COUNT
    from services.texture.disk_history_repository import _delete_if_present

    # An unlink of a directory fails on all supported platforms; cleanup continues.
    _delete_if_present(tmp_path)
    from ui_components.render_scalar_mixin import RenderScalarMixin

    class BrokenMesh:
        @property
        def actor(self):
            raise ValueError("unexpected render failure")

    assert RenderScalarMixin._force_direct_scalar_mapping(BrokenMesh(), point_data=True) is None
    handler.flush()
    text = (tmp_path / application_logging.LOG_FILENAME).read_text(encoding="utf-8")
    assert "DEBUG services.texture.disk_history_repository" in text
    assert "WARNING ui_components.render_scalar_mixin" in text
    assert "Traceback" in text and "ValueError: unexpected render failure" in text
    assert capsys.readouterr() == ("", "")


def test_unwritable_log_directory_preserves_startup(monkeypatch, tmp_path, isolated_root_logger, capsys):
    blocked = tmp_path / "file"
    blocked.write_text("occupied", encoding="utf-8")
    monkeypatch.setenv("GITTERBURG_LOG_DIR", str(blocked))
    application_logging.configure_application_logging()
    logging.getLogger(__name__).warning("storage unavailable")
    assert any(isinstance(handler, logging.NullHandler) for handler in isolated_root_logger.handlers)
    assert capsys.readouterr() == ("", "")


def test_default_log_path_uses_app_data(monkeypatch, tmp_path):
    monkeypatch.delenv("GITTERBURG_LOG_DIR", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(application_logging, "app_data_dir", lambda: tmp_path)
    assert application_logging.application_log_path() == tmp_path / "logs" / "application.log"


def test_windows_log_path_matches_existing_startup_logs(monkeypatch, tmp_path):
    from services.startup_performance_log import _startup_log_path

    monkeypatch.delenv("GITTERBURG_LOG_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("sys.frozen", True, raising=False)
    assert application_logging.application_log_path().parent == _startup_log_path().parent


@pytest.mark.parametrize("error, level", [(RuntimeError("deleted"), logging.DEBUG),
                                          (ValueError("broken update"), logging.WARNING)])
def test_preview_update_failures_preserve_control_flow(error, level, caplog):
    from ui_components.render_scalar_mixin import RenderScalarMixin

    def broken_update():
        raise error

    owner = SimpleNamespace(preview_vtk_widget=SimpleNamespace(update=broken_update))
    with caplog.at_level(logging.DEBUG, logger="ui_components.render_scalar_mixin"):
        assert RenderScalarMixin._refresh_embedded_preview(owner) is None
    record = caplog.records[-1]
    assert record.levelno == level
    assert record.exc_info[1] is error


def test_startup_configures_module_logging_before_worker_dispatch(monkeypatch):
    import application_bootstrap

    events = []
    monkeypatch.setattr(application_bootstrap, "configure_application_logging", lambda: events.append("logging"))
    monkeypatch.setattr(application_bootstrap, "begin_startup_performance", lambda: None)
    monkeypatch.setattr(application_bootstrap, "freeze_support", lambda: None)
    monkeypatch.setattr(application_bootstrap, "record_startup_step", lambda step: None)
    monkeypatch.setattr(application_bootstrap, "finish_startup_performance", lambda step: None)

    def worker(arguments):
        events.append("worker")
        return 7

    monkeypatch.setattr(application_bootstrap, "run_worker_command", worker)
    assert application_bootstrap.run_application(["app"], lambda: None, "test") == 7
    assert events == ["logging", "worker"]
